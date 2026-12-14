"""MCP 工具 schema 注册检查（不启动网络服务）。"""

from __future__ import annotations

import pytest

from app.api.factory import build_dashboard_service
from app.config import ApiProvider, Settings
from app.integrations.mcp.server import build_mcp_server


@pytest.mark.asyncio
async def test_mcp_read_tools_are_registered(test_settings: Settings) -> None:
    dashboard = build_dashboard_service(test_settings)
    server = build_mcp_server(test_settings, dashboard)
    tools = await server.list_tools()
    names = {getattr(tool, "name", None) for tool in tools}
    assert {
        "lotmi.get_seller_info",
        "lotmi.list_products",
        "lotmi.list_orders",
        "lotmi.get_dashboard",
        "lotmi.prepare_change",
        "lotmi.commit_change",
    } <= names


@pytest.mark.asyncio
async def test_mcp_build_and_read_tools_do_not_touch_signing_key(monkeypatch, tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.OZON_COMPAT,
        client_id="123456",
        api_key="dummy-api-key-0123456789",
        confirm_signing_key=None,
        db_path=str(tmp_path / "mcp.db"),
    )
    original_getter = Settings.get_confirm_signing_key
    calls: list[int] = []

    def counting_getter(self) -> str:
        calls.append(1)
        return original_getter(self)

    monkeypatch.setattr(Settings, "get_confirm_signing_key", counting_getter)
    server = build_mcp_server(settings)
    await server.list_tools()
    assert calls == []

    result = await server.call_tool(
        "lotmi.prepare_change",
        {
            "op": "catalog.update_stock",
            "target": "SKU-1001",
            "payload": {"stock": 20},
            "actor": "proposer",
        },
    )
    assert "CONFIRM_SIGNING_KEY" in str(result)
    assert len(calls) == 1
