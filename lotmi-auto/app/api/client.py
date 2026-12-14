"""SellerApiClient 抽象协议。

方法语义只表达只读/写；HTTP 动词、路径与最小合法请求体由 endpoint_contract 决定。
真实调用以 Client-Id + Api-Key 双 Header 鉴权，基址为 https://api-seller.lotmi.cn。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Mapping, Optional

from app.api.errors import AppError, ErrorCode


class SellerApiClient(ABC):
    # ---- 只读能力 ----
    @abstractmethod
    def get_seller_info(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def list_warehouses(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        raise NotImplementedError

    # ---- 写能力占位：默认禁写 ----
    def create_product(self, *, items: list[Mapping[str, Any]], request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_DRY_RUN, "create_product 为写接口，阶段 5 前默认禁写")

    def ship_order(self, *, payload: Mapping[str, Any], request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_DRY_RUN, "ship_order 为写接口，阶段 5 前默认禁写")
