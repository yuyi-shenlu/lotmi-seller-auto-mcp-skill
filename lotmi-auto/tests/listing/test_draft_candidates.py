"""③ 草稿层增补测试：title_candidates 可选字段（v1.2 增补）。

覆盖：≤255 校验（直接构造与 JSON 解析双路径）、旧草稿 JSON 无此字段兼容、
序列化回传。
"""

from __future__ import annotations

import json

import pytest

from app.listing.drafting.draft_schema import (
    DraftImage,
    DraftItem,
    ListingValidationError,
    item_to_dict,
    parse_draft_json,
    validate_draft_item,
)


def make_item(**overrides) -> DraftItem:
    kwargs = dict(
        offer_id="SKU-001",
        name_ru="Кружка керамическая 350 мл, синяя",
        title_source="history_reuse",
        description_attribute={"id": 4191, "complex_id": 0, "values": []},
        title_candidates=["Кружка керамическая 350 мл", "Кружка 350 мл синяя"],
    )
    kwargs.update(overrides)
    item = DraftItem(**kwargs)
    validate_draft_item(item)
    return item


def test_title_candidates_accepted():
    item = make_item()
    validate_draft_item(item)  # 不抛
    assert item.title_candidates == ["Кружка керамическая 350 мл", "Кружка 350 мл синяя"]


def test_title_candidates_optional_default_empty():
    item = DraftItem(
        offer_id="SKU-001",
        name_ru="Кружка",
        title_source="manual",
        description_attribute={"id": 4191, "complex_id": 0, "values": []},
    )
    validate_draft_item(item)
    assert item.title_candidates == []


def test_title_candidate_over_255_rejected():
    with pytest.raises(ListingValidationError) as exc:
        make_item(title_candidates=["ok", "Ж" * 256])
    assert any("255" in i for i in exc.value.issues)


def test_parse_draft_json_with_candidates():
    payload = {
        "batch_id": "B-001",
        "source_template": "batch.csv",
        "items": [{
            "offer_id": "SKU-001",
            "name_ru": "Кружка",
            "title_source": "history_reuse",
            "title_candidates": ["Кружка керамическая 350 мл"],
            "description_attribute": {"id": 4191, "complex_id": 0, "values": []},
            "images": [{"local_path": "a.jpg", "public_url": None, "upload_status": "ok"}],
        }],
    }
    batch = parse_draft_json(json.dumps(payload, ensure_ascii=False))
    assert batch.items[0].title_candidates == ["Кружка керамическая 350 мл"]


def test_parse_draft_json_over_long_candidate_rejected():
    payload = {
        "batch_id": "B-001",
        "source_template": "batch.csv",
        "items": [{
            "offer_id": "SKU-001",
            "name_ru": "Кружка",
            "title_source": "manual",
            "title_candidates": ["Ж" * 256],
            "description_attribute": {"id": 4191, "complex_id": 0, "values": []},
        }],
    }
    with pytest.raises(ListingValidationError) as exc:
        parse_draft_json(json.dumps(payload, ensure_ascii=False))
    assert any("255" in i for i in exc.value.issues)


def test_old_draft_json_without_field_compatible():
    """旧草稿 JSON 无 title_candidates 字段必须兼容（缺省空表，不报错）。"""
    payload = {
        "batch_id": "B-001",
        "source_template": "batch.csv",
        "items": [{
            "offer_id": "SKU-001",
            "name_ru": "Кружка",
            "title_source": "manual",
            "description_attribute": {"id": 4191, "complex_id": 0, "values": []},
            "images": [{"local_path": "a.jpg", "public_url": None, "upload_status": "ok"}],
            "review_status": "CONFIRMED",
            "needs_review": [],
            "issues": [],
        }],
    }
    batch = parse_draft_json(json.dumps(payload, ensure_ascii=False))
    assert batch.items[0].title_candidates == []


def test_item_to_dict_round_trips_candidates():
    item = make_item(images=[DraftImage(local_path="a.jpg", upload_status="ok")])
    data = item_to_dict(item)
    assert data["title_candidates"] == item.title_candidates
