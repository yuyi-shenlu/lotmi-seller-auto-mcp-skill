"""③ AI 草稿层测试：结构校验、title_source、review_status/needs_review 拦截。"""

from __future__ import annotations

import json

import pytest

from app.api.errors import AppError
from app.listing.drafting.draft_schema import (
    DraftImage,
    DraftItem,
    ListingValidationError,
    parse_draft_json,
    validate_draft_item,
)
from app.listing.drafting.review import (
    assert_all_confirmed,
    confirm_item,
    resolve_needs_review,
)


def make_item(**overrides) -> DraftItem:
    kwargs = dict(
        offer_id="SKU-001",
        name_ru="Кружка керамическая 350 мл, синяя",
        title_source="history_reuse",
        description_attribute={"id": 4191, "complex_id": 0,
                               "values": [{"dictionary_value_id": 0, "value": "Описание"}]},
        attributes=[],
        images=[DraftImage(local_path="img.jpg", public_url=None, upload_status="failed")],
        review_status="DRAFT",
        needs_review=[],
        issues=[],
        source_ref="batch.csv:1",
    )
    kwargs.update(overrides)
    item = DraftItem(**kwargs)
    validate_draft_item(item)
    return item


def test_valid_item_passes():
    item = make_item()
    validate_draft_item(item)  # 不抛


def test_title_over_255_rejected():
    with pytest.raises(ListingValidationError) as exc:
        make_item(name_ru="Ж" * 256)
    assert any("255" in i for i in exc.value.issues)


def test_title_source_enum():
    with pytest.raises(ListingValidationError):
        make_item(title_source="ai_invented")
    for source in ("history_reuse", "image_new", "manual"):
        validate_draft_item(make_item(title_source=source))


def test_review_status_enum():
    with pytest.raises(ListingValidationError):
        make_item(review_status="MAYBE")


def test_needs_review_tags_validated():
    with pytest.raises(ListingValidationError):
        make_item(needs_review=["unknown_tag"])


def test_not_confirmed_items_blocked_from_batch():
    """review_status != CONFIRMED 的 item 不得进入批次（硬拦截）。"""
    items = [make_item(offer_id="A", review_status="CONFIRMED"),
             make_item(offer_id="B", review_status="PENDING_CONFIRM")]
    with pytest.raises(AppError) as exc:
        assert_all_confirmed(items)
    assert "B" in exc.value.details["blocked_offer_ids"]
    # 全部确认后放行
    assert_all_confirmed([make_item(offer_id="A", review_status="CONFIRMED")])


def test_needs_review_blocks_confirmation():
    """needs_review 未处理完不得 CONFIRMED。"""
    item = make_item(needs_review=["title_compliance"])
    with pytest.raises(AppError):
        confirm_item(item)
    assert item.review_status == "DRAFT"
    resolve_needs_review(item, "title_compliance")
    confirm_item(item)
    assert item.review_status == "CONFIRMED"


def test_rejected_item_cannot_be_confirmed():
    with pytest.raises(AppError):
        confirm_item(make_item(review_status="REJECTED"))


def test_parse_draft_json_roundtrip():
    payload = {
        "batch_id": "B-001",
        "source_template": "batch.csv",
        "items": [{
            "offer_id": "SKU-001",
            "name_ru": "Кружка",
            "title_source": "manual",
            "description_attribute": {"id": 4191, "complex_id": 0, "values": []},
            "images": [{"local_path": "a.jpg", "public_url": None, "upload_status": "ok"}],
            "review_status": "DRAFT",
            "needs_review": ["category_commission"],
            "issues": [],
        }],
    }
    batch = parse_draft_json(json.dumps(payload, ensure_ascii=False))
    assert batch.batch_id == "B-001"
    assert batch.items[0].needs_review == ["category_commission"]
    assert batch.items[0].images[0].upload_status == "ok"
    assert batch.items[0].title_source == "manual"


def test_parse_draft_json_invalid_structure():
    with pytest.raises(ListingValidationError):
        parse_draft_json("not-json")
    with pytest.raises(ListingValidationError):
        parse_draft_json(json.dumps({"items": []}))  # 缺 batch_id 且 items 空
