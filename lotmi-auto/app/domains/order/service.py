"""订单域只读服务（GRS/FBS/FBP 差异一期只在 DTO 中归一化）。"""

from __future__ import annotations

from typing import Optional

from app.api.client import SellerApiClient
from app.domains.common import Page
from app.domains.order.dto import OrderDTO


class OrderService:
    def __init__(self, client: SellerApiClient) -> None:
        self.client = client

    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Page[OrderDTO]:
        raw = self.client.list_orders(
            cursor=cursor,
            limit=limit,
            status_from=status_from,
            status_to=status_to,
            request_id=request_id,
        )
        return Page[OrderDTO].model_validate(raw)
