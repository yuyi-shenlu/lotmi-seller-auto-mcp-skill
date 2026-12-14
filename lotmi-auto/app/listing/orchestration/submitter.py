"""④ 批量提交编排层：提交器——仅闸门解锁后调用 SellerApiClient.create_product。

未解锁时返回 dry-run 标记，零真实 HTTP 写（架构 §6.5 dry-run 约定）。
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

from app.api.client import SellerApiClient
from app.api.errors import AppError, ErrorCode
from app.governance.dryrun import mark_dry_run

# 429 → E_QUOTA_EXCEEDED，携带 Item-Retry-After（架构 §6.5）
QuotaHook = Callable[[AppError], AppError]


def map_quota_error(error: AppError) -> AppError:
    """把上游 429（E_RATE_LIMIT）转换为 E_QUOTA_EXCEEDED 并透传 Item-Retry-After。"""
    if error.code != ErrorCode.E_RATE_LIMIT:
        return error
    return AppError(
        ErrorCode.E_QUOTA_EXCEEDED,
        "提交配额/限流触发，按 Item-Retry-After 退避",
        retryable=True,
        upstream_status=error.upstream_status,
        request_id=error.request_id,
        details={"item_retry_after": error.details.get("item_retry_after")},
    )


class BatchSubmitter:
    def __init__(self, client: SellerApiClient) -> None:
        self.client = client
        self.write_calls: int = 0  # 可观测计数：真实 HTTP 写调用次数（测试断言用）

    def submit(
        self,
        payload_items: list[Mapping[str, Any]],
        *,
        unlocked: bool,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """unlocked=False 恒返回 dry-run，不触碰 client 写方法。"""
        if not unlocked:
            return mark_dry_run({
                "submitted": 0,
                "planned_items": len(payload_items),
                "message": "真实写未解锁：零真实 HTTP 写，本次提交为 dry-run 标记",
            })
        try:
            result = self.client.create_product(items=list(payload_items), request_id=request_id)
        except AppError as exc:
            raise map_quota_error(exc) from exc
        self.write_calls += 1
        result_dict = dict(result)
        task_id = result_dict.get("result", {}).get("task_id") if isinstance(
            result_dict.get("result"), Mapping
        ) else None
        return {
            "dry_run": False,
            "submitted": len(payload_items),
            "task_id": task_id,
            "raw": result_dict,
        }
