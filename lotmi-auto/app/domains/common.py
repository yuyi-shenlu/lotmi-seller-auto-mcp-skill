"""跨域共享 DTO 与归一化工具。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Money(BaseModel):
    amount: float
    currency: str = "RUB"


class Page(BaseModel, Generic[T]):
    items: list[T] = Field(default_factory=list)
    cursor: str | None = None
    # 真实适配器映射：商品 last_id / 订单 cursor 同时保留别名；Mock 不提供则为 None。
    last_id: str | None = None
    total: int | None = None
    has_more: bool = False


class Envelope(BaseModel, Generic[T]):
    ok: bool
    data: T | None = None
    error: dict[str, Any] | None = None
    request_id: str | None = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_utc_iso(value: datetime | str | int | float | None) -> str:
    """统一时间为 ISO8601 / UTC。"""
    if value is None:
        return utc_now().isoformat().replace("+00:00", "Z")
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    text = str(value).strip()
    if text.endswith("Z"):
        return text
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo:
            return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return parsed.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    except ValueError:
        return utc_now().isoformat().replace("+00:00", "Z")


def normalize_status(value: str | None, mapping: dict[str, str] | None = None) -> str:
    text = (value or "unknown").strip().lower().replace(" ", "_")
    if mapping and text in mapping:
        return mapping[text]
    return text
