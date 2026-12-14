"""发布 worker 状态机 + 「三条路径都写 DONE」+ 客户端契约（零真实 HTTP）。

另含返工新增用例：
- H1：运行时路径（run_once / run_forever）确实会调用 ingest；
- M1：崩溃重启后绝不重发写请求（有 task_id 只续轮询，无 task_id 转人工复核）；
- M2：结果未知时的人工恢复路径（重新查询 / 人工确认重新发布）。
"""

from __future__ import annotations

import dataclasses
import json

import httpx
import pytest

from server.app.lotmi_client import LotmiApiError, LotmiClient, LotmiTransportError
from server.app.preflight import ImageProbeResult
from server.app.publisher import (
    STATE_DRY_RUN,
    STATE_ERROR,
    STATE_FAILED,
    STATE_IMPORTED,
    STATE_MANUAL_RECOVERY,
    STATE_PREFLIGHT_BLOCKED,
    STATE_SUBMITTED,
    STATE_SUBMITTING,
    STATE_UNKNOWN,
    Publisher,
)
from server.tests.conftest import Recorder, build_client, default_handler, make_settings

REQUEST_MARK = "REQUESTED 2026-12-12T00:00:00+00:00"
IMAGE_BYTES = b"\xff\xd8\xff\xe0" + b"0" * 64


def _ok_probe(_url: str) -> ImageProbeResult:
    return ImageProbeResult(True, "ok")


def _bad_probe(_url: str) -> ImageProbeResult:
    return ImageProbeResult(False, "HTTP 403")


def _seed(store, payload, *, status="CONFIRMED", request=REQUEST_MARK, image_url=None):
    draft_id, _ = store.upsert_draft(payload)
    store.add_image(
        draft_id=draft_id,
        filename="a.jpg",
        sha256="a" * 64,
        size_bytes=1024,
        public_url=image_url or "http://93.184.216.34:8090/uploads/a.jpg",
    )
    store.set_status(draft_id, status)
    if request:
        store.set_publish_request(draft_id, request)
    return draft_id


def _publisher(settings, store, client, probe=_ok_probe):
    return Publisher(settings, store, client, image_probe=probe)


def test_dry_run_zero_write_calls(settings, store, client, draft_payload, recorder, capsys):
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert len(results) == 1
    assert results[0]["state"] == STATE_DRY_RUN
    assert client.write_calls == 0
    assert "/v3/product/import" not in recorder.paths()

    draft = store.get_draft(draft_id)
    assert draft["publish_request"].startswith("DONE ")
    assert "write_calls=0" in draft["publish_result"]
    assert draft["status"] == "CONFIRMED"

    run = store.latest_run(draft_id)
    assert run["state"] == STATE_DRY_RUN
    assert run["request_body"]["items"][0]["currency_code"] == "CNY"
    assert "Куртка мужская зимняя" in capsys.readouterr().out


def test_preflight_blocked_writes_done(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client, probe=_bad_probe).process_pending()

    assert results[0]["state"] == STATE_PREFLIGHT_BLOCKED
    assert results[0]["error_code"] == "image_unreachable"
    draft = store.get_draft(draft_id)
    assert draft["publish_request"].startswith("DONE ")
    assert draft["status"] == "CONFIRMED"
    assert client.write_calls == 0


def test_payload_invalid_writes_done(settings, store, client, draft_payload):
    payload = dict(draft_payload)
    payload["depth_mm"] = 0
    draft_id = _seed(store, payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_PREFLIGHT_BLOCKED
    assert results[0]["error_code"] == "payload_invalid"
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_real_success_sets_published(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    client = build_client(settings, default_handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_IMPORTED
    assert client.write_calls == 1
    run = store.latest_run(draft_id)
    assert run["task_id"] == 172549793
    assert run["items_result"][0]["status"] == "imported"
    draft = store.get_draft(draft_id)
    assert draft["status"] == "PUBLISHED"
    assert draft["publish_request"].startswith("DONE ")
    assert "task_id=172549793" in draft["publish_result"]
    assert recorder.body_for("/v3/product/import")["items"][0]["currency_code"] == "CNY"


def test_real_failed_item_prefers_error_code(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/product/import/info":
            return httpx.Response(
                200,
                json={
                    "result": {
                        "items": [
                            {
                                "offer_id": "OFFER-1",
                                "product_id": 0,
                                "status": "failed",
                                "errors": [
                                    {
                                        "code": "all_image_failed",
                                        "message": "техническое сообщение",
                                        "description": "所有图片下载失败",
                                        "field": "images",
                                    }
                                ],
                            }
                        ],
                        "total": 1,
                    }
                },
            )
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_FAILED
    assert results[0]["error_code"] == "all_image_failed"
    draft = store.get_draft(draft_id)
    assert draft["status"] == "CONFIRMED"
    assert draft["publish_request"].startswith("DONE ")
    assert "all_image_failed" in draft["publish_result"]


def test_write_rejected_preserves_rpc_status_and_not_retried(
    tmp_path, store, draft_payload, recorder
):
    settings = make_settings(tmp_path, publish_mode="real")
    rpc = {
        "code": 3,
        "message": "invalid argument",
        "details": [{"@type": "type.googleapis.com/x", "field": "items[0].vat"}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/product/import":
            return httpx.Response(400, json=rpc)
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_FAILED
    run = store.latest_run(draft_id)
    # 错误全量保真：rpcStatus{code,message,details} 原样保留
    assert run["error_details"]["rpc_status"] == rpc
    assert run["error_details"]["status"] == 400
    # 写请求不自动重试
    assert recorder.paths().count("/v3/product/import") == 1
    assert client.write_calls == 1
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_write_429_not_retried(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/product/import":
            return httpx.Response(429, headers={"Item-Retry-After": "1"}, json={"code": 8})
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_FAILED
    assert recorder.paths().count("/v3/product/import") == 1
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_transport_error_on_write_marks_unknown(tmp_path, store, draft_payload, recorder):
    """写请求传输失败 = 可能已发出但响应丢失：转「结果未知」，不得放回可自动重发状态。"""
    settings = make_settings(tmp_path, publish_mode="real")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/product/import":
            raise httpx.ConnectError("connection refused", request=request)
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_UNKNOWN
    assert results[0]["error_code"] == "write_outcome_unknown"
    draft = store.get_draft(draft_id)
    assert draft["publish_request"].startswith("DONE")
    assert draft["status"] == "SUBMITTED"
    assert "结果未知" in draft["publish_result"]


def test_unexpected_exception_writes_done(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    client = build_client(settings, default_handler, recorder)
    client.import_products = lambda _items: (_ for _ in ()).throw(RuntimeError("boom"))
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_ERROR
    assert results[0]["error_code"] == "RuntimeError"
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_poll_timeout_writes_done(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    settings = settings.__class__(**{**settings.__dict__, "poll_max_attempts": 2})

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/product/import/info":
            return httpx.Response(
                200,
                json={
                    "result": {
                        "items": [{"offer_id": "OFFER-1", "status": "pending", "errors": []}],
                        "total": 1,
                    }
                },
            )
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_ERROR
    assert results[0]["error_code"] == "poll_timeout"
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_done_request_is_not_reprocessed(settings, store, client, draft_payload):
    _seed(store, draft_payload, request="DONE REQUESTED t0")
    assert _publisher(settings, store, client).process_pending() == []


# ---- H1：ingest 的运行时触发点 ----


def _write_inbox_draft(settings, payload, *, name=None, image="OFFER-1.1.jpg"):
    settings.inbox_dir.mkdir(parents=True, exist_ok=True)
    data = dict(payload)
    data["images"] = [image]
    file_name = name or f"{payload['offer_id']}.draft.json"
    (settings.inbox_dir / file_name).write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    (settings.inbox_dir / image).write_bytes(IMAGE_BYTES)


def test_run_once_scans_inbox_then_publishes(settings, store, client, draft_payload):
    """H1：publisher 单轮循环先 scan_inbox，草稿真的从 inbox 进库（不是只测 scan_inbox 本身）。"""
    _write_inbox_draft(settings, draft_payload)

    out = _publisher(settings, store, client).run_once()

    assert [result.status for result in out["ingest"]] == ["ok"]
    assert out["publish"] == []
    draft = store.get_draft_by_offer_id("OFFER-1")
    assert draft is not None
    assert draft["name_ru"] == "Куртка мужская зимняя"
    assert len(store.list_images(draft["id"])) == 1


class _BreakLoop(BaseException):
    """用来跳出 run_forever 的哨兵（BaseException 不会被循环内的 except Exception 吞掉）。"""


def test_run_forever_scans_inbox(settings, store, client, draft_payload, monkeypatch):
    """H1：常驻循环本身会调用 ingest——scp 到 inbox 的草稿不会永远躺在那里。"""
    import server.app.publisher as publisher_module

    _write_inbox_draft(settings, draft_payload)

    def _stop(_seconds: float) -> None:
        raise _BreakLoop()

    monkeypatch.setattr(publisher_module.time, "sleep", _stop)
    with pytest.raises(_BreakLoop):
        _publisher(settings, store, client).run_forever()

    assert store.get_draft_by_offer_id("OFFER-1") is not None


def test_run_once_survives_inbox_failure(settings, store, client, draft_payload, monkeypatch):
    """ingest 整体出错也不能让循环退出，且不影响本轮发布处理。"""
    import server.app.publisher as publisher_module

    def _boom(_settings, _store):
        raise RuntimeError("inbox 不可读")

    monkeypatch.setattr(publisher_module.ingest, "scan_inbox", _boom)
    draft_id = _seed(store, draft_payload)

    out = _publisher(settings, store, client).run_once()

    assert out["ingest"] == []
    assert len(out["publish"]) == 1
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


# ---- M1：崩溃窗口不得重复提交 ----


class _Crash(BaseException):
    """模拟进程在写请求窗口内被杀（systemd Restart=always 会立刻拉起新一轮）。"""


def test_crash_after_write_sent_is_never_resent(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    client = build_client(settings, default_handler, recorder)
    draft_id = _seed(store, draft_payload)

    attempts: list[int] = []

    def _crash(_items):
        attempts.append(1)
        raise _Crash()

    client.import_products = _crash
    with pytest.raises(_Crash):
        _publisher(settings, store, client).process_pending()

    assert len(attempts) == 1
    run = store.latest_run(draft_id)
    assert run["state"] == STATE_SUBMITTING
    assert not run["task_id"]

    # 重启后的新一轮：绝不重发写请求
    recorder2 = Recorder()
    client2 = build_client(settings, default_handler, recorder2)
    results = _publisher(settings, store, client2).process_pending()

    assert results[0]["state"] == STATE_UNKNOWN
    assert client2.write_calls == 0
    assert "/v3/product/import" not in recorder2.paths()
    draft = store.get_draft(draft_id)
    assert draft["status"] == "SUBMITTED"
    assert draft["publish_request"].startswith("DONE")
    assert "结果未知" in draft["publish_result"]
    # 再下一轮也不会重发
    assert _publisher(settings, store, client2).process_pending() == []


def test_crash_during_poll_resumes_without_resend(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    client = build_client(settings, default_handler, recorder)
    draft_id = _seed(store, draft_payload)

    def _crash_poll(_task_id):
        raise _Crash()

    client.import_info = _crash_poll
    with pytest.raises(_Crash):
        _publisher(settings, store, client).process_pending()

    run = store.latest_run(draft_id)
    assert run["state"] == STATE_SUBMITTED
    assert run["task_id"] == 172549793

    recorder2 = Recorder()
    client2 = build_client(settings, default_handler, recorder2)
    results = _publisher(settings, store, client2).process_pending()

    assert results[0]["state"] == STATE_IMPORTED
    assert client2.write_calls == 0
    assert "/v3/product/import" not in recorder2.paths()
    assert recorder2.paths().count("/v1/product/import/info") >= 1
    assert store.get_draft(draft_id)["status"] == "PUBLISHED"


def test_write_without_task_id_marks_unknown(tmp_path, store, draft_payload, recorder):
    """写请求已发出但响应没有 result.task_id：结果未知，不得当普通失败放回可重发状态。"""
    settings = make_settings(tmp_path, publish_mode="real")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/product/import":
            return httpx.Response(200, json={"result": {}})
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    draft_id = _seed(store, draft_payload)
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_UNKNOWN
    assert client.write_calls == 1
    draft = store.get_draft(draft_id)
    assert draft["status"] == "SUBMITTED"
    assert draft["publish_request"].startswith("DONE")


def test_open_run_is_swept_even_when_request_already_marked_done(
    tmp_path, store, draft_payload, recorder
):
    """DONE 已落盘但运行记录仍未收口（崩溃在两步之间）：恢复扫描只续轮询，绝不重发。"""
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    run_id = store.create_run(draft_id=draft_id, state=STATE_SUBMITTED)
    store.update_run(run_id, task_id=172549793)

    client = build_client(settings, default_handler, recorder)
    results = _publisher(settings, store, client).process_pending()

    assert len(results) == 1
    assert results[0]["state"] == STATE_IMPORTED
    assert client.write_calls == 0
    assert "/v3/product/import" not in recorder.paths()
    assert store.get_draft(draft_id)["status"] == "PUBLISHED"


def test_open_intent_without_task_id_is_swept_to_unknown(
    tmp_path, store, draft_payload, recorder
):
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    store.create_run(draft_id=draft_id, state=STATE_SUBMITTING)

    client = build_client(settings, default_handler, recorder)
    results = _publisher(settings, store, client).process_pending()

    assert len(results) == 1
    assert results[0]["state"] == STATE_UNKNOWN
    assert client.write_calls == 0
    assert "结果未知" in store.get_draft(draft_id)["publish_result"]


# ---- M2：结果未知时的人工恢复路径 ----


def test_requery_only_polls_and_never_resends(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    run_id = store.create_run(draft_id=draft_id, state=STATE_SUBMITTED)
    store.update_run(run_id, task_id=172549793)

    client = build_client(settings, default_handler, recorder)
    result = _publisher(settings, store, client).requery(draft_id)

    assert result["state"] == STATE_IMPORTED
    assert client.write_calls == 0
    assert "/v3/product/import" not in recorder.paths()
    assert store.get_draft(draft_id)["status"] == "PUBLISHED"


def test_requery_without_task_id_is_rejected(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    store.create_run(draft_id=draft_id, state=STATE_SUBMITTING)

    client = build_client(settings, default_handler, recorder)
    with pytest.raises(ValueError):
        _publisher(settings, store, client).requery(draft_id)
    assert client.write_calls == 0


def test_recover_requires_reason_and_writes_audit(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    store.create_run(draft_id=draft_id, state=STATE_SUBMITTING)

    client = build_client(settings, default_handler, recorder)
    publisher = _publisher(settings, store, client)
    with pytest.raises(ValueError):
        publisher.recover(draft_id, "   ")

    result = publisher.recover(draft_id, "已在 Lotmi 后台核对，未创建商品")
    audit = store.latest_run(draft_id)
    assert audit["state"] == STATE_MANUAL_RECOVERY
    assert audit["error_message"] == "已在 Lotmi 后台核对，未创建商品"
    assert audit["error_details"]["actor"] == "human"
    draft = store.get_draft(draft_id)
    assert draft["status"] == "CONFIRMED"
    assert not draft["publish_request"].startswith("DONE")
    assert result["reason"] == "已在 Lotmi 后台核对，未创建商品"

    # 人工确认后才允许重新发一次写请求
    results = _publisher(settings, store, client).process_pending()
    assert len(results) == 1
    assert client.write_calls == 1


def test_recover_refused_when_task_id_exists(tmp_path, store, draft_payload, recorder):
    settings = make_settings(tmp_path, publish_mode="real")
    draft_id = _seed(store, draft_payload, status="SUBMITTED", request="DONE " + REQUEST_MARK)
    run_id = store.create_run(draft_id=draft_id, state=STATE_SUBMITTED)
    store.update_run(run_id, task_id=172549793)

    client = build_client(settings, default_handler, recorder)
    with pytest.raises(ValueError):
        _publisher(settings, store, client).recover(draft_id, "想重发")
    assert client.write_calls == 0


# ---- M3：real 模式必须阻塞回环/非公网图片基址 ----


def test_real_mode_blocks_loopback_public_base_url(tmp_path, store, draft_payload, recorder):
    settings = dataclasses.replace(
        make_settings(tmp_path, publish_mode="real"),
        public_base_url="http://127.0.0.1:8090",
    )
    client = build_client(settings, default_handler, recorder)
    draft_id = _seed(
        store, draft_payload, image_url="http://127.0.0.1:8090/uploads/a.jpg"
    )

    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_PREFLIGHT_BLOCKED
    assert results[0]["error_code"] == "image_base_not_public"
    assert client.write_calls == 0
    assert "/v3/product/import" not in recorder.paths()
    assert store.get_draft(draft_id)["publish_request"].startswith("DONE ")


def test_dry_run_only_warns_about_loopback_base_url(settings, store, client, draft_payload):
    draft_id = _seed(
        store, draft_payload, image_url="http://127.0.0.1:8090/uploads/a.jpg"
    )
    results = _publisher(settings, store, client).process_pending()

    assert results[0]["state"] == STATE_DRY_RUN
    run = store.latest_run(draft_id)
    assert any(
        issue["code"] == "image_base_not_public" and issue["blocking"] is False
        for issue in run["error_details"]
    )
    assert client.write_calls == 0


# ---- 客户端契约 ----


def test_read_429_backoff_uses_item_retry_after(settings, recorder):
    delays: list[float] = []
    state = {"hits": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/seller/info":
            state["hits"] += 1
            if state["hits"] == 1:
                return httpx.Response(
                    429, headers={"Item-Retry-After": "7"}, json={"code": 8, "message": "slow"}
                )
            return httpx.Response(200, json={"company": {"currency": "CNY"}})
        return default_handler(request)

    transport = httpx.MockTransport(handler)
    client = LotmiClient(settings, transport=transport, sleep_fn=delays.append)
    assert client.seller_info()["company"]["currency"] == "CNY"
    assert delays == [7.0]


def test_read_429_exhausts_retries_and_raises(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Item-Retry-After": "0"}, json={"code": 8})

    client = LotmiClient(
        settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _s: None
    )
    with pytest.raises(LotmiApiError) as exc:
        client.seller_info()
    assert exc.value.status == 429
    assert exc.value.retry_after == 0.0


def test_rpc_status_error_is_preserved_verbatim(settings):
    rpc = {
        "code": 3,
        "message": "invalid TaskGetStatusRequest.Id: value must be greater than 0",
        "details": [{"@type": "type.googleapis.com/google.rpc.BadRequest"}],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json=rpc)

    client = LotmiClient(
        settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _s: None
    )
    with pytest.raises(LotmiApiError) as exc:
        client.import_info(172549793)
    assert exc.value.rpc_status == rpc
    assert exc.value.rpc_code == 3
    assert exc.value.rpc_details == rpc["details"]


def test_auth_failure_text_is_preserved(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={
                "code": 16,
                "message": "Api-Key is restricted to specific IP addresses",
                "details": [],
            },
        )

    client = LotmiClient(
        settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _s: None
    )
    with pytest.raises(LotmiApiError) as exc:
        client.seller_info()
    assert "restricted to specific IP addresses" in str(exc.value)
    assert exc.value.rpc_status["code"] == 16


def test_dual_headers_are_sent(settings):
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update({k: v for k, v in request.headers.items()})
        return httpx.Response(200, json={"company": {"currency": "CNY"}})

    client = LotmiClient(
        settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _s: None
    )
    client.seller_info()
    assert seen["client-id"] == "123456"
    assert seen["api-key"] == "x" * 32


def test_transport_error_is_wrapped(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    client = LotmiClient(
        settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _s: None
    )
    with pytest.raises(LotmiTransportError):
        client.seller_info()


def test_import_info_rejects_non_positive_task_id(settings):
    client = LotmiClient(
        settings, transport=httpx.MockTransport(default_handler), sleep_fn=lambda _s: None
    )
    with pytest.raises(ValueError):
        client.import_info(0)
