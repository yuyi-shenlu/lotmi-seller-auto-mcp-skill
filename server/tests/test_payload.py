"""payload 构建：官方 14 必填项、类型、无顶层 brand、币种跟随账户。"""

from __future__ import annotations

import pytest

from server.app.payload import (
    REQUIRED_ITEM_FIELDS,
    PayloadError,
    build_import_item,
    build_request_body,
    normalize_attrs,
)

IMAGE = {"name": "a.jpg", "public_url": "http://93.184.216.34:8090/uploads/a.jpg"}


def _draft(**overrides):
    draft = {
        "offer_id": "OFFER-1",
        "name_ru": "Куртка",
        "category_id": 200000933,
        "type_id": 93137,
        "depth_mm": 100,
        "width_mm": 300,
        "height_mm": 400,
        "weight_g": 800,
        "price": "3490",
        "vat": "0.2",
        "attrs": {"9163": {"value": "男", "dictionary_value_id": 5055881}},
        "images": [IMAGE],
    }
    draft.update(overrides)
    return draft


def test_required_14_fields_all_present():
    item = build_import_item(_draft(), currency_code="CNY")
    missing = [field for field in REQUIRED_ITEM_FIELDS if field not in item]
    assert missing == []
    assert len(REQUIRED_ITEM_FIELDS) == 14


def test_no_top_level_brand_and_no_barcode():
    item = build_import_item(_draft(), currency_code="CNY")
    assert "brand" not in item
    assert "barcode" not in item


def test_currency_code_follows_account():
    item = build_import_item(_draft(), currency_code="CNY")
    assert item["currency_code"] == "CNY"
    with pytest.raises(PayloadError):
        build_import_item(_draft(), currency_code="")


def test_price_and_vat_are_strings():
    item = build_import_item(_draft(price=3490, vat=0.2), currency_code="CNY")
    assert isinstance(item["price"], str)
    assert isinstance(item["vat"], str)
    assert item["price"] == "3490"
    assert item["vat"] == "0.2"


def test_dimensions_and_weight_are_positive_ints():
    item = build_import_item(_draft(), currency_code="CNY")
    for field in ("depth", "width", "height", "weight"):
        assert isinstance(item[field], int)
        assert item[field] > 0
    for bad in ("depth_mm", "width_mm", "height_mm", "weight_g"):
        with pytest.raises(PayloadError):
            build_import_item(_draft(**{bad: 0}), currency_code="CNY")


def test_name_too_long_rejected():
    with pytest.raises(PayloadError) as exc:
        build_import_item(_draft(name_ru="Я" * 256), currency_code="CNY")
    assert any("name 超长" in problem for problem in exc.value.problems)


def test_name_exactly_255_accepted():
    item = build_import_item(_draft(name_ru="Я" * 255), currency_code="CNY")
    assert len(item["name"]) == 255


def test_images_bounds_and_scheme():
    with pytest.raises(PayloadError):
        build_import_item(_draft(images=[]), currency_code="CNY")
    too_many = [{"public_url": f"http://h/{i}.jpg"} for i in range(31)]
    with pytest.raises(PayloadError):
        build_import_item(_draft(images=too_many), currency_code="CNY")
    with pytest.raises(PayloadError):
        build_import_item(
            _draft(images=[{"public_url": "file:///tmp/a.jpg"}]), currency_code="CNY"
        )


def test_attributes_always_output_even_when_empty():
    item = build_import_item(_draft(attrs={}), currency_code="CNY")
    assert item["attributes"] == []


def test_attributes_carry_dictionary_value_id():
    item = build_import_item(_draft(), currency_code="CNY")
    assert item["attributes"] == [
        {"id": 9163, "complex_id": 0, "values": [{"value": "男", "dictionary_value_id": 5055881}]}
    ]


def test_attributes_skip_blank_values():
    item = build_import_item(
        _draft(attrs={"9163": {"value": "  ", "dictionary_value_id": None}}),
        currency_code="CNY",
    )
    assert item["attributes"] == []


def test_normalize_attrs_accepts_official_list_shape():
    normalized = normalize_attrs(
        [{"id": 31, "complex_id": 0, "values": [{"dictionary_value_id": 42, "value": "Nike"}]}]
    )
    assert normalized == {"31": {"value": "Nike", "dictionary_value_id": 42}}


def test_desc_ru_sent_as_attribute_4191():
    item = build_import_item(_draft(desc_ru="Тёплая куртка"), currency_code="CNY")
    entries = [a for a in item["attributes"] if a["id"] == 4191]
    assert entries == [
        {"id": 4191, "complex_id": 0, "values": [{"value": "Тёплая куртка"}]}
    ]
    assert {"id": 9163, "complex_id": 0, "values": [{"value": "男", "dictionary_value_id": 5055881}]} in item["attributes"]


def test_explicit_attribute_4191_wins_over_desc_ru():
    item = build_import_item(
        _draft(
            desc_ru="Тёплая куртка",
            attrs={
                "9163": {"value": "男", "dictionary_value_id": 5055881},
                "4191": {"value": "Описание из attrs", "dictionary_value_id": None},
            },
        ),
        currency_code="CNY",
    )
    entries = [a for a in item["attributes"] if a["id"] == 4191]
    assert entries == [
        {"id": 4191, "complex_id": 0, "values": [{"value": "Описание из attrs"}]}
    ]


@pytest.mark.parametrize("desc", ["", "   ", None])
def test_blank_desc_ru_not_sent(desc):
    item = build_import_item(_draft(desc_ru=desc), currency_code="CNY")
    assert [a for a in item["attributes"] if a["id"] == 4191] == []


def test_invalid_vat_rejected():
    with pytest.raises(PayloadError):
        build_import_item(_draft(vat="0.13"), currency_code="CNY")


def test_request_body_wraps_items():
    item = build_import_item(_draft(), currency_code="CNY")
    assert build_request_body([item]) == {"items": [item]}
