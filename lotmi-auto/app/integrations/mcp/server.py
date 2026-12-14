"""MCP Server 只读工具定义。

协议：2025-11-25 起步（阶段 0 待复核 WorkBuddy 客户端支持）。
工具内部调用同一 DashboardService，不直连 Seller API、不持有密钥。
写工具 prepare_change / commit_change 仅契约：prepare 为 dry-run，commit 默认禁写。
"""

from __future__ import annotations

import uuid
from typing import Any, Callable, Optional

from mcp.server.fastmcp import FastMCP

from app.api.errors import AppError, ErrorCode, error_envelope, ok_envelope
from app.api.factory import build_dashboard_service
from app.config import Settings, load_settings
from app.domains.mvp_dashboard.service import DashboardService
from app.governance.confirmation import build_confirmation_gate


def _safe_call(fn: Callable[[], Any]) -> dict[str, Any]:
    request_id = uuid.uuid4().hex
    try:
        return ok_envelope(fn(), request_id)
    except AppError as exc:
        return error_envelope(exc, request_id)
    except Exception:
        # 不暴露异常细节，防止敏感信息泄漏
        return error_envelope(AppError(ErrorCode.E_SERVER, "MCP 工具执行失败"), request_id)


def build_mcp_server(
    settings: Optional[Settings] = None,
    dashboard_service: Optional[DashboardService] = None,
) -> FastMCP:
    settings = settings or load_settings()
    dashboard = dashboard_service or build_dashboard_service(settings)
    mcp = FastMCP("lotmi-auto")

    @mcp.tool(name="lotmi.get_seller_info", description="读取卖家信息（只读；输出统一信封）")
    def get_seller_info() -> dict[str, Any]:
        return _safe_call(lambda: dashboard.get_seller_info())

    @mcp.tool(name="lotmi.list_products", description="分页读取商品列表（只读）")
    def list_products(cursor: str | None = None, limit: int = 50, status: str | None = None) -> dict[str, Any]:
        return _safe_call(lambda: dashboard.list_products(cursor=cursor, limit=limit, status=status))

    @mcp.tool(name="lotmi.list_orders", description="分页读取订单列表（只读）")
    def list_orders(
        cursor: str | None = None,
        limit: int = 50,
        status_from: str | None = None,
        status_to: str | None = None,
    ) -> dict[str, Any]:
        return _safe_call(
            lambda: dashboard.list_orders(
                cursor=cursor, limit=limit, status_from=status_from, status_to=status_to
            )
        )

    @mcp.tool(name="lotmi.get_dashboard", description="聚合卖家/仓库/商品/订单与关键指标（只读）")
    def get_dashboard(range: str | None = None) -> dict[str, Any]:
        return _safe_call(lambda: dashboard.get_dashboard(limit=50))

    @mcp.tool(name="lotmi.prepare_change", description="dry-run 提议；不调用写接口（写:dry-run）")
    def prepare_change(op: str, target: str, payload: dict[str, Any], actor: str, ttl_seconds: int = 300) -> dict[str, Any]:
        # 签名密钥只在此写工具真正执行时惰性读取；装配/只读工具不触达。
        return _safe_call(
            lambda: build_confirmation_gate(settings).prepare(
                op=op, target=target, payload=payload, actor=actor, ttl_seconds=ttl_seconds
            )
        )

    @mcp.tool(name="lotmi.commit_change", description="确认提交契约；阶段 1-3 默认禁写")
    def commit_change(confirm_token: str, confirm_actor: str, confirm_credential: str) -> dict[str, Any]:
        def reject() -> dict[str, Any]:
            raise AppError(ErrorCode.E_DRY_RUN, "写操作默认禁用（阶段 5 前不启用）")

        return _safe_call(reject)

    return mcp


def main() -> None:
    """启动 MCP Server；默认 Streamable HTTP。"""
    mcp = build_mcp_server()
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
