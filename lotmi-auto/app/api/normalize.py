"""Lotmi 真实响应 -> 内部 DTO 结构的纯函数归一化。

只做结构映射，不触网、不读配置、不产生随机/当前时间，便于单测与复用。
Mock 适配器返回的已是内部结构：这里通过结构判别原样透传（浅拷贝），
避免破坏现有看板与 43 个既有测试。

已真实验证（脱敏样本 data/real-response-samples.json）：
- POST /v3/product/list -> result.items / result.last_id / result.total_items
- POST /v2/warehouse/list -> 顶层 warehouses 数组（无分页信封）
- POST /v1/seller/info -> 顶层 company/subscription/ratings（无 result 信封）
- POST /v4/posting/fbs/list 实测 HTTP 200：顶层 postings/cursor/has_next，
  无 result 信封、无 total；订单归一化已适配顶层优先，兼容 result.postings。
"""

from __future__ import annotations

from typing import Any, Mapping

# 上游未提供时间时的固定占位，避免伪造“当前时间”破坏纯函数语义。
UNKNOWN_TIME = "1970-01-01T00:00:00Z"


def _as_mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _as_list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: object, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    return text or default


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _optional_int(value: object) -> int | None:
    return None if value is None else _int(value)


def _float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _bool(value: object, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


def _money(value: object, amount: float = 0.0) -> dict[str, Any]:
    raw = _as_mapping(value)
    return {
        "amount": _float(raw.get("amount", amount), amount),
        "currency": _text(raw.get("currency"), "RUB"),
    }


def _first(raw: Mapping[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if raw.get(key) is not None:
            return raw[key]
    return default


def _real_page(payload: object, list_key: str) -> tuple[Mapping[str, Any], list[Any]] | None:
    """识别真实信封 result.{items,postings}；非真实结构返回 None。"""
    if not isinstance(payload, Mapping):
        return None
    result = _as_mapping(payload.get("result"))
    rows = result.get(list_key)
    if not isinstance(rows, list):
        return None
    return result, rows


def _timestamp(raw: Mapping[str, Any]) -> str:
    return _text(_first(raw, "updated_at", "updatedAt", "created_at", "createdAt"), UNKNOWN_TIME)


def normalize_seller_info(payload: Mapping[str, Any]) -> dict[str, Any]:
    """真实 seller/info 顶层 company/subscription -> SellerDTO；Mock 结构原样透传。"""
    if not isinstance(payload, Mapping) or "company" not in payload:
        return dict(payload) if isinstance(payload, Mapping) else {}
    company = _as_mapping(payload.get("company"))
    subscription = _as_mapping(payload.get("subscription"))
    # 真实响应无 seller_id；inn 是稳定业务标识，其次退到 legal_name。
    seller_id = _text(company.get("inn")) or _text(company.get("legal_name")) or "lotmi-seller"
    tier = _text(subscription.get("type")).upper()
    # 真实响应无 status；实测订阅为 PREMIUM，按有效订阅映射 active，未知订阅标 unknown。
    subscribed = _bool(subscription.get("is_premium")) or (
        bool(tier) and tier not in {"UNKNOWN", "UNSPECIFIED"}
    )
    return {
        "seller_id": seller_id,
        "name": _text(company.get("name")),
        "status": "active" if subscribed else "unknown",
        "currency": _text(company.get("currency"), "CNY"),
        # 真实响应不返回 created_at：保留空串，不编造时间。
        "created_at": "",
        # 保留 company/subscription/ratings 等额外字段；SellerDTO 默认忽略该键。
        "raw": dict(payload),
    }


def normalize_product(raw: Mapping[str, Any]) -> dict[str, Any]:
    """单条商品字段映射；保留 Lotmi 特有的 offer_id / has_*_stocks / archived。"""
    item = _as_mapping(raw)
    archived = _bool(item.get("archived"))
    product_id = _text(_first(item, "product_id", "productId", "id"))
    offer_id = _text(item.get("offer_id"), product_id)
    sku = _text(item.get("sku"), offer_id)
    if "status" in item and item.get("status") is not None:
        status = _text(item["status"])
    else:
        # 真实响应不返回 status；archived 为唯一可靠的可用状态信号。
        status = "inactive" if archived else "active"
    return {
        "product_id": product_id or offer_id,
        "sku": sku,
        "offer_id": offer_id,
        "name": _text(item.get("name"), offer_id or sku),
        "category": _text(item.get("category")),
        "status": status,
        "price": _money(item.get("price")),
        # has_*_stocks 仅表示是否有库存，真实数量需另查库存接口，不能臆造。
        "stock": _int(item.get("stock"), 0),
        "updated_at": _timestamp(item),
        "has_fbo_stocks": _bool(item.get("has_fbo_stocks")),
        "has_fbs_stocks": _bool(item.get("has_fbs_stocks")),
        "archived": archived,
        "is_discounted": _bool(item.get("is_discounted")),
    }


def normalize_product_page(payload: Mapping[str, Any]) -> dict[str, Any]:
    """result.items -> 内部 Page；last_id -> cursor/last_id；total_items -> total。"""
    parsed = _real_page(payload, "items")
    if parsed is None:
        return dict(payload) if isinstance(payload, Mapping) else {}
    result, rows = parsed
    cursor = _text(_first(result, "last_id", "cursor")) or None
    total = _optional_int(
        result["total_items"] if result.get("total_items") is not None else result.get("total")
    )
    items = [normalize_product(row) for row in rows]
    return {
        "items": items,
        "cursor": cursor,
        "last_id": cursor,
        "has_more": bool(cursor) and (total is None or len(items) < total),
        "total": total,
    }


def normalize_warehouse(raw: Mapping[str, Any]) -> dict[str, Any]:
    """单条仓库字段映射：address_info.address -> address，保留 utc。"""
    item = _as_mapping(raw)
    address_info = _as_mapping(item.get("address_info"))
    return {
        "warehouse_id": _text(_first(item, "warehouse_id", "warehouseId", "id")),
        "name": _text(item.get("name")),
        "status": _text(item.get("status"), "active"),
        "is_primary": _bool(item.get("is_primary")),
        "address": _text(_first(address_info, "address") or item.get("address")),
        "utc": _text(_first(address_info, "utc") or item.get("utc")),
        "updated_at": _timestamp(item),
    }


def normalize_warehouse_list(payload: Mapping[str, Any]) -> dict[str, Any]:
    """顶层 warehouses 数组 -> {"items": [...]}；仓库列表无分页信封。"""
    if not isinstance(payload, Mapping):
        return {}
    rows = payload.get("warehouses")
    if not isinstance(rows, list):
        rows = _as_mapping(payload.get("result")).get("warehouses")
    if not isinstance(rows, list):
        # Mock 返回 {"items": [...]} 或未知结构：原样透传，不破坏既有看板。
        return dict(payload)
    return {"items": [normalize_warehouse(row) for row in rows]}


def normalize_order(raw: Mapping[str, Any]) -> dict[str, Any]:
    """单条 FBS posting -> 内部 OrderDTO；真实 posting 可含 products/items、
    in_process_at、delivery_method 等额外字段，忽略不影响映射。"""
    item = _as_mapping(raw)
    # 真实响应为 products；兼容 items 列表，避免字段缺失导致明细为空。
    products = _as_list(_first(item, "products", "items"))
    items = [
        {
            "sku": _text(_first(_as_mapping(product), "sku", "offer_id")),
            "name": _text(_as_mapping(product).get("name")),
            "quantity": max(1, _int(_as_mapping(product).get("quantity"), 1)),
            "price": _money(_as_mapping(product).get("price")),
        }
        for product in products
    ]
    amount_raw = item.get("amount")
    if isinstance(amount_raw, Mapping):
        amount = _money(amount_raw)
    else:
        total = sum(row["price"]["amount"] * row["quantity"] for row in items)
        amount = _money(None, total)
    posting_number = _text(_first(item, "posting_number", "postingNumber"))
    return {
        "order_id": _text(_first(item, "order_id", "orderId"), posting_number),
        "posting_number": posting_number,
        "status": _text(item.get("status"), "unknown"),
        "amount": amount,
        "created_at": _text(
            _first(item, "created_at", "createdAt", "in_process_at"), UNKNOWN_TIME
        ),
        # 买家信息上游可能包含 PII，内部一律掩码。
        "buyer": "***",
        "items": items,
        "fulfillment": "fbs",
    }


def normalize_order_page(payload: Mapping[str, Any]) -> dict[str, Any]:
    """FBS v4 分页 -> 内部 Page。

    实测 POST /v4/posting/fbs/list HTTP 200 为顶层结构（无 result 信封）：
    顶层 has_next / cursor / postings，且无 total。这里顶层优先读取，
    再回退 result.postings（官方文档/历史样本）；分页字段同源取用。
    真实顶层无 total 时保持 None，绝不臆造；has_next 优先映射到 Page.has_more。
    Mock/内部结构（既无 postings 也无 result.postings）原样透传，不破坏看板。
    """
    if not isinstance(payload, Mapping):
        return {}
    root: Mapping[str, Any] = payload
    rows = payload.get("postings")
    if not isinstance(rows, list):
        # 回退 result.postings；此时分页字段也应从 result 读取。
        result = _as_mapping(payload.get("result"))
        rows = result.get("postings")
        if not isinstance(rows, list):
            return dict(payload)
        root = result
    cursor = _text(_first(root, "cursor", "last_id")) or None
    # 顶层无 total：留空/None，不编造。
    total = _optional_int(root.get("total"))
    items = [normalize_order(row) for row in rows]
    if "has_next" in root:
        # 真实响应显式给出后续页标志，优先采用。
        has_more = _bool(root.get("has_next"))
    else:
        has_more = bool(cursor) and (total is None or len(items) < total)
    return {
        "items": items,
        "cursor": cursor,
        "last_id": cursor,
        "has_more": has_more,
        "total": total,
    }
