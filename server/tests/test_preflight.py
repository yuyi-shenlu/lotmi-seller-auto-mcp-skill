"""预检：六类阻塞原因各一条 + 密钥有效期 + 上游错误保真。"""

from __future__ import annotations

import httpx
import pytest

from server.app import preflight
from server.app.preflight import ImageProbeResult, blocking_issues, run_preflight
from server.tests.conftest import build_client, default_handler, make_settings


def _item(**overrides):
    item = {
        "name": "Куртка",
        "offer_id": "OFFER-1",
        "description_category_id": 200000933,
        "type_id": 93137,
        "dimension_unit": "mm",
        "depth": 100,
        "width": 300,
        "height": 400,
        "weight_unit": "g",
        "weight": 800,
        "price": "3490",
        "vat": "0.2",
        "currency_code": "CNY",
        "images": ["http://93.184.216.34:8090/uploads/a.jpg"],
        "attributes": [
            {"id": 9163, "complex_id": 0, "values": [{"value": "男", "dictionary_value_id": 1}]},
            {"id": 31, "complex_id": 0, "values": [{"value": "Nike", "dictionary_value_id": 2}]},
            {"id": 10096, "complex_id": 0, "values": [{"value": "чёрный", "dictionary_value_id": 3}]},
            {"id": 4295, "complex_id": 0, "values": [{"value": "L", "dictionary_value_id": 4}]},
        ],
    }
    item.update(overrides)
    return item


def _ok_probe(_url: str) -> ImageProbeResult:
    return ImageProbeResult(True, "ok")


def _run(client, store, item, probe=_ok_probe):
    return run_preflight(item=item, client=client, store=store, image_probe=probe)


def test_all_checks_pass(client, store):
    issues = _run(client, store, _item())
    assert blocking_issues(issues) == []


def test_category_not_found(client, store):
    issues = _run(client, store, _item(description_category_id=999, type_id=1))
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "category_not_found" in codes


def test_category_disabled(client, store):
    issues = _run(client, store, _item(description_category_id=200001520, type_id=971101865))
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "category_disabled" in codes


def test_required_attribute_missing(client, store):
    item = _item()
    item["attributes"] = [a for a in item["attributes"] if a["id"] != 4295]
    issues = _run(client, store, item)
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "required_attribute_missing" in codes
    assert any("4295" in issue.field for issue in blocking_issues(issues))


def test_type_attribute_satisfied_by_type_id(client, store):
    # 官方：传了 type_id 就不必再写 id=8229 的属性
    issues = _run(client, store, _item())
    assert not any("8229" in issue.field for issue in blocking_issues(issues))


def test_currency_mismatch(client, store):
    issues = _run(client, store, _item(currency_code="RUB"))
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "currency_mismatch" in codes


def test_image_unreachable(client, store):
    issues = _run(
        client,
        store,
        _item(),
        probe=lambda _url: ImageProbeResult(False, "HTTP 403"),
    )
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "image_unreachable" in codes


def test_quota_exhausted(settings, store, recorder):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v4/product/info/limit":
            return httpx.Response(
                200,
                json={
                    "daily_create": {"limit": 100, "usage": 100},
                    "daily_update": {"limit": 2000, "usage": 0},
                    "total": {"limit": 1000, "usage": 42},
                },
            )
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    issues = _run(client, store, _item())
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "quota_exhausted" in codes


def test_name_too_long(client, store):
    issues = _run(client, store, _item(name="Я" * 256))
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "name_too_long" in codes


def test_dimension_invalid(client, store):
    issues = _run(client, store, _item(depth=0))
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "dimension_invalid" in codes


def test_key_expired(settings, store, recorder):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/roles":
            return httpx.Response(200, json={"expires_at": "2020-01-01T00:00:00.000Z", "roles": []})
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    issues = _run(client, store, _item())
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "key_expired" in codes


def test_key_expiring_is_warning_not_block(settings, store, recorder):
    from datetime import datetime, timedelta, timezone

    soon = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/roles":
            return httpx.Response(200, json={"expires_at": soon, "roles": []})
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    issues = _run(client, store, _item())
    assert {issue.code for issue in issues} == {"key_expiring"}
    assert blocking_issues(issues) == []


def test_upstream_read_failure_becomes_blocking_issue(settings, store, recorder):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/description-category/tree":
            return httpx.Response(
                400,
                json={"code": 3, "message": "boom", "details": [{"@type": "x", "reason": "y"}]},
            )
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    issues = _run(client, store, _item())
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "options_unavailable" in codes


# ---- M3：回环 / 非公网图片基址 ----

NON_PUBLIC_URLS = [
    "http://127.0.0.1:8090/uploads/a.jpg",
    "http://localhost:8090/uploads/a.jpg",
    "http://10.0.0.5/uploads/a.jpg",
    "http://172.16.3.4/uploads/a.jpg",
    "http://192.168.1.9/uploads/a.jpg",
    "http://[::1]:8090/uploads/a.jpg",
]


@pytest.mark.parametrize("url", NON_PUBLIC_URLS)
def test_non_public_base_blocks_in_real_mode(client, store, url):
    issues = run_preflight(
        item=_item(images=[url]),
        client=client,
        store=store,
        image_probe=_ok_probe,
        publish_mode="real",
    )
    codes = {issue.code for issue in blocking_issues(issues)}
    assert "image_base_not_public" in codes


def test_non_public_base_only_warns_in_dry_run(client, store):
    issues = run_preflight(
        item=_item(images=["http://127.0.0.1:8090/uploads/a.jpg"]),
        client=client,
        store=store,
        image_probe=_ok_probe,
        publish_mode="dry_run",
    )
    assert "image_base_not_public" in {issue.code for issue in issues}
    assert "image_base_not_public" not in {issue.code for issue in blocking_issues(issues)}


def test_public_base_passes_in_real_mode(client, store):
    issues = run_preflight(
        item=_item(),
        client=client,
        store=store,
        image_probe=_ok_probe,
        publish_mode="real",
    )
    assert "image_base_not_public" not in {issue.code for issue in issues}
    assert blocking_issues(issues) == []


def test_is_non_public_host_classification():
    assert preflight.is_non_public_host("127.0.0.1") is True
    assert preflight.is_non_public_host("localhost") is True
    assert preflight.is_non_public_host("10.1.2.3") is True
    assert preflight.is_non_public_host("172.20.0.1") is True
    assert preflight.is_non_public_host("192.168.0.1") is True
    assert preflight.is_non_public_host("::1") is True
    assert preflight.is_non_public_host("") is True
    assert preflight.is_non_public_host("93.184.216.34") is False
    assert preflight.is_non_public_host("cdn.example.com") is False


def test_resolve_account_currency(client):
    assert preflight.resolve_account_currency(client) == "CNY"


def test_default_image_probe_rejects_non_image(monkeypatch):
    class _Response:
        status_code = 200
        headers = {"content-type": "text/html"}
        content = b"<html>"

    class _Client:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, _url):
            return _Response()

    monkeypatch.setattr(preflight.httpx, "Client", _Client)
    result = preflight.default_image_probe("http://example.com/a.jpg")
    assert result.ok is False
    assert "image/*" in result.reason


def test_default_image_probe_accepts_image(monkeypatch):
    class _Response:
        status_code = 200
        headers = {"content-type": "image/jpeg"}
        content = b"\xff\xd8\xff"

    class _Client:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, _url):
            return _Response()

    monkeypatch.setattr(preflight.httpx, "Client", _Client)
    assert preflight.default_image_probe("http://example.com/a.jpg").ok is True


def test_settings_default_publish_mode_is_dry_run(monkeypatch):
    from server.app.config import Settings

    monkeypatch.delenv("PUBLISH_MODE", raising=False)
    settings = Settings.from_env()
    assert settings.publish_mode == "dry_run"
    assert settings.is_real is False


def test_unknown_publish_mode_rejected(monkeypatch):
    from server.app.config import ConfigurationError, Settings

    monkeypatch.setenv("PUBLISH_MODE", "prod")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
