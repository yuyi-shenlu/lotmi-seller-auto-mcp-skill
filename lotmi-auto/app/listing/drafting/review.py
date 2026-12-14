"""③ AI 草稿层：审核状态机硬拦截（架构 §6.2 人工审核点）。

- review_status != CONFIRMED 的 item 不得进入批次（硬拦截，进批次前调用）；
- needs_review 未处理完不得 CONFIRMED。
"""

from __future__ import annotations

from typing import Iterable

from app.api.errors import AppError, ErrorCode
from app.listing.drafting.draft_schema import DraftItem


def assert_all_confirmed(items: Iterable[DraftItem]) -> list[DraftItem]:
    """批次硬拦截：任何非 CONFIRMED 项直接拒绝，列出 offer_id。"""
    blocked = [item for item in items if item.review_status != "CONFIRMED"]
    if blocked:
        offer_ids = ", ".join(item.offer_id or "<empty>" for item in blocked)
        raise AppError(
            ErrorCode.E_CONFIRM_REQUIRED,
            f"存在未确认草稿，禁止进入批次（{len(blocked)} 项）",
            details={"blocked_offer_ids": [i.offer_id for i in blocked]},
        )
    return list(items)


def confirm_item(item: DraftItem) -> DraftItem:
    """人工终审确认：needs_review 必须为空才可置 CONFIRMED。"""
    if item.review_status == "REJECTED":
        raise AppError(ErrorCode.E_VALIDATION, "已拒绝草稿不可确认")
    if item.needs_review:
        raise AppError(
            ErrorCode.E_CONFIRM_REQUIRED,
            "needs_review 未处理完，不得置为 CONFIRMED",
            details={"offer_id": item.offer_id, "needs_review": list(item.needs_review)},
        )
    item.review_status = "CONFIRMED"
    return item


def resolve_needs_review(item: DraftItem, tag: str) -> DraftItem:
    """人工处理完一个审核点后移除标签；全部处理完才可 confirm_item。"""
    if tag in item.needs_review:
        item.needs_review.remove(tag)
    return item
