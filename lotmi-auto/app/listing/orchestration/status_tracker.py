"""⑤ 状态追踪层：task_id 轮询 /v1/product/import/info，逐项结果汇总（架构 §5/§6.4）。

- 状态映射：pending/imported/failed/skipped；
- errors[].field/attribute_id 逐项定位；
- 汇总结果可持久化为 JSON；
- 上游错误文案映射统一错误码（E_IMAGE_UNREACHABLE/E_CATEGORY_INVALID/E_IMPORT_FAILED）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Mapping

from app.api.errors import AppError, ErrorCode

# fetch_fn(task_id) -> 上游 import/info 响应；真实环境由契约端点驱动
Fetcher = Callable[[str], Mapping[str, Any]]

STATUS_PENDING = "pending"
STATUS_IMPORTED = "imported"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"

# 上游错误文案 → 统一错误码（架构 §6.5）
_ERROR_CODE_TEXT_MAP: tuple[tuple[str, ErrorCode], ...] = (
    ("all_image_failed", ErrorCode.E_IMAGE_UNREACHABLE),
    ("all_image_unprocessed", ErrorCode.E_IMAGE_UNREACHABLE),
    ("description_category_invalid", ErrorCode.E_CATEGORY_INVALID),
    ("description_category_has_no_description_type", ErrorCode.E_CATEGORY_INVALID),
    ("error_attribute_values_empty", ErrorCode.E_VALIDATION),
)


def map_item_error(message: str) -> ErrorCode:
    lowered = (message or "").lower()
    for marker, code in _ERROR_CODE_TEXT_MAP:
        if marker in lowered:
            return code
    return ErrorCode.E_IMPORT_FAILED


class StatusTracker:
    def __init__(self, fetch_fn: Fetcher) -> None:
        self.fetch_fn = fetch_fn

    def fetch_task(self, task_id: str) -> dict[str, Any]:
        raw = self.fetch_fn(task_id)
        result = raw.get("result", raw) if isinstance(raw, Mapping) else {}
        items_raw = result.get("items") or []
        items: list[dict[str, Any]] = []
        for entry in items_raw:
            status = str(entry.get("status", STATUS_PENDING)).lower()
            errors = []
            for err in entry.get("errors") or []:
                errors.append({
                    "field": err.get("field"),
                    "attribute_id": err.get("attribute_id"),
                    "message": err.get("message") or err.get("text") or "",
                    "mapped_code": map_item_error(
                        str(err.get("message") or err.get("text") or "")
                    ).value,
                })
            items.append({
                "offer_id": entry.get("offer_id"),
                "status": status,
                "errors": errors,
            })
        return {
            "dry_run": True,  # 状态查询响应统一携带 dry_run 标记（架构 §6.5）
            "task_id": task_id,
            "items": items,
        }

    def summarize(self, tracked: list[dict[str, Any]]) -> dict[str, Any]:
        """多任务结果汇总：按状态计数 + 失败项归因。"""
        counts = {STATUS_PENDING: 0, STATUS_IMPORTED: 0, STATUS_FAILED: 0, STATUS_SKIPPED: 0}
        failures: list[dict[str, Any]] = []
        for task in tracked:
            for item in task["items"]:
                status = item["status"] if item["status"] in counts else STATUS_PENDING
                counts[status] += 1
                if item["errors"]:
                    failures.append({
                        "task_id": task["task_id"],
                        "offer_id": item["offer_id"],
                        "errors": item["errors"],
                    })
        return {
            "dry_run": True,
            "totals": counts,
            "failures": failures,
        }

    def save_summary(self, summary: Mapping[str, Any], path: str | Path) -> None:
        """结果汇总持久化（JSON）。"""
        Path(path).write_text(
            json.dumps(dict(summary), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
