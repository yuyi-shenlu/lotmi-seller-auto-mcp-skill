"""端点/动词映射：全部 POST + JSON，空参 {}。"""

from __future__ import annotations

from app.api.endpoint_contract import EndpointContract
from app.config import ApiProvider, Settings


def test_all_endpoints_are_post_and_empty_body_is_json_object(test_settings: Settings) -> None:
    contract = EndpointContract(test_settings)
    specs = contract.all()
    assert set(specs) == {
        "get_seller_info",
        "list_warehouses",
        "list_products",
        "list_orders",
        "create_product",
        "ship_order",
        # LOTMI-LISTING-001 新增契约项（架构 §6.4）
        "import_info",
        "category_tree",
        "category_attribute",
        "category_attribute_values",
        "product_info_limit",
    }
    for spec in specs.values():
        assert spec.method == "POST"
        assert EndpointContract.default_body(spec, None) == {}


def test_seller_info_and_products_candidates_are_configurable() -> None:
    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.MOCK,
        seller_info_path="/custom/seller",
        seller_info_fallback_path="/custom/fallback",
        use_seller_info_fallback=True,
        list_products_path="/v9/product/list",
    )
    contract = EndpointContract(settings)
    assert contract.candidates("get_seller_info") == ["/custom/fallback", "/custom/seller"]
    assert contract.get("list_products").path == "/v9/product/list"


def test_official_defaults_for_base_url_and_endpoint_versions() -> None:
    settings = Settings(_env_file=None, api_provider=ApiProvider.MOCK)
    assert settings.base_url == "https://api-seller.lotmi.cn"
    assert settings.list_warehouses_path == "/v2/warehouse/list"
    assert settings.list_orders_path == "/v4/posting/fbs/list"
    contract = EndpointContract(settings)
    assert contract.get("list_warehouses").path == "/v2/warehouse/list"
    assert contract.get("list_orders").path == "/v4/posting/fbs/list"


def test_warehouse_candidates_put_v2_first_and_v1_fallback() -> None:
    settings = Settings(_env_file=None, api_provider=ApiProvider.MOCK)
    contract = EndpointContract(settings)
    assert contract.warehouse_paths == ["/v2/warehouse/list", "/v1/warehouse/list"]
    assert contract.candidates("list_warehouses") == ["/v2/warehouse/list", "/v1/warehouse/list"]


def test_minimal_body_contains_official_required_fields() -> None:
    settings = Settings(_env_file=None, api_provider=ApiProvider.MOCK)
    contract = EndpointContract(settings)

    warehouses = contract.minimal_body("list_warehouses")
    assert warehouses["limit"] == 10
    assert "cursor" in warehouses and "warehouse_ids" in warehouses

    products = contract.minimal_body("list_products")
    assert products["filter"]["visibility"] == "ALL"
    assert products["limit"] == 100
    assert "last_id" in products

    orders = contract.minimal_body("list_orders")
    assert "filter" in orders and "limit" in orders
    assert orders["filter"]["since"].endswith("Z")
    assert orders["filter"]["to"].endswith("Z")
    assert "cursor" in orders
    assert set(contract.get("list_orders").required_fields) == {
        "filter",
        "limit",
        "filter.since",
        "filter.to",
    }

    assert contract.minimal_body("get_seller_info") == {}


def test_write_endpoints_marked_write() -> None:
    settings = Settings(_env_file=None, api_provider=ApiProvider.MOCK)
    contract = EndpointContract(settings)
    assert contract.get("create_product").operation == "write"
    assert contract.get("ship_order").operation == "write"
