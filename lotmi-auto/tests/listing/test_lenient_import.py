"""① 表格导入层增补测试：宽松模式（一图流）与提交前硬拦截（v1.2 增补）。

覆盖：缺省行 pending_selection；实物列缺省仍报错；strict 默认行为不变；
auto_offer_id 稳定性/唯一性；提交前未补齐硬拦截（assert_rows_complete 与
build_batch 双闸门）。
"""

from __future__ import annotations

import pytest

from app.listing.drafting.draft_schema import DraftItem
from app.listing.orchestration.batch_builder import build_batch
from app.listing.table_import.schema import (
    OFFER_ID_MAX_LEN,
    ListingValidationError,
    auto_offer_id,
    fill_auto_offer_ids,
    parse_row,
)
from app.listing.table_import.validator import (
    assert_rows_complete,
    validate_batch,
)


def make_row(**overrides):
    row = {
        "offer_id": "SKU-001",
        "description_category_id": "123",
        "type_id": "456",
        "depth": "100",
        "width": "100",
        "height": "100",
        "dimension_unit": "mm",
        "weight": "500",
        "weight_unit": "g",
        "price": "1000",
        "vat": "0.1",
        "image_paths": "a.jpg;b.png",
    }
    row.update(overrides)
    return row


def make_draft(offer_id: str = "SKU-001") -> DraftItem:
    return DraftItem(
        offer_id=offer_id,
        name_ru="Кружка керамическая 350 мл, синяя",
        title_source="history_reuse",
        description_attribute={"id": 4191, "complex_id": 0,
                               "values": [{"dictionary_value_id": 0, "value": "Описание"}]},
        review_status="CONFIRMED",
    )


# ---- 宽松模式：AI 不可推导列缺省 → pending_selection ----

def test_lenient_missing_ids_marked_pending_selection():
    raw = make_row(offer_id="", description_category_id="", type_id="")
    rows = validate_batch([raw], strict=False)
    row = rows[0]
    assert row.pending_selection == ["offer_id", "description_category_id", "type_id"]
    assert row.offer_id == ""
    assert row.description_category_id is None
    assert row.type_id is None
    # 实物列不受影响
    assert row.weight == 500 and row.price == "1000"


def test_lenient_partial_missing_only_type_id():
    raw = make_row(type_id="")
    rows = validate_batch([raw], strict=False)
    assert rows[0].pending_selection == ["type_id"]
    assert rows[0].description_category_id == 123


def test_lenient_physical_column_missing_still_rejected():
    for missing in ("weight", "price", "vat", "image_paths", "depth"):
        raw = make_row()
        raw[missing] = ""
        with pytest.raises(ListingValidationError) as exc:
            validate_batch([raw], strict=False)
        assert any(missing in i for i in exc.value.issues)


def test_lenient_physical_column_zero_still_rejected():
    raw = make_row(weight="0")
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([raw], strict=False)
    assert any("weight" in i for i in exc.value.issues)


def test_lenient_density_check_not_relaxed():
    raw = make_row(offer_id="", description_category_id="", type_id="",
                   weight="20", weight_unit="kg")
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([raw], strict=False)
    assert any("密度" in i for i in exc.value.issues)


def test_lenient_invalid_nonempty_id_still_rejected():
    raw = make_row(description_category_id="not-int")
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([raw], strict=False)
    assert any("description_category_id" in i for i in exc.value.issues)


def test_strict_mode_default_unchanged():
    """strict 缺省=True：缺省 offer_id/类目/type_id 仍按既有行为报错。"""
    raw = make_row()
    del raw["offer_id"]
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([raw])
    assert any("offer_id" in i for i in exc.value.issues)
    with pytest.raises(ListingValidationError):
        parse_row(make_row(description_category_id=""), 1)


def test_lenient_empty_offer_ids_not_flagged_duplicate():
    rows = validate_batch(
        [make_row(offer_id="", type_id="456"), make_row(offer_id="", type_id="789")],
        strict=False,
    )
    assert len(rows) == 2  # 空 offer_id 由 auto 补齐，不做重复拦截


# ---- auto_offer_id：稳定可复现、批内唯一、长度合法 ----

def test_auto_offer_id_stable_and_formatted():
    assert auto_offer_id("B-001", 1) == "AI-B-001-001"
    assert auto_offer_id("B-001", 1) == auto_offer_id("B-001", 1)  # 稳定
    assert auto_offer_id("B-001", 12) == "AI-B-001-012"


def test_auto_offer_id_prefix_sanitized_and_length_capped():
    assert auto_offer_id("  ", 1) == "AI-B-001"
    # 非字母/数字/-/_ 字符归一为 "-"，首尾 "-" 去除
    assert auto_offer_id("批次/01", 2) == "AI-01-002"
    long_prefix = "P" * 100
    assert len(auto_offer_id(long_prefix, 1)) <= OFFER_ID_MAX_LEN


def test_fill_auto_offer_ids_sequential_and_unique():
    rows = validate_batch(
        [make_row(offer_id="", type_id="1"), make_row(offer_id="", type_id="2")],
        strict=False,
    )
    assigned = fill_auto_offer_ids(rows, "BATCH-A")
    assert assigned == ["AI-BATCH-A-001", "AI-BATCH-A-002"]
    assert all("offer_id" not in r.pending_selection for r in rows)


def test_fill_auto_offer_ids_skips_user_collision():
    rows = validate_batch(
        [make_row(offer_id="AI-B-001", type_id="1"), make_row(offer_id="", type_id="2")],
        strict=False,
    )
    assigned = fill_auto_offer_ids(rows, "B")
    assert assigned == ["AI-B-002"]  # 跳过与用户填写冲突的 001
    assert rows[1].offer_id == "AI-B-002"


# ---- 提交前硬拦截：宽松只在导入阶段，闸门前零放松 ----

def test_assert_rows_complete_blocks_pending():
    rows = validate_batch([make_row(offer_id="", description_category_id="", type_id="")],
                          strict=False)
    with pytest.raises(ListingValidationError) as exc:
        assert_rows_complete(rows)
    assert any("offer_id" in i for i in exc.value.issues)
    assert any("description_category_id" in i for i in exc.value.issues)


def test_assert_rows_complete_rechecks_even_if_flag_cleared():
    """外部清空 pending_selection 也拦得住：按字段实际值复核。"""
    raw = make_row(offer_id="", type_id="")
    row = parse_row(raw, 1, strict=False)
    row.pending_selection = []
    with pytest.raises(ListingValidationError):
        assert_rows_complete([row])


def test_fill_then_complete_passes():
    rows = validate_batch([make_row(offer_id="", description_category_id="", type_id="")],
                          strict=False)
    row = rows[0]
    row.description_category_id = 123
    row.type_id = 456
    fill_auto_offer_ids(rows, "B-001")
    assert assert_rows_complete(rows) == rows  # 不抛


def test_build_batch_hard_blocks_pending_row():
    rows = validate_batch([make_row(offer_id="", description_category_id="", type_id="")],
                          strict=False)
    with pytest.raises(ListingValidationError) as exc:
        build_batch([(make_draft(), rows[0])])
    assert any("提交前未补齐" in i for i in exc.value.issues)


def test_build_batch_accepts_after_completion():
    rows = validate_batch([make_row(offer_id="", description_category_id="", type_id="")],
                          strict=False)
    row = rows[0]
    row.description_category_id = 17036735
    row.type_id = 97672
    fill_auto_offer_ids(rows, "B-E2E")
    payload = build_batch([(make_draft(), row)])
    assert payload[0]["offer_id"] == "AI-B-E2E-001"
    assert payload[0]["description_category_id"] == 17036735
