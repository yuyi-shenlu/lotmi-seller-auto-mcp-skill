"""Mock 服务端到端：看板聚合正确。"""

from __future__ import annotations

from app.api.factory import build_dashboard_service
from app.config import Settings


def test_mock_dashboard_aggregates_products_orders_and_metrics(test_settings: Settings) -> None:
    dashboard = build_dashboard_service(test_settings)
    data = dashboard.get_dashboard(limit=5)

    assert data.data_mode == "mock"
    assert data.seller.seller_id == "seller-1001"
    assert len(data.warehouses) == 2
    assert len(data.products.items) == 5
    assert len(data.orders.items) == 5
    assert data.products.has_more is True
    assert data.orders.has_more is True

    active = sum(1 for item in data.products.items if item.status == "active")
    pending = sum(
        1 for item in data.orders.items if item.status in {"awaiting_packaging", "awaiting_deliver"}
    )
    assert data.metrics.active_sku_count == active
    assert data.metrics.total_sku_count == 5
    assert data.metrics.pending_order_count == pending
    assert data.metrics.total_order_count == 5
    assert data.metrics.revenue.currency == "RUB"


def test_mock_pagination_cursor_and_filters(test_settings: Settings) -> None:
    dashboard = build_dashboard_service(test_settings)
    first = dashboard.list_products(limit=4)
    assert first.has_more is True and first.cursor is not None

    second = dashboard.list_products(cursor=first.cursor, limit=4)
    assert second.items[0].product_id != first.items[0].product_id

    active = dashboard.list_products(limit=50, status="active")
    assert all(item.status == "active" for item in active.items)
