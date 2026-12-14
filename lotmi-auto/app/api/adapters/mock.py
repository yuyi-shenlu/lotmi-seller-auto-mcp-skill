"""Mock 数据源：示例数据，不提供真实店铺数据。

前端与文档必须标注「演示数据/Mock」，不得用于经营决策或对账。
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from app.api.client import SellerApiClient
from app.domains.common import to_utc_iso

SELLER_FIXTURE = {
    "seller_id": "seller-1001",
    "name": "Lotmi Demo Shop",
    "status": "active",
    "currency": "RUB",
    "created_at": to_utc_iso("2026-01-05T09:00:00+03:00"),
}

WAREHOUSE_FIXTURES = [
    {
        "warehouse_id": "wh-001",
        "name": "主仓 · 演示",
        "status": "active",
        "is_primary": True,
        "address": "Demo Address 1",
        "updated_at": to_utc_iso("2026-12-01T10:00:00+03:00"),
    },
    {
        "warehouse_id": "wh-002",
        "name": "备用仓 · 演示",
        "status": "active",
        "is_primary": False,
        "address": "Demo Address 2",
        "updated_at": to_utc_iso("2026-11-28T12:30:00+03:00"),
    },
]

_PRODUCT_SEED = [
    ("p-1001", "SKU-1001", "无线蓝牙耳机", "电子产品", "active", 1290.0, 42),
    ("p-1002", "SKU-1002", "便携充电宝", "电子产品", "active", 890.0, 18),
    ("p-1003", "SKU-1003", "厨房收纳盒", "家居", "active", 450.0, 6),
    ("p-1004", "SKU-1004", "运动水壶", "运动", "inactive", 620.0, 0),
    ("p-1005", "SKU-1005", "宠物牵引绳", "宠物", "active", 720.0, 33),
    ("p-1006", "SKU-1006", "桌面台灯", "家居", "draft", 1990.0, 12),
    ("p-1007", "SKU-1007", "手机支架", "电子产品", "active", 390.0, 75),
    ("p-1008", "SKU-1008", "旅行洗漱包", "箱包", "active", 580.0, 9),
    ("p-1009", "SKU-1009", "瑜伽垫", "运动", "active", 1450.0, 21),
    ("p-1010", "SKU-1010", "咖啡滤纸", "家居", "inactive", 210.0, 0),
    ("p-1011", "SKU-1011", "儿童积木", "玩具", "active", 1680.0, 15),
    ("p-1012", "SKU-1012", "车载吸尘器", "汽车用品", "active", 2450.0, 4),
]

PRODUCT_FIXTURES = [
    {
        "product_id": pid,
        "sku": sku,
        "name": name,
        "category": category,
        "status": status,
        "price": {"amount": price, "currency": "RUB"},
        "stock": stock,
        "updated_at": to_utc_iso(f"2026-12-{1 + (i % 10):02d}T10:00:00+03:00"),
    }
    for i, (pid, sku, name, category, status, price, stock) in enumerate(_PRODUCT_SEED)
]

_ORDER_SEED = [
    ("o-2001", "FBS-0001", "awaiting_packaging", 1290.0),
    ("o-2002", "FBS-0002", "awaiting_deliver", 890.0),
    ("o-2003", "FBS-0003", "delivering", 450.0),
    ("o-2004", "FBS-0004", "delivered", 720.0),
    ("o-2005", "FBS-0005", "awaiting_packaging", 390.0),
    ("o-2006", "FBS-0006", "delivered", 1450.0),
    ("o-2007", "FBS-0007", "cancelled", 620.0),
    ("o-2008", "FBS-0008", "delivering", 1680.0),
    ("o-2009", "FBS-0009", "awaiting_deliver", 580.0),
    ("o-2010", "FBS-0010", "delivered", 2450.0),
]

ORDER_FIXTURES = [
    {
        "order_id": oid,
        "posting_number": posting,
        "status": status,
        "amount": {"amount": amount, "currency": "RUB"},
        "created_at": to_utc_iso(f"2026-12-{1 + (i % 10):02d}T08:30:00+03:00"),
        "buyer": "***",
        "fulfillment": "fbs",
        "items": [
            {
                "sku": PRODUCT_FIXTURES[i % len(PRODUCT_FIXTURES)]["sku"],
                "name": PRODUCT_FIXTURES[i % len(PRODUCT_FIXTURES)]["name"],
                "quantity": 1,
                "price": {"amount": amount, "currency": "RUB"},
            }
        ],
    }
    for i, (oid, posting, status, amount) in enumerate(_ORDER_SEED)
]


def _paginate(items: list[dict[str, Any]], cursor: Optional[str], limit: int) -> dict[str, Any]:
    try:
        offset = int(cursor) if cursor else 0
    except ValueError:
        offset = 0
    offset = max(0, offset)
    page_items = items[offset : offset + limit]
    has_more = offset + limit < len(items)
    return {
        "items": page_items,
        "cursor": str(offset + limit) if has_more else None,
        "has_more": has_more,
    }


class MockAdapter(SellerApiClient):
    """演示适配器：所有数据均为 fixture，不触网、不写库。"""

    def get_seller_info(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        return dict(SELLER_FIXTURE)

    def list_warehouses(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        return {"items": [dict(item) for item in WAREHOUSE_FIXTURES]}

    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        items = [dict(item) for item in PRODUCT_FIXTURES]
        if status:
            items = [item for item in items if item["status"] == status]
        return _paginate(items, cursor, limit)

    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        items = [dict(item) for item in ORDER_FIXTURES]
        # 状态区间过滤：按固定顺序比较，演示用
        order_of_status = ["awaiting_packaging", "awaiting_deliver", "delivering", "delivered", "cancelled"]
        if status_from:
            if "T" in status_from or status_from.count("-") >= 2:
                boundary = to_utc_iso(status_from)
                items = [item for item in items if item["created_at"] >= boundary]
            else:
                start = order_of_status.index(status_from) if status_from in order_of_status else 0
                items = [item for item in items if order_of_status.index(item["status"]) >= start]
        if status_to:
            if "T" in status_to or status_to.count("-") >= 2:
                boundary = to_utc_iso(status_to)
                items = [item for item in items if item["created_at"] <= boundary]
            else:
                end = order_of_status.index(status_to) if status_to in order_of_status else len(order_of_status) - 1
                items = [item for item in items if order_of_status.index(item["status"]) <= end]
        return _paginate(items, cursor, limit)
