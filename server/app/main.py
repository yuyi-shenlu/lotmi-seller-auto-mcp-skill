"""FastAPI 应用：草稿 CRUD、确认、发布请求、选项、健康检查；托管静态前端。

应用只监听 127.0.0.1，由 nginx :8090 反代并强制 Basic Auth —— 应用本身不直接面对公网。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Mapping

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import options
from .config import ConfigurationError, Settings
from .lotmi_client import LotmiClient, LotmiError
from .payload import NAME_MAX_LEN, TYPE_ATTRIBUTE_ID, VAT_VALUES, normalize_attrs
from .publisher import Publisher
from .store import EDITABLE_FIELDS, Store

logger = logging.getLogger("lotmi.api")

NUMERIC_FIELDS = {
    "depth_mm": "长mm",
    "width_mm": "宽mm",
    "height_mm": "高mm",
    "weight_g": "重量g",
}
STATUS_LABELS = {"DRAFT": "待审核", "CONFIRMED": "已确认", "SUBMITTED": "已提交", "PUBLISHED": "已发布"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _draft_json(store: Store, draft: Mapping[str, Any]) -> dict[str, Any]:
    data = dict(draft)
    data["images"] = [
        {
            "name": row["filename"],
            "public_url": row["public_url"],
            "sha256": row["sha256"],
            "bytes": row["bytes"],
        }
        for row in store.list_images(int(draft["id"]))
    ]
    data["publish_run"] = store.latest_run(int(draft["id"]))
    return data


def _missing_fields(draft: Mapping[str, Any], store: Store, client: LotmiClient) -> list[dict[str, str]]:
    """确认前置校验：读记录值（不是隐藏输入框），返回缺项列表。"""
    missing: list[dict[str, str]] = []
    name = str(draft.get("name_ru") or "").strip()
    if not name:
        missing.append({"field": "name_ru", "label": "俄语标题"})
    elif len(name) > NAME_MAX_LEN:
        missing.append({"field": "name_ru", "label": f"俄语标题超长（{len(name)}/{NAME_MAX_LEN}）"})
    for field, label in (("category_id", "类目ID"), ("type_id", "类型ID")):
        value = draft.get(field)
        if not isinstance(value, int) or value <= 0:
            missing.append({"field": field, "label": label})
    for field, label in NUMERIC_FIELDS.items():
        value = draft.get(field)
        if not isinstance(value, int) or value <= 0:
            missing.append({"field": field, "label": label})
    price = str(draft.get("price") or "").strip()
    try:
        if not price or float(price) <= 0:
            missing.append({"field": "price", "label": "价格"})
    except ValueError:
        missing.append({"field": "price", "label": "价格"})
    if str(draft.get("vat") or "").strip() not in VAT_VALUES:
        missing.append({"field": "vat", "label": "VAT"})
    if not store.list_images(int(draft["id"])):
        missing.append({"field": "images", "label": "商品图片"})

    category_id = draft.get("category_id")
    type_id = draft.get("type_id")
    if isinstance(category_id, int) and isinstance(type_id, int) and category_id > 0 and type_id > 0:
        try:
            attributes = options.category_attributes(
                client, store, category_id=category_id, type_id=type_id
            )
        except (LotmiError, ConfigurationError) as exc:
            missing.append(
                {"field": "attributes", "label": f"无法加载类目必填属性（{exc}）"}
            )
            attributes = []
        provided = {int(key) for key in (draft.get("attrs") or {})}
        for attribute in attributes:
            if not attribute.get("is_required"):
                continue
            attr_id = int(attribute["id"])
            if attr_id in provided:
                continue
            if attr_id == TYPE_ATTRIBUTE_ID and type_id > 0:
                continue
            missing.append(
                {
                    "field": f"attrs.{attr_id}",
                    "label": f"必填属性：{attribute.get('name') or attr_id}",
                }
            )
    return missing


def create_app(
    settings: Settings | None = None,
    store: Store | None = None,
    client: LotmiClient | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    store = store or Store(settings.db_path)
    store.init_schema()
    client = client or LotmiClient(settings)

    app = FastAPI(title="Lotmi 上品发布服务", version="1.2")
    app.state.settings = settings
    app.state.store = store
    app.state.client = client

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        db_ok = store.healthcheck()
        lotmi_reachable = False
        lotmi_error: str | None = None
        try:
            client.seller_info()
            lotmi_reachable = True
        except Exception as exc:  # noqa: BLE001 - 健康检查不得因上游异常 500
            lotmi_error = f"{type(exc).__name__}: {exc}"
        return {
            "ok": db_ok,
            "db": db_ok,
            "lotmi_reachable": lotmi_reachable,
            "lotmi_error": lotmi_error,
            "publish_mode": settings.publish_mode,
        }

    @app.get("/api/v1/drafts")
    def list_drafts(status: str | None = Query(default=None)) -> list[dict[str, Any]]:
        return [_draft_json(store, draft) for draft in store.list_drafts(status)]

    @app.get("/api/v1/drafts/{draft_id}")
    def get_draft(draft_id: int) -> dict[str, Any]:
        draft = store.get_draft(draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="草稿不存在")
        return _draft_json(store, draft)

    @app.post("/api/v1/drafts/{draft_id}")
    def update_draft(draft_id: int, fields: dict[str, Any]) -> dict[str, Any]:
        draft = store.get_draft(draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="草稿不存在")
        if draft["status"] in ("SUBMITTED", "PUBLISHED"):
            raise HTTPException(status_code=400, detail="已提交/已发布的草稿不可编辑")
        updates = {key: value for key, value in fields.items() if key in EDITABLE_FIELDS}
        if not updates:
            raise HTTPException(status_code=400, detail="没有可更新的字段")
        if "attrs" in updates:
            # 合并而非整体覆盖：前端只渲染必填属性，ingest 带入的可选属性（如 4191 描述）
            # 不能因为点一次「保存修改」就消失（M4）。显式提交的键覆盖旧值。
            merged = dict(draft.get("attrs") or {})
            merged.update(normalize_attrs(updates["attrs"]))
            updates["attrs"] = merged
        store.update_draft(draft_id, updates)
        return _draft_json(store, store.get_draft(draft_id) or {})

    @app.post("/api/v1/drafts/{draft_id}/confirm")
    def confirm_draft(draft_id: int) -> dict[str, Any]:
        draft = store.get_draft(draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="草稿不存在")
        missing = _missing_fields(draft, store, client)
        if missing:
            return JSONResponse(
                status_code=400,
                content={
                    "detail": "不能确认，以下必填项缺失或为 0",
                    "missing": missing,
                },
            )
        store.set_status(draft_id, "CONFIRMED")
        return _draft_json(store, store.get_draft(draft_id) or {})

    @app.post("/api/v1/drafts/{draft_id}/unconfirm")
    def unconfirm_draft(draft_id: int) -> dict[str, Any]:
        draft = store.get_draft(draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="草稿不存在")
        if draft["status"] != "CONFIRMED":
            raise HTTPException(status_code=400, detail="只有已确认的草稿可以撤回")
        store.set_status(draft_id, "DRAFT")
        return _draft_json(store, store.get_draft(draft_id) or {})

    @app.post("/api/v1/drafts/{draft_id}/publish")
    def request_publish(draft_id: int) -> dict[str, Any]:
        draft = store.get_draft(draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="草稿不存在")
        if draft["status"] != "CONFIRMED":
            raise HTTPException(status_code=400, detail="只有已确认的草稿可以发布")
        existing = str(draft.get("publish_request") or "").strip()
        if existing and not existing.startswith("DONE"):
            # 幂等：已有未完成请求则返回同一请求，避免连点重复下达
            return {
                "draft_id": draft_id,
                "publish_request": existing,
                "already_requested": True,
            }
        value = f"REQUESTED {_now()}"
        store.set_publish_request(draft_id, value)
        store.set_publish_result(draft_id, "")
        return {"draft_id": draft_id, "publish_request": value, "already_requested": False}

    # ---- 结果未知时的人工恢复路径（不碰数据库，M2） ----
    @app.post("/api/v1/drafts/{draft_id}/requery")
    def requery_draft(draft_id: int) -> dict[str, Any]:
        """有 task_id：只续轮询 `/v1/product/import/info`，绝不重发写请求。"""
        try:
            result = Publisher(settings, store, client).requery(draft_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result

    @app.post("/api/v1/drafts/{draft_id}/recover")
    def recover_draft(draft_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """无 task_id 的结果未知草稿：人工显式确认后重新走发布（理由写入审计记录）。"""
        reason = str((body or {}).get("reason") or "").strip()
        if not reason:
            raise HTTPException(status_code=400, detail="必须填写重新发布理由（写入审计记录）")
        try:
            result = Publisher(settings, store, client).recover(draft_id, reason)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result

    @app.get("/api/v1/options/categories")
    def option_categories() -> dict[str, Any]:
        try:
            return {"items": options.category_options(client, store)}
        except (LotmiError, ConfigurationError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/options/attributes")
    def option_attributes(
        category_id: int = Query(...), type_id: int = Query(...)
    ) -> dict[str, Any]:
        try:
            return {
                "items": options.attribute_options(
                    client, store, category_id=category_id, type_id=type_id
                )
            }
        except (LotmiError, ConfigurationError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/v1/options/history")
    def option_history() -> dict[str, Any]:
        try:
            return {"items": options.history_products(client, store)}
        except (LotmiError, ConfigurationError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    if settings.static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(str(settings.static_dir / "index.html"))

    return app


def main() -> None:
    import uvicorn

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    # 只监听本机：公网入口是 nginx :8090
    uvicorn.run(create_app(), host="127.0.0.1", port=18100, log_level="info")


if __name__ == "__main__":
    main()
