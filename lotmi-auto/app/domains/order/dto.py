"""订单域 DTO。GRS/FBS/FBP 差异在一期仅做只读字段归一化。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domains.common import Money, normalize_status, to_utc_iso

ORDER_STATUS_MAP = {
    "awaiting_packaging": "awaiting_packaging",
    "awaiting_packaging_for_courier": "awaiting_packaging",
    "awaiting_deliver": "awaiting_deliver",
    "delivering": "delivering",
    "delivered": "delivered",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "accepted": "awaiting_packaging",
}


class OrderItemDTO(BaseModel):
    sku: str
    name: str
    quantity: int = Field(default=1, ge=1)
    price: Money


class OrderDTO(BaseModel):
    order_id: str
    posting_number: str
    status: Literal[
        "awaiting_packaging", "awaiting_deliver", "delivering", "delivered", "cancelled", "unknown"
    ] = "unknown"
    amount: Money
    created_at: str
    buyer: str = "***"
    items: list[OrderItemDTO] = Field(default_factory=list)
    fulfillment: Literal["fbs", "fbo", "grs", "unknown"] = "fbs"

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: object) -> str:
        return normalize_status(str(value), ORDER_STATUS_MAP)

    @field_validator("created_at", mode="before")
    @classmethod
    def _time(cls, value: object) -> str:
        return to_utc_iso(value)  # type: ignore[arg-type]
