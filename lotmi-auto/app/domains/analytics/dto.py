"""数据域指标 DTO（基于只读商品/订单数据）。"""

from __future__ import annotations

from pydantic import BaseModel

from app.domains.common import Money


class MetricsDTO(BaseModel):
    total_sku_count: int = 0
    active_sku_count: int = 0
    low_stock_sku_count: int = 0
    total_order_count: int = 0
    pending_order_count: int = 0
    delivered_order_count: int = 0
    revenue: Money = Money(amount=0.0, currency="RUB")
