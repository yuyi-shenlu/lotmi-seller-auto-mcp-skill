"""按官方 `v3ImportProductsRequestItem` 构建 item（服务器侧重写，不复用本机 batch_builder）。

必填 14 项：`attributes, description_category_id, depth, dimension_unit, height, images,
name, offer_id, price, type_id, vat, weight, weight_unit, width`。
官方无顶层 `brand`（品牌走 attribute id=31）；`barcode` 按用户决策先不传。
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping

NAME_MAX_LEN = 255
OFFER_ID_MAX_LEN = 50
MIN_IMAGES = 1
MAX_IMAGES = 30
DIMENSION_UNIT = "mm"
WEIGHT_UNIT = "g"
VAT_VALUES = ("0", "0.05", "0.07", "0.1", "0.2", "0.22")
# 官方：填写 type_id 时可以不在 attributes 中指定 id=8229 的属性，type_id 优先
TYPE_ATTRIBUTE_ID = 8229
# 平台事实：商品描述走 attribute id=4191（与 lotmi-auto batch_builder 的 DESCRIPTION_ATTRIBUTE_ID 同源）
DESCRIPTION_ATTRIBUTE_ID = 4191

REQUIRED_ITEM_FIELDS = (
    "attributes",
    "description_category_id",
    "depth",
    "dimension_unit",
    "height",
    "images",
    "name",
    "offer_id",
    "price",
    "type_id",
    "vat",
    "weight",
    "weight_unit",
    "width",
)


class PayloadError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def normalize_attrs(raw: Any) -> dict[str, dict[str, Any]]:
    """统一成 `{attribute_id: {"value": str, "dictionary_value_id": int|None}}`。

    接受两种来源：本机 skill 产出的官方形状 `[{id, complex_id, values:[...]}]`，
    以及前端下拉回写的 map 形状。
    """
    normalized: dict[str, dict[str, Any]] = {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            try:
                attr_id = int(key)
            except (TypeError, ValueError):
                continue
            if isinstance(value, Mapping):
                dict_id = value.get("dictionary_value_id")
                normalized[str(attr_id)] = {
                    "value": str(value.get("value") or ""),
                    "dictionary_value_id": int(dict_id) if dict_id else None,
                }
            elif value is not None:
                normalized[str(attr_id)] = {
                    "value": str(value),
                    "dictionary_value_id": None,
                }
        return normalized
    if isinstance(raw, Iterable) and not isinstance(raw, (str, bytes)):
        for entry in raw:
            if not isinstance(entry, Mapping):
                continue
            try:
                attr_id = int(entry.get("id"))
            except (TypeError, ValueError):
                continue
            values = entry.get("values") or []
            first = values[0] if values and isinstance(values[0], Mapping) else {}
            dict_id = first.get("dictionary_value_id")
            normalized[str(attr_id)] = {
                "value": str(first.get("value") or ""),
                "dictionary_value_id": int(dict_id) if dict_id else None,
            }
    return normalized


def _positive_int(value: Any, field: str, problems: list[str]) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        problems.append(f"{field} 必须为整数（当前值非法）")
        return 0
    if number <= 0:
        problems.append(f"{field} 必须为正整数（当前 {number}）")
        return 0
    return number


def _price_str(value: Any, problems: list[str]) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        problems.append("price 缺失")
        return "0"
    try:
        amount = Decimal(text)
    except InvalidOperation:
        problems.append("price 不是合法数字")
        return "0"
    if amount <= 0:
        problems.append("price 必须 > 0")
    return text


def _images(draft: Mapping[str, Any], problems: list[str]) -> list[str]:
    urls: list[str] = []
    for entry in draft.get("images") or []:
        url = ""
        if isinstance(entry, Mapping):
            url = str(entry.get("public_url") or "").strip()
        elif entry:
            url = str(entry).strip()
        if not url:
            continue
        if not (url.startswith("http://") or url.startswith("https://")):
            problems.append(f"图片 URL 必须是公网 http(s) 地址：{url[:80]}")
            continue
        urls.append(url)
    if len(urls) < MIN_IMAGES:
        problems.append(f"images 至少 {MIN_IMAGES} 张（当前 {len(urls)}）")
    if len(urls) > MAX_IMAGES:
        problems.append(f"images 最多 {MAX_IMAGES} 张（当前 {len(urls)}）")
    return urls


def build_attributes(attrs: Any, desc_ru: Any = None) -> list[dict[str, Any]]:
    """恒输出 attributes（官方必填），空值属性不写入。

    商品描述走 attribute id=4191：attrs 里已显式提供 4191 时以 attrs 为准（不重复添加），
    否则在 desc_ru 去空白后非空时追加一条。
    """
    normalized = normalize_attrs(attrs)
    entries: list[dict[str, Any]] = []
    for key, raw in sorted(normalized.items(), key=lambda kv: int(kv[0])):
        value = str(raw.get("value") or "").strip()
        if not value:
            continue
        item_value: dict[str, Any] = {"value": value}
        dictionary_value_id = raw.get("dictionary_value_id")
        if dictionary_value_id:
            item_value["dictionary_value_id"] = int(dictionary_value_id)
        entries.append(
            {"id": int(key), "complex_id": 0, "values": [item_value]}
        )
    description = "" if desc_ru is None else str(desc_ru).strip()
    if description and str(DESCRIPTION_ATTRIBUTE_ID) not in normalized:
        entries.append(
            {
                "id": DESCRIPTION_ATTRIBUTE_ID,
                "complex_id": 0,
                "values": [{"value": description}],
            }
        )
    return entries


def build_import_item(draft: Mapping[str, Any], *, currency_code: str) -> dict[str, Any]:
    problems: list[str] = []

    name = str(draft.get("name_ru") or "").strip()
    if not name:
        problems.append("name 缺失")
    elif len(name) > NAME_MAX_LEN:
        problems.append(f"name 超长（{len(name)}/{NAME_MAX_LEN}）")

    offer_id = str(draft.get("offer_id") or "").strip()
    if not offer_id:
        problems.append("offer_id 缺失")
    elif len(offer_id) > OFFER_ID_MAX_LEN:
        problems.append(f"offer_id 超长（{len(offer_id)}/{OFFER_ID_MAX_LEN}）")

    category_id = _positive_int(draft.get("category_id"), "description_category_id", problems)
    type_id = _positive_int(draft.get("type_id"), "type_id", problems)
    depth = _positive_int(draft.get("depth_mm"), "depth", problems)
    width = _positive_int(draft.get("width_mm"), "width", problems)
    height = _positive_int(draft.get("height_mm"), "height", problems)
    weight = _positive_int(draft.get("weight_g"), "weight", problems)

    price = _price_str(draft.get("price"), problems)
    vat = str(draft.get("vat") or "").strip()
    if vat not in VAT_VALUES:
        problems.append(f"vat 必须为 {', '.join(VAT_VALUES)} 之一（当前 {vat or '空'}）")

    currency = str(currency_code or "").strip().upper()
    if not currency:
        problems.append("currency_code 缺失（应由预检从账户币种填充）")

    images = _images(draft, problems)
    attributes = build_attributes(draft.get("attrs"), draft.get("desc_ru"))

    if problems:
        raise PayloadError(problems)

    return {
        "name": name,
        "offer_id": offer_id,
        "description_category_id": category_id,
        "type_id": type_id,
        "dimension_unit": DIMENSION_UNIT,
        "depth": depth,
        "width": width,
        "height": height,
        "weight_unit": WEIGHT_UNIT,
        "weight": weight,
        "price": price,
        "vat": vat,
        "currency_code": currency,
        "images": images,
        "attributes": attributes,
    }


def build_request_body(items: list[Mapping[str, Any]]) -> dict[str, Any]:
    return {"items": [dict(item) for item in items]}
