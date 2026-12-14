"""① 表格导入层：模板列定义、单行解析与归一化（架构 §6.1）。

铁律：
- 不猜任何实物数据：尺寸/重量/价格/VAT/类目一律来自用户填表；
- 密度校验前先按 weight_unit/dimension_unit 归一化为 g/mm（审查 L3）；
- 标题不由表格提供（由草稿层生成）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

# ---- 模板列定义（架构 §6.1）----
COLUMN_ORDER: tuple[str, ...] = (
    "offer_id",
    "description_category_id",
    "type_id",
    "depth",
    "width",
    "height",
    "dimension_unit",
    "weight",
    "weight_unit",
    "price",
    "currency_code",
    "vat",
    "image_paths",
    "primary_image_index",
    "brand",
    "barcode",
    "attributes_extra",
    "old_price",
)

# 必填列（对应导入 14 必填字段：名称来自草稿，其余由表格提供）
REQUIRED_COLUMNS: tuple[str, ...] = (
    "offer_id",
    "description_category_id",
    "type_id",
    "depth",
    "width",
    "height",
    "dimension_unit",
    "weight",
    "weight_unit",
    "price",
    "vat",
    "image_paths",
)

DIMENSION_UNITS: frozenset[str] = frozenset({"mm", "cm", "in"})
WEIGHT_UNITS: frozenset[str] = frozenset({"g", "kg", "lb"})
VAT_VALUES: frozenset[str] = frozenset({"0", "0.05", "0.07", "0.1", "0.2", "0.22"})
CURRENCY_CODES: frozenset[str] = frozenset({"RUB", "BYN", "KZT", "EUR", "USD", "CNY"})
DEFAULT_CURRENCY: str = "RUB"
IMAGE_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png"})
MIN_IMAGES, MAX_IMAGES = 1, 30
OFFER_ID_MAX_LEN = 50

# 宽松模式（v1.2 一图流）：可缺省、留待用户"选"的列。
# 实物列（尺寸/重量/价格/VAT/单位/图片）不在其列——平台硬约束，AI 不可猜。
LENIENT_OPTIONAL_COLUMNS: tuple[str, ...] = (
    "offer_id",
    "description_category_id",
    "type_id",
)

# 密度合法区间（g/mm³ ×1000 口径，架构 §6.1）：0.001–13.55
DENSITY_MIN, DENSITY_MAX = 0.001, 13.55

# 单位归一化因子（审查 L3）
WEIGHT_TO_G: dict[str, float] = {"g": 1.0, "kg": 1000.0, "lb": 453.59237}
DIM_TO_MM: dict[str, float] = {"mm": 1.0, "cm": 10.0, "in": 25.4}


class ListingValidationError(ValueError):
    """表格/草稿校验失败。消息只含列名与行号，不含用户数据值。"""

    def __init__(self, issues: list[str]) -> None:
        self.issues = list(issues)
        super().__init__("; ".join(self.issues))


@dataclass
class TableRow:
    """规范化后的一行表格数据。

    宽松模式下 offer_id/description_category_id/type_id 可缺省
    （offer_id 为空串，两个 id 为 None），缺省列名记入 pending_selection；
    提交前必须经 assert_rows_complete 硬拦截校验补齐（宽松仅限导入阶段）。
    """

    offer_id: str
    description_category_id: int | None
    type_id: int | None
    depth: int
    width: int
    height: int
    dimension_unit: str
    weight: int
    weight_unit: str
    price: str
    vat: str
    image_paths: list[str] = field(default_factory=list)
    currency_code: str = DEFAULT_CURRENCY
    primary_image_index: int = 0
    brand: str | None = None
    barcode: str | None = None
    attributes_extra: list[dict[str, Any]] = field(default_factory=list)
    old_price: str | None = None
    source_row: int = -1  # 1-based 表格行号，定位用
    pending_selection: list[str] = field(default_factory=list)

    # ---- 归一化（审查 L3）：先统一 g/mm，再算密度 ----
    def weight_g(self) -> float:
        return self.weight * WEIGHT_TO_G[self.weight_unit]

    def volume_mm3(self) -> float:
        return float(self.height * DIM_TO_MM[self.dimension_unit]
                     * self.width * DIM_TO_MM[self.dimension_unit]
                     * self.depth * DIM_TO_MM[self.dimension_unit])

    def density_g_per_cm3(self) -> float:
        """weight(g) × 1000 / (height×width×depth, mm³)。"""
        volume = self.volume_mm3()
        if volume <= 0:
            return float("inf")
        return self.weight_g() * 1000.0 / volume


def _norm_text(raw: Any) -> str:
    if raw is None:
        return ""
    return str(raw).strip()


def _to_int(raw: Any, column: str, issues: list[str], row_no: int) -> int | None:
    text = _norm_text(raw)
    if not text:
        issues.append(f"行 {row_no}: 列 {column} 缺失")
        return None
    try:
        return int(text)
    except ValueError:
        issues.append(f"行 {row_no}: 列 {column} 不是整数")
        return None


def _to_optional_int(raw: Any, column: str, issues: list[str], row_no: int) -> int | None:
    """宽松模式专用：缺省返回 None（不报错），非空非法仍报错。"""
    text = _norm_text(raw)
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        issues.append(f"行 {row_no}: 列 {column} 不是整数")
        return None


def parse_row(raw: Mapping[str, Any], row_no: int, *, strict: bool = True) -> TableRow:
    """单行解析与字段级校验；失败聚合为 ListingValidationError。

    strict=True（默认）：14 必填字段全强制（既有行为不变）。
    strict=False（宽松模式，v1.2 一图流）：offer_id/description_category_id/
    type_id 可缺省，缺省行标记 pending_selection；实物列仍强制必填。
    """
    issues: list[str] = []

    # 必填列存在且非空（宽松模式跳过可缺省列）
    for col in REQUIRED_COLUMNS:
        if strict or col not in LENIENT_OPTIONAL_COLUMNS:
            if col not in raw or _norm_text(raw.get(col)) == "":
                issues.append(f"行 {row_no}: 列 {col} 缺失")

    pending_selection: list[str] = []
    if not strict:
        for col in LENIENT_OPTIONAL_COLUMNS:
            if col not in raw or _norm_text(raw.get(col)) == "":
                pending_selection.append(col)

    offer_id = _norm_text(raw.get("offer_id"))
    if offer_id and len(offer_id) > OFFER_ID_MAX_LEN:
        issues.append(f"行 {row_no}: 列 offer_id 超长（>{OFFER_ID_MAX_LEN}）")

    if strict:
        category_id = _to_int(raw.get("description_category_id"), "description_category_id", issues, row_no)
        type_id = _to_int(raw.get("type_id"), "type_id", issues, row_no)
    else:
        category_id = _to_optional_int(raw.get("description_category_id"), "description_category_id", issues, row_no)
        type_id = _to_optional_int(raw.get("type_id"), "type_id", issues, row_no)
    dims: dict[str, int | None] = {}
    for col in ("depth", "width", "height"):
        value = _to_int(raw.get(col), col, issues, row_no)
        if value is not None and value <= 0:
            issues.append(f"行 {row_no}: 列 {col} 必须 > 0")
        dims[col] = value
    weight = _to_int(raw.get("weight"), "weight", issues, row_no)
    if weight is not None and weight <= 0:
        issues.append(f"行 {row_no}: 列 weight 必须 > 0")

    dimension_unit = _norm_text(raw.get("dimension_unit")).lower()
    if dimension_unit and dimension_unit not in DIMENSION_UNITS:
        issues.append(f"行 {row_no}: 列 dimension_unit 非法（允许 mm/cm/in）")
    weight_unit = _norm_text(raw.get("weight_unit")).lower()
    if weight_unit and weight_unit not in WEIGHT_UNITS:
        issues.append(f"行 {row_no}: 列 weight_unit 非法（允许 g/kg/lb）")

    price = _norm_text(raw.get("price"))
    if price:
        try:
            if float(price) <= 0:
                issues.append(f"行 {row_no}: 列 price 必须 > 0")
        except ValueError:
            issues.append(f"行 {row_no}: 列 price 不是数字字符串")

    vat = _norm_text(raw.get("vat"))
    if vat and vat not in VAT_VALUES:
        issues.append(f"行 {row_no}: 列 vat 非法（允许 0/0.05/0.07/0.1/0.2/0.22）")

    currency_code = _norm_text(raw.get("currency_code")).upper() or DEFAULT_CURRENCY
    if currency_code not in CURRENCY_CODES:
        issues.append(f"行 {row_no}: 列 currency_code 非法（允许 RUB/BYN/KZT/EUR/USD/CNY）")

    image_paths = [p.strip() for p in _norm_text(raw.get("image_paths")).split(";") if p.strip()]
    if len(image_paths) < MIN_IMAGES or len(image_paths) > MAX_IMAGES:
        issues.append(f"行 {row_no}: 列 image_paths 数量非法（{MIN_IMAGES}-{MAX_IMAGES} 个）")
    for path in image_paths:
        ext = ("." + path.rsplit(".", 1)[-1].lower()) if "." in path else ""
        if ext not in IMAGE_EXTENSIONS:
            issues.append(f"行 {row_no}: 图片扩展名非法（仅 .jpg/.jpeg/.png）")
            break

    primary_image_index = 0
    raw_pii = _norm_text(raw.get("primary_image_index"))
    if raw_pii:
        try:
            primary_image_index = int(raw_pii)
        except ValueError:
            issues.append(f"行 {row_no}: 列 primary_image_index 不是整数")
        else:
            if not (0 <= primary_image_index < max(len(image_paths), 1)):
                issues.append(f"行 {row_no}: 列 primary_image_index 越界")

    old_price = _norm_text(raw.get("old_price")) or None
    if old_price:
        try:
            if float(old_price) <= 0:
                issues.append(f"行 {row_no}: 列 old_price 必须 > 0")
        except ValueError:
            issues.append(f"行 {row_no}: 列 old_price 不是数字字符串")

    attributes_extra: list[dict[str, Any]] = []
    raw_extra = _norm_text(raw.get("attributes_extra"))
    if raw_extra:
        import json

        try:
            parsed = json.loads(raw_extra)
            if not isinstance(parsed, list):
                issues.append(f"行 {row_no}: 列 attributes_extra 必须是 JSON 数组")
            else:
                attributes_extra = parsed
        except ValueError:
            issues.append(f"行 {row_no}: 列 attributes_extra 不是合法 JSON")

    if issues:
        raise ListingValidationError(issues)

    if strict:
        assert category_id is not None and type_id is not None
    assert dims["depth"] is not None and dims["width"] is not None and dims["height"] is not None
    assert weight is not None
    return TableRow(
        offer_id=offer_id,
        description_category_id=category_id,
        type_id=type_id,
        depth=dims["depth"],
        width=dims["width"],
        height=dims["height"],
        dimension_unit=dimension_unit,
        weight=weight,
        weight_unit=weight_unit,
        price=price,
        vat=vat,
        image_paths=image_paths,
        currency_code=currency_code,
        primary_image_index=primary_image_index,
        brand=_norm_text(raw.get("brand")) or None,
        barcode=_norm_text(raw.get("barcode")) or None,
        attributes_extra=attributes_extra,
        old_price=old_price,
        source_row=row_no,
        pending_selection=pending_selection,
    )


# ---- v1.2 一图流：offer_id 自动生成（稳定可复现，纯函数零随机） ----

_AUTO_ID_SEQ_WIDTH = 3  # 序号零补位宽度
_AUTO_ID_PREFIX_TAG = "AI-"
_AUTO_ID_SUFFIX = "-" + "0" * _AUTO_ID_SEQ_WIDTH
# "AI-<prefix>-<NNN>" 总长 ≤ OFFER_ID_MAX_LEN
_AUTO_PREFIX_MAX = OFFER_ID_MAX_LEN - len(_AUTO_ID_PREFIX_TAG) - len(_AUTO_ID_SUFFIX)


def auto_offer_id(batch_prefix: str, seq: int) -> str:
    """生成自动 offer_id：``AI-<batch前缀>-<序号>``。

    - 稳定可复现：仅由 (batch_prefix, seq) 决定，无随机、无时钟；
    - 前缀只保留字母/数字/-/_，其余归一为 -，空前缀回落为 "B"；
    - 总长恒 ≤ OFFER_ID_MAX_LEN（50）。
    """
    prefix = re.sub(r"[^A-Za-z0-9_-]+", "-", str(batch_prefix).strip())
    prefix = prefix.strip("-") or "B"
    prefix = prefix[:_AUTO_PREFIX_MAX]
    return f"{_AUTO_ID_PREFIX_TAG}{prefix}-{int(seq):0{_AUTO_ID_SEQ_WIDTH}d}"


def fill_auto_offer_ids(rows: list[TableRow], batch_prefix: str) -> list[str]:
    """为 pending offer_id 的行按行序生成自动 offer_id（原地补齐）。

    与批内既有 offer_id（用户填写或已生成）冲突时跳号，保证批内唯一；
    返回本次新分配的 offer_id 列表。
    """
    existing = {row.offer_id for row in rows if row.offer_id}
    assigned: list[str] = []
    seq = 0
    for row in rows:
        if row.offer_id:
            continue
        while True:
            seq += 1
            candidate = auto_offer_id(batch_prefix, seq)
            if candidate not in existing:
                break
        existing.add(candidate)
        row.offer_id = candidate
        if "offer_id" in row.pending_selection:
            row.pending_selection.remove("offer_id")
        assigned.append(candidate)
    return assigned
