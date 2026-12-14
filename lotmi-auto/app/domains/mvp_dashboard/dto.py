"""MVP 看板聚合 DTO。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.domains.analytics.dto import MetricsDTO
from app.domains.catalog.dto import ProductDTO, SellerDTO, WarehouseDTO
from app.domains.common import Page
from app.domains.order.dto import OrderDTO


class DashboardDTO(BaseModel):
    seller: SellerDTO
    warehouses: list[WarehouseDTO]
    products: Page[ProductDTO]
    orders: Page[OrderDTO]
    metrics: MetricsDTO
    generated_at: str
    data_mode: Literal["mock", "live"] = "mock"
