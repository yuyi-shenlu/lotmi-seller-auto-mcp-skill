"""inbox ingest：半截文件忽略、offer_id 幂等、失败留痕。

返工新增：单文件异常不得中断扫描（H1 运行时驱动的语义保证）与手动补扫入口。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from server.app.ingest import FAILED_DIR, DONE_DIR, scan_inbox
from server.app.store import ImageConflictError, Store
from server.tests.conftest import REPO_ROOT

IMAGE_BYTES = b"\xff\xd8\xff\xe0" + b"0" * 64


def _write_draft(settings, payload, *, name=None, images=("OFFER-1.1.jpg",)):
    settings.inbox_dir.mkdir(parents=True, exist_ok=True)
    payload = dict(payload)
    payload.setdefault("images", list(images))
    file_name = name or f"{payload['offer_id']}.draft.json"
    path = settings.inbox_dir / file_name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    for image in payload["images"]:
        (settings.inbox_dir / image).write_bytes(IMAGE_BYTES)
    return path


def test_ingest_creates_draft_and_moves_files(settings, store, draft_payload):
    _write_draft(settings, draft_payload)
    results = scan_inbox(settings, store)

    assert len(results) == 1 and results[0].status == "ok"
    draft = store.get_draft_by_offer_id("OFFER-1")
    assert draft is not None
    assert draft["name_ru"] == "Куртка мужская зимняя"
    assert draft["title_candidates"] == [{"ru": "Куртка зимняя", "zh": "冬季夹克"}]
    assert draft["status"] == "DRAFT"
    images = store.list_images(draft["id"])
    assert len(images) == 1
    assert images[0]["public_url"].startswith("http://127.0.0.1:8090/uploads/")
    assert images[0]["bytes"] == len(IMAGE_BYTES)
    assert (settings.inbox_dir / DONE_DIR / "OFFER-1.draft.json").exists()
    assert (settings.inbox_dir / DONE_DIR / "OFFER-1.1.jpg").exists()
    assert store.list_ingest_log()[0]["status"] == "ok"


def test_tmp_file_is_ignored(settings, store, draft_payload):
    path = _write_draft(settings, draft_payload)
    tmp_path = path.with_name(path.name + ".tmp")
    path.rename(tmp_path)

    assert scan_inbox(settings, store) == []
    assert store.get_draft_by_offer_id("OFFER-1") is None
    assert tmp_path.exists()


def test_duplicate_offer_id_is_update(settings, store, draft_payload):
    _write_draft(settings, draft_payload)
    scan_inbox(settings, store)
    first = store.get_draft_by_offer_id("OFFER-1")

    updated = dict(draft_payload)
    updated["name_ru"] = "Куртка обновлённая"
    _write_draft(settings, updated, name="OFFER-1.draft.json")
    scan_inbox(settings, store)

    drafts = store.list_drafts()
    assert len(drafts) == 1
    assert drafts[0]["id"] == first["id"]
    assert drafts[0]["name_ru"] == "Куртка обновлённая"
    assert len(store.list_images(first["id"])) == 1


def test_repush_resets_confirmed_to_draft(settings, store, draft_payload):
    _write_draft(settings, draft_payload)
    scan_inbox(settings, store)
    draft = store.get_draft_by_offer_id("OFFER-1")
    store.set_status(draft["id"], "CONFIRMED")

    updated = dict(draft_payload)
    updated["price"] = "3990"
    _write_draft(settings, updated)
    scan_inbox(settings, store)

    assert store.get_draft(draft["id"])["status"] == "DRAFT"


def test_invalid_json_moves_to_failed_and_logs(settings, store):
    settings.inbox_dir.mkdir(parents=True, exist_ok=True)
    bad = settings.inbox_dir / "BROKEN.draft.json"
    bad.write_text("{ not json", encoding="utf-8")

    results = scan_inbox(settings, store)
    assert results[0].status == "failed"
    assert (settings.inbox_dir / FAILED_DIR / "BROKEN.draft.json").exists()
    log = store.list_ingest_log()[0]
    assert log["status"] == "failed"
    assert "不可读" in log["error"]


def test_missing_offer_id_fails(settings, store, draft_payload):
    payload = dict(draft_payload)
    payload.pop("offer_id")
    _write_draft(settings, payload, name="X.draft.json", images=[])
    results = scan_inbox(settings, store)
    assert results[0].status == "failed"
    assert "offer_id" in results[0].error


def test_missing_image_fails_loudly(settings, store, draft_payload):
    _write_draft(settings, draft_payload)
    (settings.inbox_dir / "OFFER-1.1.jpg").unlink()
    results = scan_inbox(settings, store)
    assert results[0].status == "failed"
    assert "图片缺失" in results[0].error
    assert (settings.inbox_dir / FAILED_DIR / "OFFER-1.draft.json").exists()


def test_non_image_extension_rejected(settings, store, draft_payload):
    _write_draft(settings, draft_payload, images=("OFFER-1.1.webp",))
    results = scan_inbox(settings, store)
    assert results[0].status == "failed"
    assert "扩展名非法" in results[0].error


def test_cross_draft_image_conflict_is_loud(settings, store, draft_payload):
    _write_draft(settings, draft_payload)
    scan_inbox(settings, store)

    other = dict(draft_payload)
    other["offer_id"] = "OFFER-2"
    other["name_ru"] = "Другая куртка"
    _write_draft(settings, other, images=("OFFER-2.1.jpg",))
    (settings.inbox_dir / "OFFER-2.1.jpg").write_bytes(IMAGE_BYTES)

    results = scan_inbox(settings, store)
    assert results[0].status == "failed"
    assert "sha256" in results[0].error
    assert store.get_draft_by_offer_id("OFFER-2") is not None


def test_image_conflict_raises_from_store(store):
    draft_id, _ = store.upsert_draft({"offer_id": "A", "name_ru": "x"})
    other_id, _ = store.upsert_draft({"offer_id": "B", "name_ru": "y"})
    store.add_image(
        draft_id=draft_id, filename="a.jpg", sha256="f" * 64, size_bytes=1, public_url="http://h/a"
    )
    try:
        store.add_image(
            draft_id=other_id,
            filename="b.jpg",
            sha256="f" * 64,
            size_bytes=1,
            public_url="http://h/b",
        )
    except ImageConflictError as exc:
        assert exc.owner_draft_id == draft_id
    else:  # pragma: no cover
        raise AssertionError("应当抛出 ImageConflictError")


def test_same_draft_same_image_is_idempotent(store):
    draft_id, _ = store.upsert_draft({"offer_id": "A", "name_ru": "x"})
    first = store.add_image(
        draft_id=draft_id, filename="a.jpg", sha256="c" * 64, size_bytes=1, public_url="http://h/a"
    )
    second = store.add_image(
        draft_id=draft_id, filename="a.jpg", sha256="c" * 64, size_bytes=1, public_url="http://h/a"
    )
    assert first == second
    assert len(store.list_images(draft_id)) == 1


# ---- H1：单文件异常不得让扫描/循环退出 ----


def test_bad_file_does_not_stop_scan(settings, store, draft_payload):
    """坏草稿在前、好草稿在后：坏文件留痕后必须继续处理后续文件。"""
    settings.inbox_dir.mkdir(parents=True, exist_ok=True)
    (settings.inbox_dir / "BROKEN.draft.json").write_text("{ not json", encoding="utf-8")
    _write_draft(settings, draft_payload)

    results = scan_inbox(settings, store)

    by_file = {result.file: result.status for result in results}
    assert by_file["BROKEN.draft.json"] == "failed"
    assert by_file["OFFER-1.draft.json"] == "ok"
    assert store.get_draft_by_offer_id("OFFER-1") is not None
    assert (settings.inbox_dir / FAILED_DIR / "BROKEN.draft.json").exists()
    assert (settings.inbox_dir / DONE_DIR / "OFFER-1.draft.json").exists()


def test_unexpected_exception_in_one_file_does_not_stop_scan(
    settings, store, draft_payload, monkeypatch
):
    import server.app.ingest as ingest_module

    real = ingest_module.ingest_file

    def flaky(path, s, st):
        if path.name.startswith("BOOM"):
            raise RuntimeError("磁盘炸了")
        return real(path, s, st)

    monkeypatch.setattr(ingest_module, "ingest_file", flaky)
    settings.inbox_dir.mkdir(parents=True, exist_ok=True)
    (settings.inbox_dir / "BOOM.draft.json").write_text("{}", encoding="utf-8")
    _write_draft(settings, draft_payload)

    results = scan_inbox(settings, store)

    by_file = {result.file: result.status for result in results}
    assert by_file["BOOM.draft.json"] == "failed"
    assert by_file["OFFER-1.draft.json"] == "ok"
    assert store.get_draft_by_offer_id("OFFER-1") is not None


def test_manual_scan_entry_point_runs(tmp_path, draft_payload):
    """`python -m server.app.ingest` 手动补扫入口真的能跑（排查用）。"""
    inbox = tmp_path / "inbox"
    uploads = tmp_path / "uploads"
    inbox.mkdir(parents=True, exist_ok=True)
    payload = dict(draft_payload)
    payload["images"] = ["OFFER-1.1.jpg"]
    (inbox / "OFFER-1.draft.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    (inbox / "OFFER-1.1.jpg").write_bytes(IMAGE_BYTES)

    env = dict(os.environ)
    env["LOTMI_DB_PATH"] = str(tmp_path / "data" / "lotmi.db")
    env["LOTMI_INBOX_DIR"] = str(inbox)
    env["LOTMI_UPLOADS_DIR"] = str(uploads)
    env["LOTMI_PUBLIC_BASE_URL"] = "http://93.184.216.34:8090"
    env["PUBLISH_MODE"] = "dry_run"

    result = subprocess.run(
        [sys.executable, "-m", "server.app.ingest"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert (inbox / DONE_DIR / "OFFER-1.draft.json").exists()
