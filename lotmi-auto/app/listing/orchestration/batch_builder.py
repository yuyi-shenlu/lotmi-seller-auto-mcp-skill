"""④ 批量提交编排层：草稿 + 表格行 → /v3/product/import 14 字段 payload → ≤100 件切片。"""

from __future__ import annotations

from typing import Any, Mapping

from app.listing.drafting.draft_schema import DraftItem
from app.listing.table_import.schema import TableRow
from app.listing.table_import.validator import assert_rows_complete

MAX_BATCH_SIZE = 100

# 描述属性固定 id（平台事实基线：description_attribute id=4191）
DESCRIPTION_ATTRIBUTE_ID = 4191


def build_import_item(draft: DraftItem, row: TableRow) -> dict[str, Any]:
    """拼装单件商品的 14 必填字段 payload。

    实物数据（尺寸/重量/价格/VAT/类目）全部来自表格行，不由草稿/AI 提供；
    标题与描述属性来自已确认草稿；图片 URL 来自图床上传结果（ok 项）。
    """
    image_urls = [
        img.public_url
        for img in draft.images
        if img.upload_status == "ok" and img.public_url
    ]
    attributes = list(draft.attributes) + [
        entry for entry in (row.attributes_extra or []) if isinstance(entry, Mapping)
    ]
    item: dict[str, Any] = {
        "name": draft.name_ru,
        "offer_id": row.offer_id,
        "description_category_id": row.description_category_id,
        "type_id": row.type_id,
        "dimension_unit": row.dimension_unit,
        "depth": row.depth,
        "width": row.width,
        "height": row.height,
        "weight_unit": row.weight_unit,
        "weight": row.weight,
        "price": row.price,
        "currency_code": row.currency_code,
        "vat": row.vat,
        "images": image_urls,
    }
    description = dict(draft.description_attribute or {})
    if description:
        description.setdefault("id", DESCRIPTION_ATTRIBUTE_ID)
        description.setdefault("complex_id", 0)
        attributes.append(description)
    if attributes:
        item["attributes"] = attributes
    if row.old_price is not None:
        item["old_price"] = row.old_price
    if row.primary_image_index and row.primary_image_index < len(image_urls):
        # 主图置首：按表格 primary_image_index 调整 images 顺序（存在主图时 ≤29 张附加）
        primary = image_urls.pop(row.primary_image_index)
        image_urls.insert(0, primary)
    if row.brand:
        item["brand"] = row.brand
    if row.barcode:
        item["barcode"] = row.barcode
    return item


def build_batch(items: list[tuple[DraftItem, TableRow]]) -> list[dict[str, Any]]:
    # 提交前硬拦截（v1.2）：宽松导入产生的 pending_selection 行必须先补齐
    # offer_id/类目/type_id；未补齐在此处（闸门前）直接拒绝。
    assert_rows_complete([row for _, row in items])
    return [build_import_item(draft, row) for draft, row in items]


def slice_batches(payload_items: list[dict[str, Any]], max_size: int = MAX_BATCH_SIZE) -> list[list[dict[str, Any]]]:
    """≤100 件/批切片（架构 §6.4）。"""
    if max_size <= 0:
        raise ValueError("max_size 必须为正数")
    return [
        payload_items[i:i + max_size]
        for i in range(0, len(payload_items), max_size)
    ]
