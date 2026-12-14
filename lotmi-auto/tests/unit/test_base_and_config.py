"""横切行为：E_ADAPTER_PATH 不重试；配置 fail-fast 只报字段名。"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Tuple

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.api.adapters.mock import MockAdapter
from app.api.adapters.ozon_compat import OzonCompatAdapter
from app.api.base import ApiBase
from app.api.errors import AppError, ErrorCode
from app.api.factory import build_client
from app.config import ApiProvider, ConfigurationError, Settings, load_settings


class Stub404Adapter(ApiBase):
    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.calls = 0

    def _headers(self) -> dict[str, str]:
        # 桩适配器不需要真实双 Header
        return {"Content-Type": "application/json"}

    def _execute_http(
        self,
        *,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: Mapping[str, Any],
        timeout: float,
        request_id: Optional[str],
    ) -> Tuple[int, bytes, Mapping[str, str]]:
        self.calls += 1
        return 404, b"404 page not found", {"Content-Type": "text/plain"}


def test_404_plain_text_is_not_retried(test_settings: Settings) -> None:
    adapter = Stub404Adapter(test_settings)
    with pytest.raises(AppError) as exc:
        adapter.get_seller_info()
    assert exc.value.code == ErrorCode.E_ADAPTER_PATH
    assert adapter.calls == 1  # 不重试到业务层，也不触发适配器切换


class CapturingAdapter(ApiBase):
    """记录真实调用组装出的请求体，不触网。"""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.last_body: dict[str, Any] = {}
        self.last_path = ""

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json"}

    def _execute_http(self, *, method, path, headers, body, timeout, request_id):
        self.last_path = path
        self.last_body = dict(body)
        return 200, b'{"result":[]}', {"Content-Type": "application/json"}


def test_real_calls_inject_minimal_legal_bodies(test_settings: Settings) -> None:
    adapter = CapturingAdapter(test_settings)

    adapter.list_warehouses()
    assert adapter.last_path == "/v2/warehouse/list"
    assert adapter.last_body["limit"] == 10

    adapter.list_products(cursor="page-2", limit=5, status="VISIBLE")
    assert adapter.last_path == "/v3/product/list"
    assert adapter.last_body["limit"] == 5
    assert adapter.last_body["last_id"] == "page-2"
    assert adapter.last_body["filter"]["visibility"] == "VISIBLE"

    adapter.list_orders(cursor="next", limit=7, status_from="2026-01-01T00:00:00.000Z")
    assert adapter.last_path == "/v4/posting/fbs/list"
    assert adapter.last_body["limit"] == 7
    assert adapter.last_body["cursor"] == "next"
    assert "offset" not in adapter.last_body
    assert adapter.last_body["filter"]["since"] == "2026-01-01T00:00:00.000Z"
    assert adapter.last_body["filter"]["to"].endswith("Z")


def test_missing_real_credentials_reports_field_names_only() -> None:
    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.OZON_COMPAT,
        client_id=None,
        api_key=None,
        confirm_signing_key=None,
    )
    with pytest.raises(ConfigurationError) as exc:
        settings.validate_credentials()
    message = str(exc.value)
    # 只读只需双 Header；签名密钥属于写操作，不能在只读校验里报缺失。
    assert "CLIENT_ID" in message and "API_KEY" in message
    assert "CONFIRM_SIGNING_KEY" not in message


def test_real_readonly_load_and_build_need_only_client_id_and_api_key(tmp_path, monkeypatch) -> None:
    """占位双 Header 的 env 文件（无 CONFIRM_SIGNING_KEY）：load + validate + build 均成功。"""
    env_file = tmp_path / "readonly.env"
    env_file.write_text(
        "API_PROVIDER=ozon_compat\nCLIENT_ID=123456\nAPI_KEY=dummy-api-key-0123456789\n",
        encoding="utf-8",
    )
    for name in ("API_PROVIDER", "CLIENT_ID", "API_KEY", "CONFIRM_SIGNING_KEY", "DB_PATH", "LOTMI_ENV_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOTMI_ENV_FILE", str(env_file))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "readonly.db"))

    settings = load_settings()
    assert settings.requires_real_credentials
    assert settings.confirm_signing_key is None
    settings.validate_credentials()
    assert isinstance(build_client(settings), OzonCompatAdapter)

    # getter 保持惰性：真正需要签名密钥时才 fail-fast，且只报字段名。
    with pytest.raises(ConfigurationError) as exc:
        settings.get_confirm_signing_key()
    assert "CONFIRM_SIGNING_KEY" in str(exc.value)


def test_mock_mode_credentials_behavior_unchanged() -> None:
    settings = Settings(_env_file=None, api_provider=ApiProvider.MOCK)
    settings.validate_credentials()
    assert isinstance(build_client(settings), MockAdapter)
    assert settings.get_confirm_signing_key().startswith("lotmi-mock-")


def test_lifespan_and_read_endpoints_never_touch_signing_key(monkeypatch, test_settings) -> None:
    calls: list[int] = []

    def spy(self) -> str:
        calls.append(1)
        return "unused-placeholder"

    monkeypatch.setattr(Settings, "get_confirm_signing_key", spy)
    monkeypatch.setattr(main_module, "load_settings", lambda: test_settings)
    with TestClient(main_module.create_app()) as client:
        assert client.get("/api/health").json()["ok"] is True
    assert calls == []


def test_write_prepare_requires_signing_key_only_when_invoked(monkeypatch, tmp_path) -> None:
    """读路径可启动；写 prepare 缺 key 时返回 E_VALIDATION 且消息只含字段名。"""
    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.OZON_COMPAT,
        client_id="123456",
        api_key="dummy-api-key-0123456789",
        confirm_signing_key=None,
        db_path=str(tmp_path / "write.db"),
    )
    original_getter = Settings.get_confirm_signing_key
    calls: list[int] = []

    def counting_getter(self) -> str:
        calls.append(1)
        return original_getter(self)

    monkeypatch.setattr(Settings, "get_confirm_signing_key", counting_getter)
    monkeypatch.setattr(main_module, "load_settings", lambda: settings)
    with TestClient(main_module.create_app()) as client:
        assert client.get("/api/health").json()["ok"] is True
        assert calls == []
        result = client.post(
            "/api/changes/prepare",
            json={
                "op": "catalog.update_stock",
                "target": "SKU-1001",
                "payload": {"stock": 20},
                "actor": "proposer",
            },
        ).json()
    assert result["ok"] is False
    assert result["error"]["code"] == "E_VALIDATION"
    assert "CONFIRM_SIGNING_KEY" in result["error"]["message"]
    assert len(calls) == 1
    # commit 端点始终 E_DRY_RUN，不触达签名密钥：tests/integration/test_rest.py:31-56 已覆盖。
