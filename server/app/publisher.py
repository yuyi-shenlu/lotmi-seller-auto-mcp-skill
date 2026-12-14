"""发布 worker：取请求 → 预检 → 写 → 轮询结果 → 回写；写请求不自动重试。

成功 / 失败 / 异常三条路径都必须写 DONE 标记——否则 publish_request 一直处于待处理，
worker 会无限重试同一件（历史踩坑）。

崩溃窗口保护（M1）：发写请求**之前**先把「写意图」落盘（state=submitting）；
重启或下一轮取到「有写意图但没有 task_id、也没有结果」的草稿时**绝不自动重发**，
而是转成页面可见的「结果未知，需人工复核」；已持久化 task_id 的只续轮询、绝不重发。

运行时驱动 ingest（H1 / 架构 v1.2.1）：常驻循环每轮先 `scan_inbox` 再 `process_pending`，
不新增第三个 systemd 单元/timer/cron。
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Mapping

from . import ingest, payload, preflight
from .config import Settings
from .ingest import IngestResult
from .lotmi_client import LotmiApiError, LotmiClient, LotmiError, LotmiTransportError
from .payload import PayloadError
from .preflight import ImageProbe, PreflightError
from .store import Store

logger = logging.getLogger("lotmi.publisher")

STATE_PREFLIGHT_BLOCKED = "preflight_blocked"
# 写意图已落盘、写请求尚未返回 task_id —— 一旦出现就绝不允许自动重发
STATE_SUBMITTING = "submitting"
STATE_SUBMITTED = "submitted"
STATE_IMPORTED = "imported"
STATE_FAILED = "failed"
STATE_ERROR = "error"
STATE_DRY_RUN = "dry_run"
# 写请求可能已发出但没有 task_id：结果未知，必须人工复核
STATE_UNKNOWN = "unknown"
# 人工显式确认后重新发布的审计留痕
STATE_MANUAL_RECOVERY = "manual_recovery"

WRITE_PATH = "/v3/product/import"
# 「写已发出但结果未决」的状态集合：命中即禁止自动重发写请求
OPEN_STATES = (STATE_SUBMITTING, STATE_SUBMITTED)

TERMINAL_ITEM_STATUSES = frozenset({"imported", "failed", "skipped"})
IMPORTED = "imported"

UNKNOWN_SUMMARY = (
    "结果未知，需人工复核：写请求可能已发出但未取得 task_id，系统不会自动重发。"
    "请到 Lotmi 后台核对是否已创建商品；确认无重复后可在卡片上点「人工确认重新发布」。"
)


class PollTimeout(RuntimeError):
    """轮询超时：结果未知，不得当作成功。"""

    def __init__(self, message: str, task_id: int) -> None:
        super().__init__(message)
        self.task_id = task_id


def _done_marker(original_request: str) -> str:
    text = str(original_request or "").strip()
    return text if text.startswith("DONE") else f"DONE {text}".strip()


def _item_results(info: Mapping[str, Any]) -> list[dict[str, Any]]:
    result = info.get("result") if isinstance(info, Mapping) else None
    items = (result or {}).get("items") or []
    normalized: list[dict[str, Any]] = []
    for entry in items:
        if not isinstance(entry, Mapping):
            continue
        normalized.append(
            {
                "offer_id": entry.get("offer_id"),
                "product_id": entry.get("product_id"),
                "status": str(entry.get("status") or ""),
                "errors": [dict(err) for err in entry.get("errors") or [] if isinstance(err, Mapping)],
            }
        )
    return normalized


def _first_error(items: list[dict[str, Any]]) -> tuple[str, str]:
    """官方错误码在 errors[].code，不在 message——优先取 code。"""
    for item in items:
        for err in item.get("errors") or []:
            code = str(err.get("code") or "").strip()
            message = str(
                err.get("description") or err.get("message") or err.get("state") or ""
            ).strip()
            if code or message:
                return code or "item_error", message
    return "", ""


class Publisher:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        client: LotmiClient,
        image_probe: ImageProbe | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.client = client
        self.image_probe = image_probe

    # ---- 单件处理 ----
    def process_draft(self, draft: Mapping[str, Any]) -> dict[str, Any]:
        draft_id = int(draft["id"])
        original_request = str(draft.get("publish_request") or "")

        # 崩溃/重启恢复：上一轮已落「写意图」或已拿到 task_id 但没收口 —— 绝不自动重发写请求
        open_run = self.store.latest_run_in_states(draft_id, OPEN_STATES)
        if open_run is not None:
            if int(open_run.get("task_id") or 0) > 0:
                logger.warning("草稿 %s 已有 task_id，仅续轮询，不重发写请求", draft_id)
                return self._resume_poll(draft_id, original_request, open_run)
            logger.warning("草稿 %s 存在未决写意图且无 task_id，转人工复核，不重发写请求", draft_id)
            return self._mark_unknown(draft_id, int(open_run["id"]), original_request)

        run_id = self.store.create_run(
            draft_id=draft_id, state=STATE_PREFLIGHT_BLOCKED, request_body=None
        )
        try:
            return self._run(draft, draft_id, original_request, run_id)
        except PayloadError as exc:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_PREFLIGHT_BLOCKED,
                error_code="payload_invalid",
                error_message="; ".join(exc.problems),
                error_details={"problems": exc.problems},
                summary="预检拦截：" + "; ".join(exc.problems),
                status="CONFIRMED",
            )
        except LotmiApiError as exc:
            # 写被上游拒绝：rpcStatus 全量保留，失败可定位
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_FAILED if exc.path == WRITE_PATH else STATE_ERROR,
                error_code=str(exc.rpc_code if exc.rpc_code is not None else exc.status),
                error_message=str((exc.rpc_status or {}).get("message") or exc.raw_text[:500]),
                error_details=exc.as_dict(),
                summary=f"上游拒绝（HTTP {exc.status}）：{exc}",
                status="CONFIRMED",
            )
        except LotmiTransportError as exc:
            if exc.path == WRITE_PATH:
                # 写请求可能已发出但响应丢失：结果未知，不得当普通错误放回可重发状态
                return self._mark_unknown(
                    draft_id, run_id, original_request, reason=f"写请求传输失败：{exc}"
                )
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code="transport_error",
                error_message=str(exc),
                error_details=exc.as_dict(),
                summary=f"传输失败（结果未知，请到 Lotmi 后台核对）：{exc}",
                status="CONFIRMED",
            )
        except PollTimeout as exc:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code="poll_timeout",
                error_message=str(exc),
                error_details={"task_id": exc.task_id},
                summary=(
                    f"轮询超时（结果未知）：{exc}；可在卡片上点「重新查询」只续轮询，不重发写请求"
                ),
                status="SUBMITTED",
            )
        except Exception as exc:  # noqa: BLE001 - 兜底也要写 DONE，否则无限重试
            logger.exception("发布草稿 %s 时出现未预期异常", draft_id)
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code=type(exc).__name__,
                error_message=str(exc),
                error_details={"exception": type(exc).__name__},
                summary=f"未预期异常：{type(exc).__name__}: {exc}",
                status="CONFIRMED",
            )

    def _run(
        self,
        draft: Mapping[str, Any],
        draft_id: int,
        original_request: str,
        run_id: int,
    ) -> dict[str, Any]:
        draft_with_images = dict(draft)
        draft_with_images["images"] = self.store.list_images(draft_id)

        currency = preflight.resolve_account_currency(self.client)
        item = payload.build_import_item(draft_with_images, currency_code=currency)
        body = payload.build_request_body([item])
        self.store.update_run(run_id, request_body=body)

        issues = preflight.run_preflight(
            item=item,
            client=self.client,
            store=self.store,
            image_probe=self.image_probe,
            publish_mode=self.settings.publish_mode,
        )
        blocking = preflight.blocking_issues(issues)
        if blocking:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_PREFLIGHT_BLOCKED,
                error_code=blocking[0].code,
                error_message=blocking[0].message,
                error_details=[issue.as_dict() for issue in issues],
                summary="预检拦截：" + "；".join(i.message for i in blocking),
                status="CONFIRMED",
            )

        if not self.settings.is_real:
            # dry_run：预检 + 打印将要发送的 body，零真实写
            print(json.dumps(body, ensure_ascii=False, indent=2))
            warnings = [issue.as_dict() for issue in issues if not issue.blocking]
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_DRY_RUN,
                error_details=warnings,
                summary="dry_run：预检通过，未发送写请求（write_calls=0）",
                status="CONFIRMED",
            )

        self.store.set_status(draft_id, "SUBMITTED")
        # 写意图必须在发写请求之前落盘：崩溃/重启后据此拒绝自动重发（M1）
        self.store.update_run(run_id, state=STATE_SUBMITTING, request_body=body)
        response = self.client.import_products([item])
        task_id = int(((response or {}).get("result") or {}).get("task_id") or 0)
        if task_id <= 0:
            # 请求已发出但拿不到 task_id：结果未知，绝不能当普通失败放回可重发状态
            return self._mark_unknown(
                draft_id,
                run_id,
                original_request,
                reason="写请求已发出但响应未包含 result.task_id",
            )
        # task_id 一落盘，重启后只续轮询、不重发
        self.store.update_run(
            run_id, state=STATE_SUBMITTED, task_id=task_id, response_body=response
        )

        info = self._poll(task_id)
        items = _item_results(info)
        self.store.update_run(run_id, response_body=info, items_result=items)
        error_code, error_message = _first_error(items)
        statuses = {item_entry["status"] for item_entry in items}
        if statuses == {IMPORTED} and not error_code:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_IMPORTED,
                summary=f"发布成功 task_id={task_id}",
                status="PUBLISHED",
                items_result=items,
            )
        return self._finish(
            draft_id,
            run_id,
            original_request,
            state=STATE_FAILED,
            error_code=error_code or "item_not_imported",
            error_message=error_message or f"逐项状态：{sorted(statuses)}",
            error_details=items,
            summary=f"导入失败 task_id={task_id} code={error_code or 'item_not_imported'}",
            status="CONFIRMED",
            items_result=items,
        )

    def _poll(self, task_id: int) -> Mapping[str, Any]:
        for _ in range(self.settings.poll_max_attempts):
            info = self.client.import_info(task_id)
            items = _item_results(info)
            statuses = {entry["status"] for entry in items}
            if items and statuses <= TERMINAL_ITEM_STATUSES:
                return info
            time.sleep(self.settings.poll_interval_seconds)
        raise PollTimeout(f"task_id={task_id} 在 {self.settings.poll_max_attempts} 次轮询后仍无终态", task_id)

    # ---- 崩溃/重启恢复（绝不重发写请求） ----
    def _mark_unknown(
        self,
        draft_id: int,
        run_id: int,
        original_request: str,
        *,
        task_id: int = 0,
        reason: str = "",
    ) -> dict[str, Any]:
        """写意图已落盘但没有 task_id、也没有结果：转「结果未知，需人工复核」。

        写 DONE 标记保证不会自动重发；状态置 SUBMITTED 让页面可见并提供人工恢复入口。
        """
        summary = UNKNOWN_SUMMARY + (f" 原因：{reason}" if reason else "")
        # DONE 先落盘：任何一步崩溃都不会让草稿回到「待处理」而被重新发写请求
        self.store.set_publish_request(draft_id, _done_marker(original_request))
        self.store.update_run(
            run_id,
            state=STATE_UNKNOWN,
            error_code="write_outcome_unknown",
            error_message=reason or "写意图已落盘但未取得 task_id",
            error_details={"task_id": int(task_id), "reason": reason},
        )
        self.store.set_status(draft_id, "SUBMITTED")
        self.store.set_publish_result(draft_id, summary)
        logger.warning("草稿 %s 结果未知，需人工复核：%s", draft_id, reason or "无 task_id")
        return {
            "draft_id": draft_id,
            "run_id": run_id,
            "state": STATE_UNKNOWN,
            "summary": summary,
            "error_code": "write_outcome_unknown",
        }

    def _resume_poll(
        self, draft_id: int, original_request: str, run: Mapping[str, Any]
    ) -> dict[str, Any]:
        """已持久化 task_id：只续轮询，绝不重发写请求。"""
        run_id = int(run["id"])
        task_id = int(run.get("task_id") or 0)
        try:
            info = self._poll(task_id)
        except PollTimeout as exc:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code="poll_timeout",
                error_message=str(exc),
                error_details={"task_id": task_id},
                summary=(
                    f"轮询超时（结果未知）：{exc}；可点「重新查询」只续轮询，不重发写请求"
                ),
                status="SUBMITTED",
            )
        except LotmiError as exc:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code=type(exc).__name__,
                error_message=str(exc),
                error_details={"task_id": task_id, "error": type(exc).__name__},
                summary=f"续轮询失败（未重发写请求，可稍后重新查询）：{exc}",
                status="SUBMITTED",
            )
        except Exception as exc:  # noqa: BLE001 - 兜底也要写 DONE
            logger.exception("草稿 %s 续轮询出现未预期异常", draft_id)
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_ERROR,
                error_code=type(exc).__name__,
                error_message=str(exc),
                error_details={"task_id": task_id, "exception": type(exc).__name__},
                summary=f"续轮询未预期异常（未重发写请求）：{type(exc).__name__}: {exc}",
                status="SUBMITTED",
            )
        items = _item_results(info)
        self.store.update_run(run_id, response_body=info, items_result=items)
        error_code, error_message = _first_error(items)
        statuses = {entry["status"] for entry in items}
        if statuses == {IMPORTED} and not error_code:
            return self._finish(
                draft_id,
                run_id,
                original_request,
                state=STATE_IMPORTED,
                summary=f"发布成功 task_id={task_id}",
                status="PUBLISHED",
                items_result=items,
            )
        return self._finish(
            draft_id,
            run_id,
            original_request,
            state=STATE_FAILED,
            error_code=error_code or "item_not_imported",
            error_message=error_message or f"逐项状态：{sorted(statuses)}",
            error_details=items,
            summary=f"导入失败 task_id={task_id} code={error_code or 'item_not_imported'}",
            status="CONFIRMED",
            items_result=items,
        )

    def requery(self, draft_id: int) -> dict[str, Any]:
        """人工「重新查询」：只轮询已持久化的 task_id，绝不重发写请求（M2）。"""
        draft = self.store.get_draft(int(draft_id))
        if draft is None:
            raise ValueError("草稿不存在")
        run = self.store.latest_run_with_task_id(int(draft_id))
        task_id = int((run or {}).get("task_id") or 0)
        if run is None or task_id <= 0:
            raise ValueError("没有已持久化的 task_id，无法重新查询（不会重发写请求）")
        original_request = str(draft.get("publish_request") or "")
        return self._resume_poll(int(draft_id), original_request, run)

    def recover(self, draft_id: int, reason: str) -> dict[str, Any]:
        """无 task_id 的结果未知草稿：人工显式确认后重新走发布（写审计留痕，M2）。"""
        text = str(reason or "").strip()
        if not text:
            raise ValueError("必须填写重新发布理由（写入审计记录）")
        draft = self.store.get_draft(int(draft_id))
        if draft is None:
            raise ValueError("草稿不存在")
        if self.store.latest_run_with_task_id(int(draft_id)) is not None:
            raise ValueError("已有 task_id，请用「重新查询」续轮询，不要重新发布")
        # 先把上一轮未决的写意图收口成 unknown，否则下一轮会被当成「崩溃窗口」再次拦下
        open_run = self.store.latest_run_in_states(int(draft_id), OPEN_STATES)
        if open_run is not None:
            self.store.update_run(
                int(open_run["id"]),
                state=STATE_UNKNOWN,
                error_code="superseded_by_manual_recovery",
                error_message=text,
                error_details={"reason": text, "actor": "human"},
            )
        audit_run_id = self.store.create_run(
            draft_id=int(draft_id),
            state=STATE_MANUAL_RECOVERY,
            request_body=None,
        )
        self.store.update_run(
            audit_run_id,
            error_code="manual_recovery",
            error_message=text,
            error_details={"reason": text, "actor": "human"},
        )
        marker = f"REQUESTED {time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime())}"
        self.store.set_status(int(draft_id), "CONFIRMED")
        self.store.set_publish_request(int(draft_id), marker)
        self.store.set_publish_result(int(draft_id), f"人工确认重新发布：{text}")
        logger.warning("草稿 %s 人工确认重新发布：%s", draft_id, text)
        return {
            "draft_id": int(draft_id),
            "run_id": audit_run_id,
            "state": STATE_MANUAL_RECOVERY,
            "publish_request": marker,
            "reason": text,
        }

    def _finish(
        self,
        draft_id: int,
        run_id: int,
        original_request: str,
        *,
        state: str,
        summary: str,
        status: str,
        error_code: str | None = None,
        error_message: str | None = None,
        error_details: Any = None,
        items_result: Any = None,
    ) -> dict[str, Any]:
        fields: dict[str, Any] = {"state": state}
        if error_code is not None:
            fields["error_code"] = error_code
        if error_message is not None:
            fields["error_message"] = error_message
        if error_details is not None:
            fields["error_details"] = error_details
        if items_result is not None:
            fields["items_result"] = items_result
        # DONE 标记必须先落：任何一步崩溃后都不会被当成「待处理」重新发写请求（M1）。
        # 若在写 DONE 之后崩溃，运行记录仍是未收口状态，由 process_pending 的崩溃恢复扫描接住。
        self.store.set_publish_request(draft_id, _done_marker(original_request))
        self.store.update_run(run_id, **fields)
        self.store.set_status(draft_id, status)
        self.store.set_publish_result(draft_id, summary)
        logger.info("草稿 %s 发布结束 state=%s %s", draft_id, state, summary)
        return {
            "draft_id": draft_id,
            "run_id": run_id,
            "state": state,
            "summary": summary,
            "error_code": error_code,
        }

    # ---- 常驻循环 ----
    def process_pending(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        seen: set[int] = set()
        for draft in self.store.list_pending_requests():
            seen.add(int(draft["id"]))
            results.append(self.process_draft(draft))
        # 崩溃恢复扫描：即使 DONE 已落盘，只要还有未收口的写意图/轮询，也绝不重发写请求
        for draft in self.store.list_drafts_with_open_runs(OPEN_STATES):
            if int(draft["id"]) in seen:
                continue
            results.append(self.process_draft(draft))
        return results

    def scan_inbox(self) -> list[IngestResult]:
        """扫描 inbox（架构 v1.2.1：ingest 由 publisher 循环驱动，不新增第三个单元）。"""
        try:
            return ingest.scan_inbox(self.settings, self.store)
        except Exception:  # noqa: BLE001 - 扫描整体失败也不能让循环退出
            logger.exception("inbox 扫描出错")
            return []

    def run_once(self) -> dict[str, Any]:
        """单轮：先 `scan_inbox` 再 `process_pending`（H1 运行时触发点）。"""
        ingest_results = self.scan_inbox()
        publish_results = self.process_pending()
        return {"ingest": ingest_results, "publish": publish_results}

    def run_forever(self) -> None:
        while True:
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - 循环自身不能因单次异常退出
                logger.exception("发布轮询出错")
            time.sleep(self.settings.worker_interval_seconds)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    settings = Settings.from_env()
    store = Store(settings.db_path)
    store.init_schema()
    client = LotmiClient(settings)
    logger.info("publisher 启动 publish_mode=%s", settings.publish_mode)
    Publisher(settings, store, client).run_forever()


if __name__ == "__main__":
    main()
