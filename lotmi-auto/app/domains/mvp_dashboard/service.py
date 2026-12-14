"""MVP 看板聚合服务：店铺/仓库概览 + 商品 + 订单 + 关键指标。"""

from __future__ import annotations

from typing import Literal, Optional

from app.api.endpoint_contract import EndpointContract
from app.domains.analytics.service import AnalyticsService
from app.domains.catalog.dto import SellerDTO, WarehouseDTO
from app.domains.catalog.service import CatalogService
from app.domains.common import Page, to_utc_iso
from app.domains.mvp_dashboard.dto import DashboardDTO
from app.domains.order.dto import OrderDTO
from app.domains.order.service import OrderService


class DashboardService:
    def __init__(
        self,
        *,
        catalog: CatalogService,
        orders: OrderService,
        analytics: Optional[AnalyticsService] = None,
        data_mode: Literal["mock", "live"] = "mock",
        endpoint_contract: Optional[EndpointContract] = None,
    ) -> None:
        self.catalog = catalog
        self.orders = orders
        self.analytics = analytics or AnalyticsService()
        self.data_mode = data_mode
        self.endpoint_contract = endpoint_contract

    def get_seller_info(self, *, request_id: Optional[str] = None) -> SellerDTO:
        return self.catalog.get_seller_info(request_id=request_id)

    def list_warehouses(self, *, request_id: Optional[str] = None) -> list[WarehouseDTO]:
        return self.catalog.list_warehouses(request_id=request_id)

    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Page:
        return self.catalog.list_products(cursor=cursor, limit=limit, status=status, request_id=request_id)

    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Page:
        return self.orders.list_orders(
            cursor=cursor,
            limit=limit,
            status_from=status_from,
            status_to=status_to,
            request_id=request_id,
        )

    def get_dashboard(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        product_status: Optional[str] = None,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> DashboardDTO:
        seller = self.catalog.get_seller_info(request_id=request_id)
        warehouses = self.catalog.list_warehouses(request_id=request_id)
        products = self.catalog.list_products(
            cursor=cursor, limit=limit, status=product_status, request_id=request_id
        )
        orders = self.orders.list_orders(
            cursor=cursor,
            limit=limit,
            status_from=status_from,
            status_to=status_to,
            request_id=request_id,
        )
        metrics = self.analytics.compute_metrics(list(products.items), list(orders.items))
        return DashboardDTO(
            seller=seller,
            warehouses=warehouses,
            products=products,
            orders=orders,
            metrics=metrics,
            generated_at=to_utc_iso(None),
            data_mode=self.data_mode,
        )
