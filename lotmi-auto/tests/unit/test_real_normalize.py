"""真实响应归一化单测：只使用脱敏/内联样本，不触网、不读密钥。"""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from typing import Any, Mapping, Optional, Tuple

import pytest
from pydantic import SecretStr

from app.api.adapters.ozon_compat import OzonCompatAdapter
from app.api.base import ApiBase
from app.api.errors import AppError, ErrorCode
from app.api.factory import build_client, data_mode
from app.api.normalize import (
    normalize_order_page,
    normalize_product_page,
    normalize_seller_info,
    normalize_warehouse_list,
)
from app.config import ApiProvider, Settings
from app.domains.catalog.dto import ProductDTO, SellerDTO, WarehouseDTO
from app.domains.catalog.service import CatalogService
from app.domains.common import Page
from app.domains.order.dto import OrderDTO
from app.domains.order.service import OrderService

# 等价于 data/real-response-samples.json 的脱敏内联结构（数值已替换）。
PRODUCT_SAMPLE: dict[str, Any] = {
    "result": {
        "items": [
            {
                "product_id": 6970906782,
                "offer_id": "F-108",
                "sku": 6970906783,
                "has_fbo_stocks": False,
                "has_fbs_stocks": True,
                "archived": False,
                "is_discounted": False,
                "quants": [],
            },
            {
                "product_id": 6970906790,
                "offer_id": "Y-121",
                "sku": 6970906791,
                "has_fbo_stocks": False,
                "has_fbs_stocks": True,
                "archived": True,
                "is_discounted": True,
                "quants": [],
            },
        ],
        "total": 41,
        "last_id": "WzY5NzA5MDY3ODIsNjk3MDkwNjc4Ml0=",
        "total_items": 41,
    }
}

WAREHOUSE_SAMPLE: dict[str, Any] = {
    "warehouses": [
        {
            "warehouse_id": 1001,
            "name": "OGL物流",
            "address_info": {
                "address": "China, Guangdong Sheng, Dongguan, Room 301",
                "utc": "UTC+08:00",
            },
            "first_mile": {"type": "PICK_UP"},
        },
        {
            "warehouse_id": 1002,
            "name": "GUOO Dongguan 3",
            "address_info": {
                "address": "China, Guangdong Sheng, Dongguan, Wangsha Road",
                "utc": "UTC+08:00",
            },
            "first_mile": None,
        },
    ]
}

# 兼容样本：官方文档/历史 result.postings 信封结构，保留回归覆盖。
ORDER_SAMPLE: dict[str, Any] = {
    "result": {
        "postings": [
            {
                "posting_number": "FBS-0001",
                "order_id": 2001,
                "status": "awaiting_packaging",
                "created_at": "2026-12-12T10:00:00Z",
                "products": [
                    {
                        "sku": "SKU-1001",
                        "name": "蓝牙耳机",
                        "quantity": 2,
                        "price": {"amount": "10.5", "currency": "RUB"},
                    }
                ],
            }
        ],
        "cursor": "next-cursor",
        "total": 9,
    }
}

# 等价 POST /v4/posting/fbs/list 真实顶层结构（脱敏内联，数值已替换）。
# 顶层 postings/cursor/has_next，无 result 信封、无 total。
ORDER_REAL_SAMPLE: dict[str, Any] = {
    "has_next": True,
    "cursor": "next-cursor-real",
    "postings": [
        {
            "posting_number": "0102196043-0169-5",
            "order_id": 40101610843,
            "order_number": "0102196043-0169",
            "status": "delivering",
            "substatus": "posting_on_way_to_city",
            "in_process_at": "2026-11-20T08:30:00Z",
            "delivery_method": {
                "id": 1020005037301540,
                "name": "Доставка",
                "warehouse_id": 1020005037301540,
                "warehouse": "OGL物流",
            },
            "products": [
                {
                    "sku": "SKU-R-1001",
                    "name": "测试商品",
                    "quantity": 1,
                    "price": {"amount": "599.0", "currency": "RUB"},
                }
            ],
            "amount": {"amount": "599.0", "currency": "RUB"},
        },
        {
            "posting_number": "0102196043-0170-5",
            "order_id": 40101610844,
            "status": "awaiting_packaging",
            "in_process_at": "2026-11-21T09:00:00Z",
            # 明细用 items 字段验证兼容分支。
            "items": [
                {
                    "sku": "SKU-R-1002",
                    "name": "测试商品2",
                    "quantity": 2,
                    "price": {"amount": "10.5", "currency": "RUB"},
                }
            ],
        },
    ],
}

# 等价于 POST /v1/seller/info 的真实顶层结构；inn 等数值已脱敏。
SELLER_SAMPLE: dict[str, Any] = {
    "company": {
        "name": "Wild path",
        "legal_name": "Dongguan Demo Clothing Store (Individual Business)",
        "inn": "000000000000",
        "currency": "CNY",
        "country": "CHN",
        "ownership_form": "",
        "tax_system": "UNSPECIFIED",
    },
    "subscription": {"is_premium": True, "type": "PREMIUM"},
    "ratings": [
        {
            "name": "Жалобы по FBO",
            "rating": "rating_delivery_complaints_fbo",
            "current_value": None,
            "value_type": "RATIO",
            "status": "UNKNOWN",
        }
    ],
}


def test_product_normalization_maps_pagination_and_dto_fields() -> None:
    page = normalize_product_page(PRODUCT_SAMPLE)

    assert page["cursor"] == page["last_id"] == PRODUCT_SAMPLE["result"]["last_id"]
    assert page["total"] == 41
    assert page["has_more"] is True

    first = page["items"][0]
    assert first["product_id"] == "6970906782"
    assert first["sku"] == "6970906783"
    assert first["offer_id"] == "F-108"
    assert first["has_fbo_stocks"] is False
    assert first["has_fbs_stocks"] is True
    assert first["archived"] is False

    dto_page = Page[ProductDTO].model_validate(page)
    assert isinstance(dto_page.items[0], ProductDTO)
    assert dto_page.cursor == dto_page.last_id == PRODUCT_SAMPLE["result"]["last_id"]
    assert dto_page.total == 41
    assert dto_page.items[0].status == "active"
    assert dto_page.items[1].status == "inactive"  # archived=true 映射为 inactive
    assert dto_page.items[1].archived is True
    assert dto_page.items[0].price.amount == 0.0  # 真实响应无价格，不臆造


def test_product_total_falls_back_and_missing_cursor_stops_pagination() -> None:
    payload = deepcopy(PRODUCT_SAMPLE)
    del payload["result"]["total_items"]
    payload["result"]["total"] = 7
    payload["result"]["last_id"] = ""

    page = normalize_product_page(payload)
    assert page["total"] == 7
    assert page["cursor"] is None and page["last_id"] is None
    assert page["has_more"] is False


def test_normalizers_are_pure_and_mock_structures_pass_through() -> None:
    snapshot = json.dumps(PRODUCT_SAMPLE, sort_keys=True)
    normalize_product_page(PRODUCT_SAMPLE)
    assert json.dumps(PRODUCT_SAMPLE, sort_keys=True) == snapshot

    mock_products = {"items": [{"product_id": "p-1", "sku": "SKU-1"}], "cursor": None}
    mock_warehouses = {"items": [{"warehouse_id": "wh-1"}]}
    mock_orders = {"items": [{"order_id": "o-1"}], "cursor": None}
    assert normalize_product_page(mock_products) == mock_products
    assert normalize_warehouse_list(mock_warehouses) == mock_warehouses
    assert normalize_order_page(mock_orders) == mock_orders


def test_seller_normalization_maps_real_top_level_structure() -> None:
    normalized = normalize_seller_info(SELLER_SAMPLE)

    assert normalized["seller_id"] == SELLER_SAMPLE["company"]["inn"]
    assert normalized["name"] == "Wild path"
    assert normalized["currency"] == "CNY"
    assert normalized["status"] == "active"
    assert normalized["created_at"] == ""  # 真实响应无该字段，不编造时间
    assert normalized["raw"]["subscription"]["type"] == "PREMIUM"


def test_seller_normalization_passes_through_mock_structure() -> None:
    mock_seller = {
        "seller_id": "seller-1001",
        "name": "Lotmi Demo Shop",
        "status": "active",
        "currency": "RUB",
        "created_at": "2026-01-05T09:00:00Z",
    }
    snapshot = json.dumps(mock_seller, sort_keys=True)

    normalized = normalize_seller_info(mock_seller)

    assert normalized == mock_seller
    assert json.dumps(mock_seller, sort_keys=True) == snapshot


def test_warehouse_normalization_reads_top_level_array() -> None:
    page = normalize_warehouse_list(WAREHOUSE_SAMPLE)

    assert "cursor" not in page and "total" not in page
    assert len(page["items"]) == 2
    first = page["items"][0]
    assert first["warehouse_id"] == "1001"
    assert first["name"] == "OGL物流"
    assert first["address"] == "China, Guangdong Sheng, Dongguan, Room 301"
    assert first["utc"] == "UTC+08:00"

    dtos = [WarehouseDTO.model_validate(item) for item in page["items"]]
    assert dtos[0].name == "OGL物流" and dtos[0].utc == "UTC+08:00"
    assert dtos[1].warehouse_id == "1002"


def test_order_normalization_still_supports_result_envelope() -> None:
    """兼容路径：result.postings 文档/历史结构继续可用（回归保护）。"""
    page = normalize_order_page(ORDER_SAMPLE)

    assert page["cursor"] == page["last_id"] == "next-cursor"
    assert page["total"] == 9
    assert page["has_more"] is True
    row = page["items"][0]
    assert row["order_id"] == "2001"
    assert row["posting_number"] == "FBS-0001"
    assert row["buyer"] == "***"  # 不暴露 PII
    assert row["amount"]["amount"] == 21.0

    dto_page = Page[OrderDTO].model_validate(page)
    assert dto_page.items[0].fulfillment == "fbs"
    assert dto_page.items[0].items[0].quantity == 2


def test_order_normalization_reads_real_top_level_postings() -> None:
    """真实路径：HTTP 200 顶层 postings/cursor/has_next，无 result 信封与 total。"""
    snapshot = json.dumps(ORDER_REAL_SAMPLE, sort_keys=True)
    page = normalize_order_page(ORDER_REAL_SAMPLE)

    assert len(page["items"]) == 2
    assert page["cursor"] == page["last_id"] == "next-cursor-real"
    assert page["has_more"] is True  # 顶层 has_next 直接映射
    assert page["total"] is None  # 顶层无 total，不臆造

    first = page["items"][0]
    assert first["order_id"] == "40101610843"
    assert first["posting_number"] == "0102196043-0169-5"
    assert first["status"] == "delivering"  # 真实状态保留
    assert first["buyer"] == "***"  # 不暴露 PII
    assert first["created_at"] == "2026-11-20T08:30:00Z"  # in_process_at 兜底生效
    assert first["amount"]["amount"] == 599.0
    assert page["items"][1]["items"][0]["sku"] == "SKU-R-1002"  # items 列表兼容

    dto_page = Page[OrderDTO].model_validate(page)
    assert isinstance(dto_page.items[0], OrderDTO)
    assert dto_page.items[0].status == "delivering"
    assert dto_page.items[0].fulfillment == "fbs"
    assert dto_page.has_more is True and dto_page.total is None
    # 纯函数：输入未被修改。
    assert json.dumps(ORDER_REAL_SAMPLE, sort_keys=True) == snapshot


def test_order_page_has_next_false_stops_pagination() -> None:
    """顶层 has_next=false 时 has_more 为 False，即使仍带 cursor。"""
    payload = deepcopy(ORDER_REAL_SAMPLE)
    payload["has_next"] = False
    page = normalize_order_page(payload)
    assert page["has_more"] is False


class SampleHttpAdapter(ApiBase):
    """用内联样本替代 HTTP 响应，验证真实适配器调用链上的归一化。"""

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json"}

    def _execute_http(
        self,
        *,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: Mapping[str, Any],
        timeout: float,
        request_id: Optional[str],
    ) -> Tuple[int, bytes, Mapping[str, str]]:
        sample = {
            "/v1/seller/info": SELLER_SAMPLE,
            "/v3/product/list": PRODUCT_SAMPLE,
            "/v2/warehouse/list": WAREHOUSE_SAMPLE,
            "/v4/posting/fbs/list": ORDER_REAL_SAMPLE,
        }[path]
        return 200, json.dumps(sample).encode("utf-8"), {"Content-Type": "application/json"}


def test_real_adapter_chain_normalizes_all_three_read_responses(test_settings: Settings) -> None:
    adapter = SampleHttpAdapter(test_settings)
    products = adapter.list_products(limit=2)
    warehouses = adapter.list_warehouses()
    orders = adapter.list_orders(limit=2)

    assert products["cursor"] == PRODUCT_SAMPLE["result"]["last_id"]
    assert products["items"][0]["offer_id"] == "F-108"
    assert warehouses["items"][0]["name"] == "OGL物流"
    assert orders["items"][0]["posting_number"] == "0102196043-0169-5"
    assert orders["cursor"] == "next-cursor-real" and orders["has_more"] is True


def test_catalog_service_accepts_real_seller_structure(test_settings: Settings) -> None:
    """ApiBase 归一化 + CatalogService 校验：真实顶层结构不再触发 ValidationError。"""
    adapter = SampleHttpAdapter(test_settings)

    seller = CatalogService(adapter).get_seller_info()

    assert isinstance(seller, SellerDTO)
    assert seller.seller_id == SELLER_SAMPLE["company"]["inn"]
    assert seller.name == "Wild path"
    assert seller.currency == "CNY"
    assert seller.status == "active"
    assert seller.created_at == ""


def test_order_service_accepts_real_top_level_postings(test_settings: Settings) -> None:
    """ApiBase 归一化 + OrderService 校验：真实顶层 postings -> 合法 Page[OrderDTO]。"""
    adapter = SampleHttpAdapter(test_settings)

    page = OrderService(adapter).list_orders(limit=2)

    assert isinstance(page, Page)
    assert len(page.items) == 2
    assert page.items[0].status == "delivering"
    assert page.items[0].order_id == "40101610843"
    assert page.items[0].buyer == "***"
    assert page.cursor == "next-cursor-real"
    assert page.has_more is True and page.total is None


def test_real_provider_factory_is_readonly_and_writes_stay_dry_run() -> None:
    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.OZON_COMPAT,
        # 以下均为单测占位值，与真实凭证无关，也不打印。
        client_id=SecretStr("123456"),
        api_key=SecretStr("unit-test-api-key-placeholder-0001"),
        confirm_signing_key=SecretStr("unit-test-confirm-signing-0001"),
        request_qps=50.0,
    )
    adapter = build_client(settings)
    try:
        assert isinstance(adapter, OzonCompatAdapter)
        assert data_mode(settings) == "live"
        assert settings.base_url == "https://api-seller.lotmi.cn"
        assert adapter.limiter.rate == 50.0
        assert set(adapter._headers()) == {"Client-Id", "Api-Key", "Content-Type"}

        with pytest.raises(AppError) as exc:
            adapter.create_product(items=[])
        assert exc.value.code == ErrorCode.E_DRY_RUN
        with pytest.raises(AppError) as exc:
            adapter.ship_order(payload={})
        assert exc.value.code == ErrorCode.E_DRY_RUN
    finally:
        adapter.close()


def test_startup_log_states_mode_and_provider_without_secret_values(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import app.main as main_module

    settings = Settings(
        _env_file=None,
        api_provider=ApiProvider.OZON_COMPAT,
        client_id=SecretStr("123456"),
        api_key=SecretStr("unit-test-api-key-placeholder-0001"),
        confirm_signing_key=SecretStr("unit-test-confirm-signing-0001"),
    )
    monkeypatch.setattr(main_module, "load_settings", lambda: settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda level: None)

    with caplog.at_level(logging.INFO, logger="lotmi.main"):
        main_module.create_app()

    assert "data_mode=live" in caplog.text
    assert "provider=ozon_compat" in caplog.text
    assert "unit-test-api-key-placeholder-0001" not in caplog.text
