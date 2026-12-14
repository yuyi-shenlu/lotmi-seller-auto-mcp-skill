"""端点/HTTP 动词映射表（架构 §6.1）。

所有业务端点均为 POST + application/json；default_body 空参仍发送 {}。
真实调用额外使用 minimal_body(key) 提供最小合法请求体，避免上游 400。
路径与版本全部由配置注入。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.config import Settings


def _iso_z(moment: datetime) -> str:
    """UTC ISO8601，带毫秒与 Z 后缀。"""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


@dataclass(frozen=True)
class EndpointSpec:
    key: str
    path: str
    method: str
    operation: str  # read | write
    description: str
    body_param: str = "object"
    required_fields: tuple[str, ...] = ()


class EndpointContract:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._specs: Dict[str, EndpointSpec] = self._build()

    def _build(self) -> Dict[str, EndpointSpec]:
        s = self.settings
        specs: List[EndpointSpec] = [
            EndpointSpec(
                "get_seller_info",
                s.seller_info_paths[0],
                "POST",
                "read",
                "卖家信息（双候选 C1，配置化）",
            ),
            EndpointSpec(
                "list_warehouses",
                s.list_warehouses_path,
                "POST",
                "read",
                "仓库列表（v2 首选，v1 回退）；请求体 limit 必填",
                required_fields=("limit",),
            ),
            EndpointSpec(
                "list_products",
                s.list_products_paths[0],
                "POST",
                "read",
                "商品列表（v3/v2 回退 C6）；filter 必填，分页用 last_id，总数用 total_items",
                required_fields=("filter", "limit"),
            ),
            EndpointSpec(
                "list_orders",
                s.list_orders_path,
                "POST",
                "read",
                "FBS 货件/订单列表；filter/limit/filter.since/filter.to 必填，分页用 cursor",
                required_fields=("filter", "limit", "filter.since", "filter.to"),
            ),
            EndpointSpec(
                "create_product",
                s.create_product_path,
                "POST",
                "write",
                "商品批量刊登 /v3/product/import（写占位，默认禁写，≤100 件/批）",
                required_fields=("items",),
            ),
            EndpointSpec(
                "ship_order",
                s.ship_order_path,
                "POST",
                "write",
                "发货回传（写占位，默认禁写）",
            ),
            # ---- LOTMI-LISTING-001 新增契约项（架构 §6.4，全部只读除 import_info 属查询）----
            EndpointSpec(
                "import_info",
                "/v1/product/import/info",
                "POST",
                "read",
                "批量导入任务逐项结果查询；task_id 必填",
                required_fields=("task_id",),
            ),
            EndpointSpec(
                "category_tree",
                "/v1/description-category/tree",
                "POST",
                "read",
                "类目树（只读，供人工选叶子类目）",
            ),
            EndpointSpec(
                "category_attribute",
                "/v1/description-category/attribute",
                "POST",
                "read",
                "类目属性清单（只读，供 is_required 属性复核）",
                required_fields=("description_category_id", "type_id"),
            ),
            EndpointSpec(
                "category_attribute_values",
                "/v1/description-category/attribute/values",
                "POST",
                "read",
                "属性字典值（只读，供字典值校验）",
                required_fields=("attribute_id",),
            ),
            EndpointSpec(
                "product_info_limit",
                "/v4/product/info/limit",
                "POST",
                "read",
                "商品创建配额查询（只读，提交前预检）",
            ),
        ]
        return {spec.key: spec for spec in specs}

    def get(self, key: str) -> EndpointSpec:
        try:
            return self._specs[key]
        except KeyError as exc:
            raise KeyError(f"未知端点契约: {key}") from exc

    @property
    def warehouse_paths(self) -> List[str]:
        """仓库列表双候选路径：v2 首选，v1 回退。"""
        return list(self.settings.warehouse_paths)

    def candidates(self, key: str) -> List[str]:
        """C1/C6 双候选路径；业务调用首选，H3 诊断可逐一尝试。"""
        if key == "get_seller_info":
            return list(self.settings.seller_info_paths)
        if key == "list_warehouses":
            return self.warehouse_paths
        if key == "list_products":
            return list(self.settings.list_products_paths)
        return [self.get(key).path]

    def all(self) -> Dict[str, EndpointSpec]:
        return dict(self._specs)

    @staticmethod
    def default_body(endpoint: EndpointSpec, params: dict | None) -> dict:
        """空参也发送 {}，并维持 Content-Type: application/json。"""
        return dict(params or {})

    def minimal_body(self, key: str) -> Dict[str, Any]:
        """按端点返回最小合法请求体模板（只含必填/实测必需字段）。

        官方实测：仓库 list 需 limit；商品 list 不传 filter 返回 400；
        FBS 订单 list 需 filter + limit，且 filter.since/filter.to 必填。
        未列出的端点（卖家信息、写占位）返回 {}，保持原空参语义。
        """
        self.get(key)  # 未知 key 沿用统一 KeyError
        if key == "list_warehouses":
            return {"cursor": "", "limit": 10, "warehouse_ids": []}
        if key == "list_products":
            return {"filter": {"visibility": "ALL"}, "last_id": "", "limit": 100}
        if key == "list_orders":
            now = datetime.now(timezone.utc)
            return {
                "filter": {
                    "since": _iso_z(now - timedelta(days=30)),
                    "to": _iso_z(now),
                },
                "limit": 100,
                "cursor": "",
            }
        if key == "import_info":
            return {"task_id": ""}
        if key == "category_tree":
            return {"language_name": "DEFAULT"}
        if key == "category_attribute":
            return {"description_category_id": 0, "type_id": 0, "language_name": "DEFAULT"}
        if key == "category_attribute_values":
            return {"attribute_id": 0, "language_name": "DEFAULT"}
        return {}
