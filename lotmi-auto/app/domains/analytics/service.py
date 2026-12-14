"""数据域：基于商品/订单只读数据的简易指标。"""

from __future__ import annotations

from app.domains.analytics.dto import MetricsDTO
from app.domains.common import Money
from app.domains.order.dto import OrderDTO
from app.domains.catalog.dto import ProductDTO


class AnalyticsService:
    def compute_metrics(self, products: list[ProductDTO], orders: list[OrderDTO]) -> MetricsDTO:
        active_skus = [p for p in products if p.status == "active"]
        pending_statuses = {"awaiting_packaging", "awaiting_deliver"}
        pending_orders = [o for o in orders if o.status in pending_statuses]
        delivered_orders = [o for o in orders if o.status == "delivered"]
        revenue = sum(o.amount.amount for o in orders if o.status != "cancelled")
        currency = next((o.amount.currency for o in orders if o.status != "cancelled"), "RUB")
        return MetricsDTO(
            active_sku_count=len(active_skus),
            total_sku_count=len(products),
            total_order_count=len(orders),
            pending_order_count=len(pending_orders),
            delivered_order_count=len(delivered_orders),
            low_stock_sku_count=len([p for p in active_skus if p.stock < 10]),
            revenue=Money(amount=round(revenue, 2), currency=currency),
        )
