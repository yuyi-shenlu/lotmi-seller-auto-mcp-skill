"""扫描 inbox：读草稿 JSON、移图入库、生成公网 URL、失败留痕。

只处理 rename 完成的文件（忽略 `.tmp`）——半截文件会让草稿字段静默写坏。
offer_id 唯一，重复推送按更新处理（幂等）。

运行时驱动方（架构 v1.2.1 §4/§6/§9 Step 3）：由 `lotmi-publisher` 常驻循环每轮先调用
`scan_inbox` 驱动；另提供 `python -m server.app.ingest`（部署目录内为 `python -m app.ingest`）
手动补扫入口。不新增第三个 systemd 单元/timer/cron。
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .config import Settings
from .payload import normalize_attrs
from .store import Store

logger = logging.getLogger("lotmi.ingest")

DRAFT_SUFFIX = ".draft.json"
TMP_SUFFIX = ".tmp"
ALLOWED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
DONE_DIR = "done"
FAILED_DIR = "failed"


class IngestError(RuntimeError):
    """草稿文件不可用；消息写入 ingest_log 以便定位。"""


@dataclass(frozen=True)
class IngestResult:
    file: str
    status: str
    draft_id: int | None = None
    error: str | None = None


def _normalize_candidates(raw: Any) -> list[dict[str, str]]:
    candidates: list[dict[str, str]] = []
    for entry in raw or []:
        if isinstance(entry, Mapping):
            ru = str(entry.get("ru") or entry.get("name_ru") or "").strip()
            zh = str(entry.get("zh") or entry.get("name_zh") or "").strip()
        else:
            ru, zh = str(entry or "").strip(), ""
        if ru:
            candidates.append({"ru": ru, "zh": zh})
    return candidates


def _image_names(raw: Any) -> list[str]:
    names: list[str] = []
    for entry in raw or []:
        if isinstance(entry, Mapping):
            name = str(entry.get("filename") or entry.get("local_path") or "")
        else:
            name = str(entry or "")
        name = Path(name.strip()).name
        if name:
            names.append(name)
    return names


def _to_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _draft_payload(raw: Mapping[str, Any]) -> dict[str, Any]:
    offer_id = str(raw.get("offer_id") or "").strip()
    if not offer_id:
        raise IngestError("草稿 JSON 缺少 offer_id")
    name_ru = str(raw.get("name_ru") or "").strip()
    if not name_ru:
        raise IngestError("草稿 JSON 缺少 name_ru")
    attrs_source = raw.get("attrs") if raw.get("attrs") is not None else raw.get("attributes")
    return {
        "offer_id": offer_id,
        "name_ru": name_ru,
        "name_zh": raw.get("name_zh"),
        "title_source": raw.get("title_source"),
        "title_candidates": _normalize_candidates(raw.get("title_candidates")),
        "desc_ru": raw.get("desc_ru"),
        "desc_zh": raw.get("desc_zh"),
        "category_id": _to_int(raw.get("category_id")),
        "type_id": _to_int(raw.get("type_id")),
        "attrs": normalize_attrs(attrs_source),
        "depth_mm": _to_int(raw.get("depth_mm")),
        "width_mm": _to_int(raw.get("width_mm")),
        "height_mm": _to_int(raw.get("height_mm")),
        "weight_g": _to_int(raw.get("weight_g")),
        "price": None if raw.get("price") in (None, "") else str(raw.get("price")),
        "vat": None if raw.get("vat") in (None, "") else str(raw.get("vat")),
        "currency": raw.get("currency"),
        "needs_review": [str(tag) for tag in raw.get("needs_review") or []],
        "source": raw.get("source"),
        "batch_id": raw.get("batch_id"),
    }


def _store_image(
    path: Path, settings: Settings, store: Store, draft_id: int
) -> dict[str, Any]:
    if not path.exists():
        raise IngestError(f"图片缺失：{path.name}")
    extension = path.suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise IngestError(f"图片扩展名非法（仅 JPG/PNG）：{path.name}")
    data = path.read_bytes()
    if not data:
        raise IngestError(f"图片为空文件：{path.name}")
    digest = hashlib.sha256(data).hexdigest()
    # 内容寻址文件名：同一张图重复推送不会二次落盘（服务器磁盘只剩 11G）
    target_name = f"{digest}{extension}"
    target = settings.uploads_dir / target_name
    if not target.exists():
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    public_url = f"{settings.public_base_url}/uploads/{target_name}"
    store.add_image(
        draft_id=draft_id,
        filename=path.name,
        sha256=digest,
        size_bytes=len(data),
        public_url=public_url,
    )
    return {"filename": path.name, "sha256": digest, "public_url": public_url}


def _move(path: Path, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(directory / path.name))


def _move_quietly(path: Path, directory: Path) -> None:
    """留痕时的 best-effort 移动：搬不动也不能让扫描循环中断。"""
    try:
        _move(path, directory)
    except OSError as exc:  # noqa: PERF203 - 单文件失败不得影响后续文件
        logger.warning("移动 %s 到 %s 失败：%s", path.name, directory, exc)


def ingest_file(path: Path, settings: Settings, store: Store) -> IngestResult:
    name = path.name
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IngestError(f"草稿 JSON 不可读：{exc}") from exc
    if not isinstance(raw, Mapping):
        raise IngestError("草稿 JSON 顶层必须是对象")

    payload = _draft_payload(raw)
    image_names = _image_names(raw.get("images"))
    image_paths = [settings.inbox_dir / image_name for image_name in image_names]

    existing = store.get_draft_by_offer_id(payload["offer_id"])
    draft_id, created = store.upsert_draft(payload)
    # 重推即内容变更：已确认的草稿必须重新确认，避免「改完内容直接发」
    if not created and existing is not None and existing["status"] == "CONFIRMED":
        store.set_status(draft_id, "DRAFT")
    if not created and existing is not None and existing["status"] in ("SUBMITTED", "PUBLISHED"):
        store.log_ingest(
            name,
            "warn",
            f"草稿 {payload['offer_id']} 当前状态 {existing['status']}，内容已被重新推送覆盖",
        )
    store.delete_images(draft_id)
    for image_path in image_paths:
        _store_image(image_path, settings, store, draft_id)
    return IngestResult(
        file=name,
        status="ok",
        draft_id=draft_id,
        error=None,
    )


def scan_inbox(settings: Settings, store: Store) -> list[IngestResult]:
    """扫描 inbox 并入库。

    单文件异常一律就地留痕（failed/ + ingest_log）后继续处理后续文件——
    任何一个坏草稿都不能让常驻循环退出（架构 v1.2.1 §4/§9 Step 3）。
    """
    inbox = settings.inbox_dir
    if not inbox.exists():
        return []
    results: list[IngestResult] = []
    for path in sorted(inbox.glob(f"*{DRAFT_SUFFIX}")):
        if path.name.endswith(TMP_SUFFIX) or not path.is_file():
            continue
        try:
            raw_text = path.read_text(encoding="utf-8")
            raw = json.loads(raw_text)
            image_names = _image_names(raw.get("images")) if isinstance(raw, Mapping) else []
        except (OSError, ValueError):
            image_names = []
        try:
            result = ingest_file(path, settings, store)
        except Exception as exc:  # noqa: BLE001 - 单文件失败必须继续处理后续文件
            result = IngestResult(file=path.name, status="failed", error=str(exc))
            _move_quietly(path, inbox / FAILED_DIR)
            for image_name in image_names:
                image_path = inbox / image_name
                if image_path.exists():
                    _move_quietly(image_path, inbox / FAILED_DIR)
            _log_quietly(store, path.name, "failed", result.error)
            logger.warning("草稿 %s 入库失败：%s", path.name, result.error)
            results.append(result)
            continue
        _move_quietly(path, inbox / DONE_DIR)
        for image_name in image_names:
            image_path = inbox / image_name
            if image_path.exists():
                _move_quietly(image_path, inbox / DONE_DIR)
        _log_quietly(store, path.name, "ok", None)
        results.append(result)
    return results


def _log_quietly(store: Store, file: str, status: str, error: str | None) -> None:
    try:
        store.log_ingest(file, status, error)
    except Exception:  # noqa: BLE001 - 留痕失败也不能中断扫描
        logger.exception("写入 ingest_log 失败：%s", file)


def main() -> int:
    """手动补扫入口：`python -m server.app.ingest`（部署目录内 `python -m app.ingest`）。"""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    settings = Settings.from_env()
    store = Store(settings.db_path)
    store.init_schema()
    results = scan_inbox(settings, store)
    for result in results:
        logger.info("ingest %s status=%s draft_id=%s", result.file, result.status, result.draft_id)
    failed = [result for result in results if result.status != "ok"]
    logger.info("ingest 完成：共 %s 个文件，失败 %s 个", len(results), len(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
