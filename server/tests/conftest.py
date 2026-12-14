"""测试公共夹具：零真实 HTTP，全部走 httpx.MockTransport。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from server.app.config import DRY_RUN, Settings  # noqa: E402
from server.app.lotmi_client import LotmiClient  # noqa: E402
from server.app.store import Store  # noqa: E402

SELLER_INFO = {"company": {"currency": "CNY", "country": "CHN"}}
ROLES = {"expires_at": "2099-01-01T00:00:00.000Z", "roles": []}
QUOTA = {
    "daily_create": {"limit": 100, "usage": 0},
    "daily_update": {"limit": 2000, "usage": 0},
    "total": {"limit": 1000, "usage": 42, "quota_by_category": []},
}
CATEGORY_TREE = {
    "result": [
        {
            "description_category_id": 200000933,
            "category_name": "夹克",
            "disabled": False,
            "type_id": 93137,
            "type_name": "夹克",
        },
        {
            "description_category_id": 200001520,
            "category_name": "运动服",
            "disabled": False,
            "children": [
                {"type_id": 971101865, "type_name": "骑行服装", "disabled": True}
            ],
        },
    ]
}
CATEGORY_ATTRIBUTES = {
    "result": [
        {"id": 9163, "name": "性别", "is_required": True, "dictionary_id": 1, "type": "String"},
        {"id": 31, "name": "服装和鞋类品牌", "is_required": True, "dictionary_id": 2, "type": "String"},
        {"id": 10096, "name": "商品颜色", "is_required": True, "dictionary_id": 3, "type": "String"},
        {"id": 8229, "name": "类型", "is_required": True, "dictionary_id": 4, "type": "String"},
        {"id": 4295, "name": "俄罗斯尺码", "is_required": True, "dictionary_id": 5, "type": "String"},
        {"id": 4191, "name": "商品描述", "is_required": False, "dictionary_id": 0, "type": "String"},
    ]
}
ATTRIBUTE_VALUES = {
    "result": [
        {"id": 5055881, "value": "男", "info": "", "picture": ""},
        {"id": 5055882, "value": "女", "info": "", "picture": ""},
    ],
    "has_next": False,
}


def make_settings(tmp_path: Path, *, publish_mode: str = DRY_RUN) -> Settings:
    return Settings(
        base_url="https://api-seller.lotmi.cn",
        client_id="123456",
        api_key="x" * 32,
        db_path=tmp_path / "data" / "lotmi.db",
        inbox_dir=tmp_path / "inbox",
        uploads_dir=tmp_path / "uploads",
        public_base_url="http://127.0.0.1:8090",
        publish_mode=publish_mode,
        request_qps=1000.0,
        bucket_capacity=100,
        timeout_seconds=5.0,
        max_retries=2,
        poll_interval_seconds=0.0,
        poll_max_attempts=5,
        worker_interval_seconds=0.0,
        static_dir=REPO_ROOT / "server" / "app" / "static",
    )


class Recorder:
    """记录上游调用，用于断言「零真实写」与请求体。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def paths(self) -> list[str]:
        return [path for path, _ in self.calls]

    def body_for(self, path: str) -> Any:
        for called_path, body in self.calls:
            if called_path == path:
                return body
        raise AssertionError(f"未调用 {path}")


def build_client(
    settings: Settings,
    handler: Callable[[httpx.Request], httpx.Response],
    recorder: Recorder | None = None,
) -> LotmiClient:
    def wrapped(request: httpx.Request) -> httpx.Response:
        body = None
        if request.content:
            try:
                body = json.loads(request.content.decode("utf-8"))
            except ValueError:
                body = request.content.decode("utf-8", errors="replace")
        if recorder is not None:
            recorder.calls.append((request.url.path, body))
        return handler(request)

    transport = httpx.MockTransport(wrapped)
    return LotmiClient(settings, transport=transport, sleep_fn=lambda _seconds: None)


def default_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/v1/seller/info":
        return httpx.Response(200, json=SELLER_INFO)
    if path == "/v1/roles":
        return httpx.Response(200, json=ROLES)
    if path == "/v4/product/info/limit":
        return httpx.Response(200, json=QUOTA)
    if path == "/v1/description-category/tree":
        return httpx.Response(200, json=CATEGORY_TREE)
    if path == "/v1/description-category/attribute":
        return httpx.Response(200, json=CATEGORY_ATTRIBUTES)
    if path == "/v1/description-category/attribute/values":
        return httpx.Response(200, json=ATTRIBUTE_VALUES)
    if path == "/v3/product/list":
        return httpx.Response(200, json={"result": {"items": [], "last_id": ""}})
    if path == "/v3/product/info/list":
        return httpx.Response(200, json={"items": []})
    if path == "/v1/product/import/info":
        return httpx.Response(
            200,
            json={
                "result": {
                    "items": [
                        {"offer_id": "OFFER-1", "product_id": 1, "status": "imported", "errors": []}
                    ],
                    "total": 1,
                }
            },
        )
    if path == "/v3/product/import":
        return httpx.Response(200, json={"result": {"task_id": 172549793}})
    return httpx.Response(404, json={"code": 5, "message": "not found", "details": []})


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture()
def store(settings: Settings) -> Store:
    store = Store(settings.db_path)
    store.init_schema()
    return store


@pytest.fixture()
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture()
def client(settings: Settings, recorder: Recorder) -> LotmiClient:
    return build_client(settings, default_handler, recorder)


@pytest.fixture()
def draft_payload() -> dict[str, Any]:
    return {
        "offer_id": "OFFER-1",
        "name_ru": "Куртка мужская зимняя",
        "name_zh": "男士冬季夹克",
        "title_source": "image_new",
        "title_candidates": [{"ru": "Куртка зимняя", "zh": "冬季夹克"}],
        "desc_ru": "Тёплая куртка",
        "desc_zh": "保暖夹克",
        "category_id": 200000933,
        "type_id": 93137,
        "attrs": {
            "9163": {"value": "男", "dictionary_value_id": 5055881},
            "31": {"value": "Nike", "dictionary_value_id": 5055883},
            "10096": {"value": "чёрный", "dictionary_value_id": 5055884},
            "4295": {"value": "L", "dictionary_value_id": 5055885},
        },
        "depth_mm": 100,
        "width_mm": 300,
        "height_mm": 400,
        "weight_g": 800,
        "price": "3490",
        "vat": "0.2",
        "currency": "CNY",
        "needs_review": [],
        "source": "unit-test",
        "batch_id": "B1",
    }
