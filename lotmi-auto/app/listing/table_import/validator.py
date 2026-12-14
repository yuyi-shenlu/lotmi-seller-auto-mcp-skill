"""① 表格导入层：批级校验——offer_id 唯一、密度区间、old_price > price。

先经 schema.parse_row 做字段级校验（含单位枚举、图片扩展名），
再做跨字段校验；密度计算前按 weight_unit/dimension_unit 归一化为 g/mm。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.listing.table_import.parser import parse_table
from app.listing.table_import.schema import (
    DENSITY_MAX,
    DENSITY_MIN,
    ListingValidationError,
    TableRow,
    parse_row,
)


def validate_batch(raw_rows: list[dict[str, Any]], *, strict: bool = True) -> list[TableRow]:
    """整批解析与校验；任何问题聚合抛 ListingValidationError（含全部 issue）。

    strict=False（宽松模式，v1.2 一图流）：offer_id/类目/type_id 缺省行不报错，
    标记 pending_selection 留待用户"选"；offer_id 唯一性只对非空 id 生效
    （空 id 稍后由 fill_auto_offer_ids 批内唯一补齐）；
    实物列与密度/old_price 校验零放松。
    """
    issues: list[str] = []
    parsed: list[TableRow] = []
    seen_offer_ids: set[str] = set()
    duplicate_offer_ids: set[str] = set()

    for idx, raw in enumerate(raw_rows, start=1):
        try:
            row = parse_row(raw, idx, strict=strict)
        except ListingValidationError as exc:
            issues.extend(exc.issues)
            continue
        if row.offer_id:
            if row.offer_id in seen_offer_ids:
                duplicate_offer_ids.add(row.offer_id)
            else:
                seen_offer_ids.add(row.offer_id)
        parsed.append(row)

    if duplicate_offer_ids:
        issues.append("offer_id 批内重复（数量: %d，批内必须唯一）" % len(duplicate_offer_ids))

    for row in parsed:
        density = row.density_g_per_cm3()
        if density < DENSITY_MIN or density > DENSITY_MAX:
            issues.append(
                f"行 {row.source_row}: 密度超出 {DENSITY_MIN}-{DENSITY_MAX} 区间"
                "（已按 weight_unit/dimension_unit 归一化为 g/mm 计算）"
            )
        if row.old_price is not None:
            try:
                if float(row.old_price) <= float(row.price):
                    issues.append(f"行 {row.source_row}: old_price 必须 > price")
            except ValueError:
                pass  # 字段级校验已覆盖

    if issues:
        raise ListingValidationError(issues)
    return parsed


def load_and_validate(path: str | Path, *, strict: bool = True) -> list[TableRow]:
    return validate_batch(parse_table(path), strict=strict)


def assert_rows_complete(rows: list[TableRow]) -> list[TableRow]:
    """提交前硬闸门（v1.2）：宽松导入的 pending 行必须先补齐。

    按字段**实际值**复核 offer_id/description_category_id/type_id
    （用户/自动补齐即视为已选定，过期标记一并刷新），未补齐硬拦截——
    宽松只存在于导入阶段，提交闸门零放松。
    """
    issues: list[str] = []
    for row in rows:
        missing: list[str] = []
        if not row.offer_id:
            missing.append("offer_id")
        if row.description_category_id is None:
            missing.append("description_category_id")
        if row.type_id is None:
            missing.append("type_id")
        # 以字段实际值为准刷新 pending_selection，丢弃过期标记
        row.pending_selection = missing
        if missing:
            issues.append(
                f"行 {row.source_row}: 提交前未补齐（{', '.join(missing)}）——"
                "宽松仅限导入阶段，offer_id/类目/type_id 须人工选定或自动生成后放行"
            )
    if issues:
        raise ListingValidationError(issues)
    return rows
