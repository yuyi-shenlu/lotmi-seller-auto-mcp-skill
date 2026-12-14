"""商品域只读服务。"""

from __future__ import annotations

from typing import Optional

from app.api.client import SellerApiClient
from app.domains.catalog.dto import ProductDTO, SellerDTO, WarehouseDTO
from app.domains.common import Page


class CatalogService:
    def __init__(self, client: SellerApiClient) -> None:
        self.client = client

    def get_seller_info(self, *, request_id: Optional[str] = None) -> SellerDTO:
        return SellerDTO.model_validate(self.client.get_seller_info(request_id=request_id))

    def list_warehouses(self, *, request_id: Optional[str] = None) -> list[WarehouseDTO]:
        raw = self.client.list_warehouses(request_id=request_id)
        items = raw.get("items", raw.get("result", [])) if isinstance(raw, dict) else []
        return [WarehouseDTO.model_validate(item) for item in items]

    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Page[ProductDTO]:
        raw = self.client.list_products(cursor=cursor, limit=limit, status=status, request_id=request_id)
        return Page[ProductDTO].model_validate(raw)
