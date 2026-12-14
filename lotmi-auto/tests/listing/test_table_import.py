"""① 表格导入层测试（架构 §12 单元测试）。"""

from __future__ import annotations

import csv

import pytest

from app.listing.table_import.parser import parse_table, write_template_csv
from app.listing.table_import.schema import ListingValidationError
from app.listing.table_import.validator import load_and_validate, validate_batch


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


def test_valid_row_density_mm_g():
    rows = validate_batch([make_row()])
    assert rows[0].offer_id == "SKU-001"
    # 0.5g / 1000mm³ → 0.5*1000/1000 = 0.5 g/cm³，在 0.001–13.55 内
    assert rows[0].density_g_per_cm3() == pytest.approx(0.5)


def test_density_kg_normalized_to_g():
    # 1 kg = 1000g / (100mm)^3 = 1.0 g/cm³
    rows = validate_batch([make_row(weight="1", weight_unit="kg")])
    assert rows[0].density_g_per_cm3() == pytest.approx(1.0)


def test_density_lb_and_in_normalized():
    # 2 lb ≈ 907.185g；10in=254mm → 254^3 mm³ ≈ 16 387 064
    rows = validate_batch([
        make_row(weight="2", weight_unit="lb", depth="10", width="10", height="10",
                 dimension_unit="in"),
    ])
    density = rows[0].density_g_per_cm3()
    assert 0.05 < density < 0.06  # ≈0.0554
    assert 0.001 <= density <= 13.55


def test_density_cm_unit_normalized():
    # 100g / (5cm=50mm)^3 = 100*1000/125000 = 0.8
    rows = validate_batch([make_row(weight="100", weight_unit="g",
                                    depth="5", width="5", height="5",
                                    dimension_unit="cm")])
    assert rows[0].density_g_per_cm3() == pytest.approx(0.8)


def test_density_out_of_range_rejected():
    # 20kg=20000g / (100mm)^3 → 20 > 13.55
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(weight="20", weight_unit="kg")])
    assert any("密度" in i for i in exc.value.issues)


def test_enum_invalid_rejected():
    for field, bad in [("dimension_unit", "m"), ("weight_unit", "ton"),
                       ("vat", "0.15"), ("currency_code", "JPY")]:
        with pytest.raises(ListingValidationError) as exc:
            validate_batch([make_row(**{field: bad})])
        assert any(field in i for i in exc.value.issues)


def test_offer_id_duplicate_rejected():
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(), make_row(offer_id="SKU-001", image_paths="c.jpg")])
    assert any("offer_id" in i and "重复" in i for i in exc.value.issues)


def test_offer_id_too_long_rejected():
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(offer_id="x" * 51)])
    assert any("offer_id" in i for i in exc.value.issues)


def test_image_extension_rejected():
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(image_paths="a.gif")])
    assert any("扩展名" in i for i in exc.value.issues)


def test_image_count_bounds():
    with pytest.raises(ListingValidationError):
        validate_batch([make_row(image_paths="")])
    too_many = ";".join(f"i{j}.jpg" for j in range(31))
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(image_paths=too_many)])
    assert any("image_paths" in i for i in exc.value.issues)


def test_old_price_must_exceed_price():
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([make_row(old_price="500")])
    assert any("old_price" in i for i in exc.value.issues)
    rows = validate_batch([make_row(old_price="2000")])
    assert rows[0].old_price == "2000"


def test_missing_required_column_rejected():
    row = make_row()
    del row["weight"]
    with pytest.raises(ListingValidationError) as exc:
        validate_batch([row])
    assert any("weight" in i for i in exc.value.issues)


def test_csv_roundtrip(tmp_path):
    path = tmp_path / "batch.csv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(make_row().keys()))
        writer.writeheader()
        writer.writerow(make_row())
        writer.writerow(make_row(offer_id="SKU-002", image_paths="c.jpg"))
    rows = load_and_validate(path)
    assert [r.offer_id for r in rows] == ["SKU-001", "SKU-002"]


def test_excel_without_openpyxl_clear_error(tmp_path, monkeypatch):
    """openpyxl 未安装（sys.modules 占位 None）时明确提示改用 CSV。"""
    path = tmp_path / "batch.xlsx"
    path.write_bytes(b"not-a-real-xlsx")
    monkeypatch.setitem(__import__("sys").modules, "openpyxl", None)
    with pytest.raises(ListingValidationError) as exc:
        parse_table(path)
    assert any("CSV" in i for i in exc.value.issues)


def test_template_csv_written_is_parseable_header(tmp_path):
    path = tmp_path / "template.csv"
    write_template_csv(path)
    rows = parse_table(path)
    assert rows and set(rows[0].keys()) >= {"offer_id", "vat", "image_paths"}
