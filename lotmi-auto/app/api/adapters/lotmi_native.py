"""Lotmi 原生适配器：阶段交付项，当前未实现。

架构 §10 阶段 4.5：老接口关停前必须完成新域名/新授权/新协议适配并通过切换演练。
未实现前不得作为回滚目标；一律抛 E_ADAPTER_UNSUPPORTED。
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from app.api.client import SellerApiClient
from app.api.errors import AppError, ErrorCode

_NOT_IMPLEMENTED = "LotmiNativeAdapter 为阶段 4.5 交付项，当前未实现，不得作为回滚目标"


class LotmiNativeAdapter(SellerApiClient):
    def get_seller_info(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)

    def list_warehouses(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)

    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)

    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)

    def create_product(self, *, items: list[Mapping[str, Any]], request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)

    def ship_order(self, *, payload: Mapping[str, Any], request_id: Optional[str] = None) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, _NOT_IMPLEMENTED)
