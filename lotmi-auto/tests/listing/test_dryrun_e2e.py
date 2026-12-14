"""dry-run 端到端：表格 → 草稿 → prepare → commit（未解锁）→ 状态查询（mock）。

断言：全链路 dry_run=true；真实 HTTP 写调用次数 = 0；既有复用层不被绕过。
"""

from __future__ import annotations

import csv
from typing import Any, Mapping

import pytest

from app.api.client import SellerApiClient
from app.api.errors import AppError, ErrorCode
from app.config import Settings
from app.governance.confirmation import StaticCredentialVerifier
from app.listing.drafting.draft_schema import DraftImage, DraftItem, parse_draft_json
from app.listing.drafting.review import assert_all_confirmed, confirm_item
from app.listing.drafting.workbuddy_bridge import export_title_corpus
from app.listing.orchestration.batch_builder import build_batch, slice_batches
from app.listing.drafting.draft_schema import validate_draft_item
from app.listing.orchestration.batch_gate import BatchGate
from app.listing.orchestration.status_tracker import StatusTracker
from app.listing.orchestration.submitter import BatchSubmitter, map_quota_error
from app.listing.table_import.validator import load_and_validate

TEST_SIGNING_KEY = "unit-test-signing-key-only-0123456789"


class RecordingClient(SellerApiClient):
    """Mock 客户端：记录全部调用，写方法恒禁。"""

    def __init__(self) -> None:
        self.read_calls: list[str] = []
        self.write_calls: list[str] = []
        self.products: list[dict[str, Any]] = [
            {"name": "Чехол для iPhone 15, чёрный"},
            {"name": "Чехол для iPhone 15, чёрный"},  # 重复，语料去重
            {"name": "Кружка керамическая 350 мл"},
        ]

    def get_seller_info(self, *, request_id=None):
        self.read_calls.append("get_seller_info")
        return {}

    def list_warehouses(self, *, request_id=None):
        self.read_calls.append("list_warehouses")
        return {}

    def list_products(self, *, cursor=None, limit=50, status=None, request_id=None):
        self.read_calls.append("list_products")
        return {"result": {"items": self.products}}

    def list_orders(self, *, cursor=None, limit=50, status_from=None, status_to=None, request_id=None):
        self.read_calls.append("list_orders")
        return {}

    def create_product(self, *, items, request_id=None):
        self.write_calls.append("create_product")
        raise AppError(ErrorCode.E_DRY_RUN, "真实写未解锁")


def write_table(tmp_path) -> str:
    path = tmp_path / "batch.csv"
    row = {
        "offer_id": "SKU-001",
        "description_category_id": "17036735",
        "type_id": "97672",
        "depth": "90",
        "width": "90",
        "height": "100",
        "dimension_unit": "mm",
        "weight": "350",
        "weight_unit": "g",
        "price": "890",
        "vat": "0.1",
        "image_paths": "mug-1.jpg;mug-2.png",
    }
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)
    return str(path)


def make_settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        db_path=str(tmp_path / "e2e.db"),
        confirm_signing_key=TEST_SIGNING_KEY,
        allow_real_write=False,
    )


class StubApprovalVerifier:
    def verify(self, approval_ref: str) -> bool:
        return False  # 阶段 1-4：fail-closed


def test_full_dryrun_pipeline_zero_real_writes(tmp_path):
    client = RecordingClient()
    settings = make_settings(tmp_path)

    # ① 表格导入
    rows = load_and_validate(write_table(tmp_path))
    assert len(rows) == 1

    # ② 图床（Mock）：本地图片 → 公网 URL
    from app.listing.image_host.factory import create_image_host

    host = create_image_host(settings)
    img1 = tmp_path / "mug-1.jpg"; img1.write_bytes(b"mug-front")
    img2 = tmp_path / "mug-2.png"; img2.write_bytes(b"mug-back")
    urls = [host.upload(str(img1)), host.upload(str(img2))]
    assert all(u.startswith("https://mock.invalid/") for u in urls)
    assert host.validate_url(urls[0])

    # ③ 草稿（WorkBuddy 外部 JSON 载入）+ 历史标题语料导出（只读）
    corpus = export_title_corpus(client)
    assert corpus == ["Чехол для iPhone 15, чёрный", "Кружка керамическая 350 мл"]  # 去重
    draft_payload = {
        "batch_id": "B-E2E-001",
        "source_template": "batch.csv",
        "items": [{
            "offer_id": "SKU-001",
            "name_ru": "Кружка керамическая 350 мл, синяя",
            "title_source": "history_reuse",
            "description_attribute": {"id": 4191, "complex_id": 0,
                                      "values": [{"dictionary_value_id": 0,
                                                  "value": "Керамическая кружка"}]},
            "images": [{"local_path": "mug-1.jpg", "public_url": urls[0], "upload_status": "ok"},
                       {"local_path": "mug-2.png", "public_url": urls[1], "upload_status": "ok"}],
            "review_status": "DRAFT",
            "needs_review": ["title_compliance"],
            "issues": [],
        }],
    }
    batch = parse_draft_json(__import__("json").dumps(draft_payload, ensure_ascii=False))
    item = batch.items[0]
    # 未处理 needs_review 前不可确认 → 处理后确认
    from app.listing.drafting.review import resolve_needs_review

    with pytest.raises(AppError):
        confirm_item(item)
    resolve_needs_review(item, "title_compliance")
    confirm_item(item)
    assert_all_confirmed(batch.items)

    # ④ 拼装 14 字段 + ≤100 切片
    payload_items = build_batch([(item, rows[0])])
    assert payload_items[0]["offer_id"] == "SKU-001"
    assert payload_items[0]["images"] == urls
    assert payload_items[0]["price"] == "890"
    assert payload_items[0]["vat"] == "0.1"
    assert len(payload_items[0]) >= 14
    assert slice_batches(payload_items) == [payload_items]

    # prepare（复用 ConfirmationGate）
    gate = BatchGate(settings, approval_verifier=StubApprovalVerifier())
    prepared = gate.prepare_batch(batch.batch_id, payload_items, actor="proposer-1")
    assert prepared["dry_run"] is True

    # commit（未解锁：approval fail-closed + ALLOW_REAL_WRITE=false）→ 拒绝
    with pytest.raises(AppError):
        gate.commit_batch(batch.batch_id, payload_items, prepared["confirm_token"],
                          "confirmer-1", "second-credential-8chars",
                          approval_ref="APPROVAL-XXX")

    # 提交器未解锁 → dry-run 标记
    submitter = BatchSubmitter(client)
    result = submitter.submit(payload_items, unlocked=False)
    assert result["dry_run"] is True
    assert result["submitted"] == 0

    # ⑤ 状态查询（mock fetch_fn）+ 汇总持久化
    def fake_fetch(task_id: str) -> Mapping[str, Any]:
        return {"result": {"items": [
            {"offer_id": "SKU-001", "status": "imported", "errors": []},
            {"offer_id": "SKU-002", "status": "failed", "errors": [
                {"field": "images", "message": "all_image_failed"}]},
        ]}}

    tracker = StatusTracker(fake_fetch)
    tracked = tracker.fetch_task("task-123")
    assert tracked["dry_run"] is True
    summary = tracker.summarize([tracked])
    assert summary["totals"] == {"pending": 0, "imported": 1, "failed": 1, "skipped": 0}
    assert summary["failures"][0]["errors"][0]["mapped_code"] == ErrorCode.E_IMAGE_UNREACHABLE.value
    out = tmp_path / "summary.json"
    tracker.save_summary(summary, out)
    assert "imported" in out.read_text(encoding="utf-8")

    # ★ 关键断言：真实 HTTP 写调用次数 = 0
    assert client.write_calls == []
    assert submitter.write_calls == 0
    # 只读调用发生了（语料导出）
    assert "list_products" in client.read_calls


def test_quota_error_mapping_carries_item_retry_after():
    err = AppError(ErrorCode.E_RATE_LIMIT, "上游限流", retryable=True, upstream_status=429,
                   details={"item_retry_after": "30"})
    mapped = map_quota_error(err)
    assert mapped.code == ErrorCode.E_QUOTA_EXCEEDED
    assert mapped.details["item_retry_after"] == "30"
    other = AppError(ErrorCode.E_NETWORK, "网络")
    assert map_quota_error(other) is other


def test_locked_submitter_never_touches_client(tmp_path):
    client = RecordingClient()
    submitter = BatchSubmitter(client)
    result = submitter.submit([{"offer_id": "X"}], unlocked=False)
    assert result["dry_run"] is True
    assert client.write_calls == []
    with pytest.raises(AppError) as exc:
        submitter.submit([{"offer_id": "X"}], unlocked=True)  # 解锁但客户端仍禁写占位
    assert exc.value.code == ErrorCode.E_DRY_RUN
