"""下拉选项：类目树扁平化、属性 is_required、字典值分页、TTL 缓存、历史商品。"""

from __future__ import annotations

import httpx

from server.app import options
from server.tests.conftest import build_client, default_handler


def test_flatten_category_tree_keeps_category_and_type():
    entries = options.flatten_category_tree(
        {
            "result": [
                {
                    "description_category_id": 1,
                    "category_name": "服装",
                    "children": [
                        {
                            "description_category_id": 2,
                            "category_name": "夹克",
                            "type_id": 93137,
                            "type_name": "夹克",
                        }
                    ],
                }
            ]
        }
    )
    assert entries == [
        {
            "description_category_id": 2,
            "category_name": "夹克",
            "category_path": "服装 > 夹克",
            "type_id": 93137,
            "type_name": "夹克",
            "disabled": False,
        }
    ]


def test_flatten_inherits_parent_category_id_and_disabled():
    entries = options.flatten_category_tree(
        {
            "result": [
                {
                    "description_category_id": 200001520,
                    "category_name": "运动服",
                    "children": [{"type_id": 971101865, "type_name": "骑行服装", "disabled": True}],
                }
            ]
        }
    )
    assert entries[0]["description_category_id"] == 200001520
    assert entries[0]["disabled"] is True


def test_category_options_from_upstream(client, store):
    entries = options.category_options(client, store)
    keys = {(e["description_category_id"], e["type_id"]) for e in entries}
    assert (200000933, 93137) in keys
    assert (200001520, 971101865) in keys


def test_category_attributes_expose_is_required(client, store):
    attributes = options.category_attributes(
        client, store, category_id=200000933, type_id=93137
    )
    required = options.required_attribute_ids(attributes)
    assert sorted(required) == [31, 4295, 8229, 9163, 10096]
    assert attributes[0]["is_required"] is True
    assert any(a["id"] == 4191 and a["is_required"] is False for a in attributes)


def test_attribute_options_only_prefetch_required_dictionary_values(client, store, recorder):
    enriched = options.attribute_options(
        client, store, category_id=200000933, type_id=93137
    )
    required = [a for a in enriched if a["is_required"]]
    assert all(a["values"] for a in required)
    optional = [a for a in enriched if not a["is_required"]]
    assert optional and optional[0]["values"] == []
    # 可选属性不预取字典值，避免一次选类目打几十个上游请求
    assert recorder.paths().count("/v1/description-category/attribute/values") == len(required)


def test_category_tree_is_cached(client, store, recorder):
    options.category_options(client, store)
    options.category_options(client, store)
    assert recorder.paths().count("/v1/description-category/tree") == 1


def test_cache_expiry_triggers_refetch(client, store, recorder):
    options.category_options(client, store)
    store.set_cache(options.CATEGORY_TREE_KEY, {"result": []}, 0)
    entries = options.category_options(client, store)
    assert recorder.paths().count("/v1/description-category/tree") == 2
    assert entries  # 过期后重新拉取到真实数据


def test_attribute_values_paging(settings, store, recorder):
    pages = {
        None: {
            "result": [{"id": 1, "value": "A"}, {"id": 2, "value": "B"}],
            "has_next": True,
        },
        2: {"result": [{"id": 3, "value": "C"}], "has_next": False},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/description-category/attribute/values":
            import json

            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json=pages[body.get("last_value_id")])
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    values = options.attribute_values(
        client, store, category_id=200000933, type_id=93137, attribute_id=31
    )
    assert [v["value"] for v in values] == ["A", "B", "C"]


def test_history_products_uses_list_then_info(settings, store, recorder):
    import json

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v3/product/list":
            body = json.loads(request.content.decode("utf-8"))
            if not body.get("last_id"):
                return httpx.Response(
                    200,
                    json={
                        "result": {
                            "items": [{"product_id": 1, "offer_id": "OLD-1"}],
                            "last_id": "cursor-1",
                        }
                    },
                )
            return httpx.Response(200, json={"result": {"items": [], "last_id": ""}})
        if path == "/v3/product/info/list":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "offer_id": "OLD-1",
                            "name": "Старая куртка",
                            "description_category_id": 200000933,
                            "type_id": 93137,
                        }
                    ]
                },
            )
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    history = options.history_products(client, store)
    assert history == [
        {
            "offer_id": "OLD-1",
            "name": "Старая куртка",
            "description_category_id": 200000933,
            "type_id": 93137,
        }
    ]
    # 第二次走 1h TTL 缓存
    options.history_products(client, store)
    assert recorder.paths().count("/v3/product/list") == 2
