"""商品域 DTO：商品、卖家、仓库。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domains.common import Money, normalize_status, to_utc_iso

PRODUCT_STATUS_MAP = {
    "active": "active",
    "published": "active",
    "inactive": "inactive",
    "archived": "inactive",
    "draft": "draft",
    "created": "draft",
}


class SellerDTO(BaseModel):
    seller_id: str
    name: str
    status: str = "active"
    currency: str = "RUB"
    created_at: str


class WarehouseDTO(BaseModel):
    warehouse_id: str
    name: str
    status: str = "active"
    is_primary: bool = False
    address: str = ""
    # 真实仓库来自 address_info.utc；Mock 未返回则为空串。
    utc: str = ""
    updated_at: str


class ProductDTO(BaseModel):
    product_id: str
    sku: str
    name: str
    category: str = ""
    status: Literal["active", "inactive", "draft", "unknown"] = "unknown"
    price: Money
    stock: int = 0
    updated_at: str
    # 真实商品列表特有字段；Mock fixture 缺省，全部带默认值以保持兼容。
    offer_id: str = ""
    has_fbo_stocks: bool = False
    has_fbs_stocks: bool = False
    archived: bool = False
    is_discounted: bool = False

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: object) -> str:
        return normalize_status(str(value), PRODUCT_STATUS_MAP)

    @field_validator("updated_at", mode="before")
    @classmethod
    def _time(cls, value: object) -> str:
        return to_utc_iso(value)  # type: ignore[arg-type]


class ProductFilter(BaseModel):
    cursor: str | None = None
    limit: int = Field(default=50, ge=1, le=200)
    status: Literal["active", "inactive", "draft"] | None = None
