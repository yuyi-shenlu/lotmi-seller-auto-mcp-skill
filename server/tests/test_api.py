"""HTTP API：健康检查、草稿 CRUD、确认、发布请求、选项、静态前端。"""

from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from server.app.main import create_app
from server.tests.conftest import build_client, default_handler


def _app(settings, store, client):
    return TestClient(create_app(settings, store, client))


def _seed(store, payload, *, with_image=True, status=None, **overrides):
    data = dict(payload)
    data.update(overrides)
    draft_id, _ = store.upsert_draft(data)
    if with_image:
        store.add_image(
            draft_id=draft_id,
            filename="a.jpg",
            sha256="b" * 64,
            size_bytes=1024,
            public_url="http://127.0.0.1:8090/uploads/a.jpg",
        )
    if status:
        store.set_status(draft_id, status)
    return draft_id


def test_healthz_reports_db_and_mode(settings, store, client):
    response = _app(settings, store, client).get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["db"] is True
    assert body["lotmi_reachable"] is True
    assert body["publish_mode"] == "dry_run"


def test_healthz_survives_upstream_failure(settings, store, recorder):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"code": 13, "message": "internal"})

    client = build_client(settings, handler, recorder)
    body = _app(settings, store, client).get("/healthz").json()
    assert body["ok"] is True
    assert body["lotmi_reachable"] is False
    assert body["lotmi_error"]


def test_index_html_is_served(settings, store, client):
    response = _app(settings, store, client).get("/")
    assert response.status_code == 200
    assert "Lotmi 上品草稿箱" in response.text


def test_list_drafts_filtered_by_status(settings, store, client, draft_payload):
    _seed(store, draft_payload)
    api = _app(settings, store, client)
    assert len(api.get("/api/v1/drafts").json()) == 1
    assert len(api.get("/api/v1/drafts?status=DRAFT").json()) == 1
    assert api.get("/api/v1/drafts?status=CONFIRMED").json() == []


def test_get_draft_includes_images_and_run(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    body = _app(settings, store, client).get(f"/api/v1/drafts/{draft_id}").json()
    assert body["images"][0]["public_url"].endswith("/uploads/a.jpg")
    assert body["publish_run"] is None


def test_get_unknown_draft_404(settings, store, client):
    assert _app(settings, store, client).get("/api/v1/drafts/999").status_code == 404


def test_update_draft_editable_fields(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    response = api.post(
        f"/api/v1/drafts/{draft_id}",
        json={"name_ru": "Новое название", "depth_mm": 120, "attrs": {"9163": {"value": "女"}}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name_ru"] == "Новое название"
    assert body["depth_mm"] == 120
    assert body["attrs"]["9163"]["value"] == "女"


def test_update_ignores_non_editable_fields(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    assert api.post(f"/api/v1/drafts/{draft_id}", json={"status": "PUBLISHED"}).status_code == 400
    assert api.post(f"/api/v1/drafts/{draft_id}", json={"offer_id": "HACK"}).status_code == 400


# ---- M4：保存时合并 attrs，未渲染的可选属性不丢 ----


def test_update_merges_attrs_and_keeps_unrendered_optional(settings, store, client, draft_payload):
    payload = dict(draft_payload)
    payload["attrs"] = dict(draft_payload["attrs"])
    # ingest 带入的可选属性（前端只渲染 is_required，不会出现在提交里）
    payload["attrs"]["4191"] = {"value": "Описание из ingest", "dictionary_value_id": None}
    draft_id = _seed(store, payload)
    api = _app(settings, store, client)

    response = api.post(
        f"/api/v1/drafts/{draft_id}", json={"attrs": {"9163": {"value": "女"}}}
    )

    assert response.status_code == 200
    attrs = response.json()["attrs"]
    assert attrs["9163"]["value"] == "女"  # 提交的键覆盖
    assert attrs["4191"]["value"] == "Описание из ingest"  # 未渲染的可选属性保留
    assert attrs["31"]["value"] == "Nike"  # 未提交的其他属性保留


def test_update_can_clear_a_rendered_attr(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    response = api.post(f"/api/v1/drafts/{draft_id}", json={"attrs": {"9163": {"value": ""}}})
    assert response.json()["attrs"]["9163"]["value"] == ""


# ---- M2：结果未知时的人工恢复端点（不碰数据库） ----


def test_requery_without_task_id_returns_400(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload, status="SUBMITTED")
    store.create_run(draft_id=draft_id, state="submitting")
    response = _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/requery")
    assert response.status_code == 400
    assert "task_id" in response.json()["detail"]


def test_requery_polls_and_never_resends(settings, store, client, draft_payload, recorder):
    draft_id = _seed(store, draft_payload, status="SUBMITTED")
    run_id = store.create_run(draft_id=draft_id, state="submitted")
    store.update_run(run_id, task_id=172549793)

    response = _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/requery")

    assert response.status_code == 200
    assert response.json()["state"] == "imported"
    assert "/v3/product/import" not in recorder.paths()
    assert store.get_draft(draft_id)["status"] == "PUBLISHED"


def test_recover_requires_reason(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload, status="SUBMITTED")
    store.create_run(draft_id=draft_id, state="submitting")
    api = _app(settings, store, client)
    assert api.post(f"/api/v1/drafts/{draft_id}/recover", json={}).status_code == 400
    assert (
        api.post(f"/api/v1/drafts/{draft_id}/recover", json={"reason": "  "}).status_code
        == 400
    )


def test_recover_writes_audit_and_requeues(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload, status="SUBMITTED")
    store.create_run(draft_id=draft_id, state="submitting")
    response = _app(settings, store, client).post(
        f"/api/v1/drafts/{draft_id}/recover",
        json={"reason": "后台核对未创建商品"},
    )
    assert response.status_code == 200
    audit = store.latest_run(draft_id)
    assert audit["state"] == "manual_recovery"
    assert audit["error_message"] == "后台核对未创建商品"
    draft = store.get_draft(draft_id)
    assert draft["status"] == "CONFIRMED"
    assert not draft["publish_request"].startswith("DONE")


def test_recover_refused_when_task_id_exists(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload, status="SUBMITTED")
    run_id = store.create_run(draft_id=draft_id, state="submitted")
    store.update_run(run_id, task_id=172549793)
    response = _app(settings, store, client).post(
        f"/api/v1/drafts/{draft_id}/recover", json={"reason": "想重发"}
    )
    assert response.status_code == 400


def test_update_rejected_for_published(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    store.set_status(draft_id, "PUBLISHED")
    api = _app(settings, store, client)
    assert api.post(f"/api/v1/drafts/{draft_id}", json={"name_ru": "x"}).status_code == 400


def test_confirm_missing_returns_400_with_list(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload, depth_mm=None, with_image=False)
    response = _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/confirm")
    assert response.status_code == 400
    labels = [m["label"] for m in response.json()["missing"]]
    assert "长mm" in labels
    assert "商品图片" in labels


def test_confirm_missing_required_attribute(settings, store, client, draft_payload):
    payload = dict(draft_payload)
    payload["attrs"] = {"9163": {"value": "男", "dictionary_value_id": 1}}
    draft_id = _seed(store, payload)
    response = _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/confirm")
    assert response.status_code == 400
    labels = [m["label"] for m in response.json()["missing"]]
    assert any("服装和鞋类品牌" in label for label in labels)


def test_confirm_ok_sets_confirmed(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    response = _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/confirm")
    assert response.status_code == 200
    assert response.json()["status"] == "CONFIRMED"


def test_unconfirm_back_to_draft(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    api.post(f"/api/v1/drafts/{draft_id}/confirm")
    response = api.post(f"/api/v1/drafts/{draft_id}/unconfirm")
    assert response.status_code == 200
    assert response.json()["status"] == "DRAFT"


def test_publish_requires_confirmed(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    assert _app(settings, store, client).post(f"/api/v1/drafts/{draft_id}/publish").status_code == 400


def test_publish_sets_request_and_is_idempotent(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    api.post(f"/api/v1/drafts/{draft_id}/confirm")

    first = api.post(f"/api/v1/drafts/{draft_id}/publish").json()
    second = api.post(f"/api/v1/drafts/{draft_id}/publish").json()
    assert first["already_requested"] is False
    assert second["already_requested"] is True
    assert second["publish_request"] == first["publish_request"]
    assert store.get_draft(draft_id)["publish_request"] == first["publish_request"]


def test_publish_after_done_creates_new_request(settings, store, client, draft_payload):
    draft_id = _seed(store, draft_payload)
    api = _app(settings, store, client)
    api.post(f"/api/v1/drafts/{draft_id}/confirm")
    first = api.post(f"/api/v1/drafts/{draft_id}/publish").json()
    store.set_publish_request(draft_id, f"DONE {first['publish_request']}")
    second = api.post(f"/api/v1/drafts/{draft_id}/publish").json()
    assert second["already_requested"] is False
    # 上一轮已 DONE，必须能重新下达（时间戳秒级可能相同，但不再是 DONE 前缀）
    assert not store.get_draft(draft_id)["publish_request"].startswith("DONE")


def test_options_categories(settings, store, client):
    body = _app(settings, store, client).get("/api/v1/options/categories").json()
    assert any(item["type_id"] == 93137 for item in body["items"])


def test_options_attributes(settings, store, client):
    body = _app(
        settings, store, client
    ).get("/api/v1/options/attributes?category_id=200000933&type_id=93137").json()
    required = [item for item in body["items"] if item["is_required"]]
    assert len(required) == 5
    assert required[0]["values"]


def test_options_history(settings, store, client):
    body = _app(settings, store, client).get("/api/v1/options/history").json()
    assert body["items"] == []


def test_options_upstream_error_returns_502(settings, store, recorder):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/description-category/tree":
            return httpx.Response(400, json={"code": 3, "message": "bad"})
        return default_handler(request)

    client = build_client(settings, handler, recorder)
    response = _app(settings, store, client).get("/api/v1/options/categories")
    assert response.status_code == 502
    assert "bad" in response.json()["detail"]
