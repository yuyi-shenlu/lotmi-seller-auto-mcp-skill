"""下拉选项：类目树、类目属性（含 is_required）、属性字典值、历史商品类目/类型。

类目树原始响应 827 KB，属性字典可达数千值——不进缓存的话每次开页面都要打上游，
所以类目/属性 24h、历史商品 1h TTL（架构 §6）。
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

from .lotmi_client import LotmiClient
from .store import Store

CATEGORY_TTL_SECONDS = 24 * 3600
ATTRIBUTE_TTL_SECONDS = 24 * 3600
HISTORY_TTL_SECONDS = 3600

# 官方单页上限 2000；超出 3 页的大字典（如品牌）在下拉里会被截断
ATTRIBUTE_VALUES_PAGE_LIMIT = 2000
ATTRIBUTE_VALUES_MAX_PAGES = 3
HISTORY_PAGE_LIMIT = 100
HISTORY_MAX_PAGES = 5
INFO_CHUNK_SIZE = 100

CATEGORY_TREE_KEY = "category_tree"
HISTORY_KEY = "history_products"


def _cached(store: Store, key: str, ttl: int, fetch: Callable[[], Any]) -> Any:
    hit = store.get_cache(key)
    if hit is not None:
        return hit
    payload = fetch()
    store.set_cache(key, payload, ttl)
    return payload


def _walk_tree(
    nodes: Any,
    cat_path: list[str],
    cat_id: int | None,
    out: list[dict[str, Any]],
) -> None:
    for node in nodes or []:
        if not isinstance(node, Mapping):
            continue
        name = node.get("category_name")
        node_cat_id = node.get("description_category_id")
        path = cat_path + [str(name)] if name else cat_path
        effective_id = int(node_cat_id) if node_cat_id is not None else cat_id
        type_id = node.get("type_id")
        if type_id is not None and effective_id is not None:
            out.append(
                {
                    "description_category_id": effective_id,
                    "category_name": path[-1] if path else "",
                    "category_path": " > ".join(path),
                    "type_id": int(type_id),
                    "type_name": str(node.get("type_name") or ""),
                    "disabled": bool(node.get("disabled")),
                }
            )
        _walk_tree(node.get("children"), path, effective_id, out)


def flatten_category_tree(tree: Any) -> list[dict[str, Any]]:
    """把类目树压成「一条 = 一个可创建商品的 (类目, 类型)」，前端据此渲染两级下拉。"""
    roots = tree.get("result") if isinstance(tree, Mapping) else tree
    entries: list[dict[str, Any]] = []
    _walk_tree(roots, [], None, entries)
    seen: set[tuple[int, int]] = set()
    unique: list[dict[str, Any]] = []
    for entry in entries:
        key = (entry["description_category_id"], entry["type_id"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(entry)
    unique.sort(key=lambda e: (e["category_path"], e["type_name"]))
    return unique


def category_options(client: LotmiClient, store: Store) -> list[dict[str, Any]]:
    tree = _cached(
        store, CATEGORY_TREE_KEY, CATEGORY_TTL_SECONDS, lambda: client.category_tree()
    )
    return flatten_category_tree(tree)


def category_attributes(
    client: LotmiClient, store: Store, *, category_id: int, type_id: int
) -> list[dict[str, Any]]:
    key = f"category_attributes:{int(category_id)}:{int(type_id)}"

    def fetch() -> list[dict[str, Any]]:
        payload = client.category_attributes(
            description_category_id=int(category_id), type_id=int(type_id)
        )
        raw = payload.get("result") if isinstance(payload, Mapping) else payload
        attributes: list[dict[str, Any]] = []
        for entry in raw or []:
            if not isinstance(entry, Mapping):
                continue
            attributes.append(
                {
                    "id": int(entry.get("id") or 0),
                    "name": str(entry.get("name") or ""),
                    "description": str(entry.get("description") or ""),
                    "type": str(entry.get("type") or ""),
                    "is_required": bool(entry.get("is_required")),
                    "is_collection": bool(entry.get("is_collection")),
                    "is_aspect": bool(entry.get("is_aspect")),
                    "dictionary_id": int(entry.get("dictionary_id") or 0),
                    "attribute_complex_id": int(entry.get("attribute_complex_id") or 0),
                    "group_id": int(entry.get("group_id") or 0),
                    "group_name": str(entry.get("group_name") or ""),
                    "max_value_count": int(entry.get("max_value_count") or 0),
                }
            )
        attributes.sort(key=lambda a: (not a["is_required"], a["id"]))
        return attributes

    return _cached(store, key, ATTRIBUTE_TTL_SECONDS, fetch)


def attribute_values(
    client: LotmiClient,
    store: Store,
    *,
    category_id: int,
    type_id: int,
    attribute_id: int,
) -> list[dict[str, Any]]:
    key = f"attribute_values:{int(category_id)}:{int(type_id)}:{int(attribute_id)}"

    def fetch() -> list[dict[str, Any]]:
        values: list[dict[str, Any]] = []
        last_value_id: int | None = None
        for _ in range(ATTRIBUTE_VALUES_MAX_PAGES):
            payload = client.attribute_values(
                description_category_id=int(category_id),
                type_id=int(type_id),
                attribute_id=int(attribute_id),
                limit=ATTRIBUTE_VALUES_PAGE_LIMIT,
                last_value_id=last_value_id,
            )
            raw = payload.get("result") if isinstance(payload, Mapping) else payload
            page = [entry for entry in (raw or []) if isinstance(entry, Mapping)]
            values.extend(
                {
                    "id": int(entry.get("id") or 0),
                    "value": str(entry.get("value") or ""),
                    "info": str(entry.get("info") or ""),
                    "picture": str(entry.get("picture") or ""),
                }
                for entry in page
            )
            if not page or not payload.get("has_next"):
                break
            last_value_id = int(page[-1].get("id") or 0)
        return values

    return _cached(store, key, ATTRIBUTE_TTL_SECONDS, fetch)


def attribute_options(
    client: LotmiClient, store: Store, *, category_id: int, type_id: int
) -> list[dict[str, Any]]:
    """属性 + 字典值。字典值只对必填属性预取，避免一次选类目打几十个上游请求。"""
    attributes = category_attributes(
        client, store, category_id=category_id, type_id=type_id
    )
    enriched: list[dict[str, Any]] = []
    for attribute in attributes:
        item = dict(attribute)
        item["is_dictionary"] = item["dictionary_id"] > 0
        item["values"] = []
        if item["is_required"] and item["is_dictionary"]:
            item["values"] = attribute_values(
                client,
                store,
                category_id=category_id,
                type_id=type_id,
                attribute_id=item["id"],
            )
        enriched.append(item)
    return enriched


def required_attribute_ids(attributes: list[Mapping[str, Any]]) -> list[int]:
    return [int(a["id"]) for a in attributes if a.get("is_required")]


def history_products(client: LotmiClient, store: Store) -> list[dict[str, Any]]:
    """历史商品的真实类目/类型/标题。

    官方 `/v3/product/info/list` 响应**不含 attributes 字段**，因此历史属性值无法从该接口取得；
    属性候选一律来自 `/v1/description-category/attribute/values` 字典。
    """

    def fetch() -> list[dict[str, Any]]:
        offer_ids: list[str] = []
        last_id = ""
        for _ in range(HISTORY_MAX_PAGES):
            payload = client.product_list(last_id=last_id, limit=HISTORY_PAGE_LIMIT)
            result = payload.get("result") if isinstance(payload, Mapping) else {}
            items = (result or {}).get("items") or []
            offer_ids.extend(
                str(entry["offer_id"])
                for entry in items
                if isinstance(entry, Mapping) and entry.get("offer_id")
            )
            last_id = str((result or {}).get("last_id") or "")
            if not items or not last_id:
                break
        history: list[dict[str, Any]] = []
        for start in range(0, len(offer_ids), INFO_CHUNK_SIZE):
            chunk = offer_ids[start : start + INFO_CHUNK_SIZE]
            payload = client.product_info_list(offer_ids=chunk)
            items = payload.get("items") if isinstance(payload, Mapping) else None
            if items is None and isinstance(payload, Mapping):
                items = (payload.get("result") or {}).get("items")
            for entry in items or []:
                if not isinstance(entry, Mapping):
                    continue
                history.append(
                    {
                        "offer_id": str(entry.get("offer_id") or ""),
                        "name": str(entry.get("name") or ""),
                        "description_category_id": int(
                            entry.get("description_category_id") or 0
                        ),
                        "type_id": int(entry.get("type_id") or 0),
                    }
                )
        return history

    return _cached(store, HISTORY_KEY, HISTORY_TTL_SECONDS, fetch)
