"""① 表格导入层：CSV/Excel 文件解析为原始行字典。

CSV 用标准库 csv；Excel 用 openpyxl 且为可选依赖——
未安装时给出明确 ConfigurationError 提示改用 CSV，不崩溃、不静默。
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from app.listing.table_import.schema import COLUMN_ORDER, ListingValidationError


def read_csv(path: str | Path) -> list[dict[str, Any]]:
    """UTF-8（含 BOM 兼容）读取，首行为表头。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows: list[dict[str, Any]] = []
        for row in reader:
            cleaned = {k.strip(): v for k, v in row.items() if k is not None}
            rows.append(cleaned)
        return rows


def read_excel(path: str | Path) -> list[dict[str, Any]]:
    """openpyxl 可选依赖；缺失时明确报错并建议使用 CSV。"""
    try:
        import openpyxl  # noqa: F401  惰性 import，本机未装时走 except 分支
    except ImportError as exc:
        raise ListingValidationError([
            "Excel 解析需要可选依赖 openpyxl（未安装）；请改用 CSV 模板，"
            "或安装 openpyxl 后重试"
        ]) from exc
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows_iter = sheet.iter_rows(values_only=True)
        try:
            header = next(rows_iter)
        except StopIteration:
            return []
        columns = [str(c).strip() if c is not None else "" for c in header]
        rows: list[dict[str, Any]] = []
        for values in rows_iter:
            if all(v is None or str(v).strip() == "" for v in values):
                continue
            rows.append({col: v for col, v in zip(columns, values) if col})
        return rows
    finally:
        workbook.close()


def parse_table(path: str | Path) -> list[dict[str, Any]]:
    """按扩展名路由 CSV/Excel；未知扩展名报错。"""
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        return read_csv(path)
    if suffix in {".xlsx", ".xlsm"}:
        return read_excel(path)
    raise ListingValidationError([f"不支持的表格格式: {suffix or '无扩展名'}（支持 .csv/.xlsx）"])


def write_template_csv(path: str | Path) -> None:
    """落盘模板样例：仅表头 + 占位说明行，无任何真实数据。"""
    import csv as _csv

    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = _csv.writer(fh)
        writer.writerow(COLUMN_ORDER)
        writer.writerow([
            "SKU-占位请替换",  # offer_id
            "0",  # description_category_id（类目树叶子，人工确认）
            "0",  # type_id
            "0",  # depth
            "0",  # width
            "0",  # height
            "mm",  # dimension_unit
            "0",  # weight
            "g",  # weight_unit
            "0",  # price
            "RUB",  # currency_code
            "0.1",  # vat
            "img-1.jpg",  # image_paths（; 分隔，1-30 个 .jpg/.jpeg/.png）
            "0",  # primary_image_index
            "",  # brand
            "",  # barcode
            "",  # attributes_extra
            "",  # old_price
        ])
