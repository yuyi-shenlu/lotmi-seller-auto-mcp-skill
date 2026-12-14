"""③ AI 草稿层：草稿清单 JSON 结构与校验（架构 §6.2）。

代码不做任何标题/描述/属性生成——生成发生在 WorkBuddy 侧；
本层只定义结构、校验结构与审核状态流转。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Mapping

from app.listing.table_import.schema import ListingValidationError

TITLE_MAX_LEN = 255

TITLE_SOURCES: frozenset[str] = frozenset({"history_reuse", "image_new", "manual"})
REVIEW_STATUSES: frozenset[str] = frozenset({"DRAFT", "PENDING_CONFIRM", "CONFIRMED", "REJECTED"})
NEEDS_REVIEW_TAGS: frozenset[str] = frozenset({
    "title_compliance",
    "category_commission",
    "attribute_semantics",
})
IMAGE_UPLOAD_STATUSES: frozenset[str] = frozenset({"ok", "failed"})


@dataclass
class DraftImage:
    local_path: str
    public_url: str | None = None
    upload_status: str = "failed"


@dataclass
class DraftItem:
    offer_id: str
    name_ru: str
    title_source: str
    description_attribute: dict[str, Any]  # {"id":4191,"complex_id":0,"values":[...]}
    attributes: list[dict[str, Any]] = field(default_factory=list)
    images: list[DraftImage] = field(default_factory=list)
    review_status: str = "DRAFT"
    needs_review: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    source_ref: str = ""  # "文件名 + 行号"
    # v1.2 增补：词块组合的备选标题（可选，来自 title_corpus 匹配供 AI/人工挑选）
    title_candidates: list[str] = field(default_factory=list)


@dataclass
class DraftBatch:
    batch_id: str
    source_template: str
    items: list[DraftItem] = field(default_factory=list)


def make_draft_item(**kwargs: Any) -> DraftItem:
    """构造并校验单个草稿项；结构非法抛 ListingValidationError。"""
    try:
        item = DraftItem(**kwargs)
    except TypeError as exc:
        raise ListingValidationError([f"草稿字段非法: {exc}"]) from exc
    validate_draft_item(item)
    return item


def validate_draft_item(item: DraftItem) -> None:
    issues: list[str] = []
    if not item.offer_id.strip():
        issues.append("草稿 offer_id 缺失")
    name = item.name_ru
    if not name.strip():
        issues.append("草稿 name_ru 缺失（标题由草稿层提供，不由表格提供）")
    if len(name) > TITLE_MAX_LEN:
        issues.append(f"草稿 name_ru 超长（>{TITLE_MAX_LEN}，保守上限）")
    if item.title_source not in TITLE_SOURCES:
        issues.append("草稿 title_source 非法（允许 history_reuse/image_new/manual）")
    # v1.2：title_candidates 可选，每条 ≤255（与主标题同一保守上限）
    for candidate in item.title_candidates:
        if len(candidate) > TITLE_MAX_LEN:
            issues.append(f"草稿 title_candidates 存在超长项（>{TITLE_MAX_LEN}，保守上限）")
            break
    if item.review_status not in REVIEW_STATUSES:
        issues.append("草稿 review_status 非法（允许 DRAFT/PENDING_CONFIRM/CONFIRMED/REJECTED）")
    for tag in item.needs_review:
        if tag not in NEEDS_REVIEW_TAGS:
            issues.append("草稿 needs_review 标签非法")
            break
    for image in item.images:
        if image.upload_status not in IMAGE_UPLOAD_STATUSES:
            issues.append("草稿 images[].upload_status 非法（允许 ok/failed）")
            break
    if issues:
        raise ListingValidationError(issues)


def item_to_dict(item: DraftItem) -> dict[str, Any]:
    """草稿项 → 可 JSON 序列化的 dict（供 prepare payload）。"""
    return {
        "offer_id": item.offer_id,
        "name_ru": item.name_ru,
        "title_source": item.title_source,
        "description_attribute": item.description_attribute,
        "attributes": item.attributes,
        "images": [
            {
                "local_path": img.local_path,
                "public_url": img.public_url,
                "upload_status": img.upload_status,
            }
            for img in item.images
        ],
        "review_status": item.review_status,
        "needs_review": list(item.needs_review),
        "issues": list(item.issues),
        "source_ref": item.source_ref,
        "title_candidates": list(item.title_candidates),
    }


def batch_to_dict(batch: DraftBatch) -> dict[str, Any]:
    return {
        "batch_id": batch.batch_id,
        "source_template": batch.source_template,
        "items": [item_to_dict(i) for i in batch.items],
    }


def _parse_image(raw: Mapping[str, Any], issues: list[str]) -> DraftImage:
    local_path = str(raw.get("local_path", "")).strip()
    if not local_path:
        issues.append("草稿 images[].local_path 缺失")
    upload_status = str(raw.get("upload_status", "failed"))
    if upload_status not in IMAGE_UPLOAD_STATUSES:
        issues.append("草稿 images[].upload_status 非法（允许 ok/failed）")
    public_url = raw.get("public_url")
    return DraftImage(
        local_path=local_path,
        public_url=str(public_url) if public_url else None,
        upload_status=upload_status,
    )


def parse_draft_batch(payload: Mapping[str, Any]) -> DraftBatch:
    """从 JSON dict 解析并校验草稿清单（外部输入唯一入口）。"""
    issues: list[str] = []
    batch_id = str(payload.get("batch_id", "")).strip()
    if not batch_id:
        issues.append("草稿 batch_id 缺失")
    source_template = str(payload.get("source_template", ""))
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        issues.append("草稿 items 缺失或为空数组")
        raw_items = []

    items: list[DraftItem] = []
    for idx, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, Mapping):
            issues.append(f"草稿 items[{idx}] 不是对象")
            continue
        name_ru = str(raw.get("name_ru", ""))
        if len(name_ru) > TITLE_MAX_LEN:
            issues.append(f"草稿 items[{idx}] name_ru 超长（>{TITLE_MAX_LEN}）")
        title_source = str(raw.get("title_source", ""))
        if title_source not in TITLE_SOURCES:
            issues.append(f"草稿 items[{idx}] title_source 非法")
        review_status = str(raw.get("review_status", "DRAFT"))
        if review_status not in REVIEW_STATUSES:
            issues.append(f"草稿 items[{idx}] review_status 非法")
        needs_review = [str(t) for t in raw.get("needs_review", []) or []]
        for tag in needs_review:
            if tag not in NEEDS_REVIEW_TAGS:
                issues.append(f"草稿 items[{idx}] needs_review 标签非法")
                break
        images_raw = raw.get("images", []) or []
        images = [_parse_image(img, issues) for img in images_raw if isinstance(img, Mapping)]
        # v1.2：title_candidates 可选——旧草稿 JSON 无此字段必须兼容（缺省空表）
        title_candidates = [str(c) for c in raw.get("title_candidates") or []]
        if any(len(c) > TITLE_MAX_LEN for c in title_candidates):
            issues.append(f"草稿 items[{idx}] title_candidates 存在超长项（>{TITLE_MAX_LEN}）")
        items.append(
            DraftItem(
                offer_id=str(raw.get("offer_id", "")).strip(),
                name_ru=name_ru,
                title_source=title_source,
                description_attribute=dict(raw.get("description_attribute") or {}),
                attributes=list(raw.get("attributes") or []),
                images=images,
                review_status=review_status,
                needs_review=needs_review,
                issues=[str(i) for i in raw.get("issues", []) or []],
                source_ref=str(raw.get("source_ref", "")),
                title_candidates=title_candidates,
            )
        )

    if issues:
        raise ListingValidationError(issues)
    return DraftBatch(batch_id=batch_id, source_template=source_template, items=items)


def parse_draft_json(text: str) -> DraftBatch:
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise ListingValidationError(["草稿 JSON 不是合法 JSON"]) from exc
    if not isinstance(payload, Mapping):
        raise ListingValidationError(["草稿 JSON 顶层必须是对象"])
    return parse_draft_batch(payload)
