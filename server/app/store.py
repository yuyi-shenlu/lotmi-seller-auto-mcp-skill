"""SQLite（WAL）访问层：草稿 / 图片 / 发布记录 / 选项缓存 / ingest 留痕。

单文件 + WAL 是为了 1–10 件规模零运维；api 与 publisher 双进程并发写靠 busy_timeout 兜底。
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    offer_id TEXT NOT NULL UNIQUE,
    name_ru TEXT,
    name_zh TEXT,
    title_source TEXT,
    title_candidates TEXT,
    desc_ru TEXT,
    desc_zh TEXT,
    category_id INTEGER,
    type_id INTEGER,
    attrs TEXT,
    depth_mm INTEGER,
    width_mm INTEGER,
    height_mm INTEGER,
    weight_g INTEGER,
    price TEXT,
    vat TEXT,
    currency TEXT,
    status TEXT NOT NULL DEFAULT 'DRAFT',
    needs_review TEXT,
    source TEXT,
    batch_id TEXT,
    publish_request TEXT,
    publish_result TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    bytes INTEGER NOT NULL,
    public_url TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS publish_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    task_id INTEGER,
    state TEXT NOT NULL,
    request_body TEXT,
    response_body TEXT,
    error_code TEXT,
    error_message TEXT,
    error_details TEXT,
    items_result TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS option_cache (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    ttl_seconds INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file TEXT,
    status TEXT,
    error TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);
CREATE INDEX IF NOT EXISTS idx_images_draft ON images(draft_id);
CREATE INDEX IF NOT EXISTS idx_runs_draft ON publish_runs(draft_id);
"""

_JSON_FIELDS = ("title_candidates", "attrs", "needs_review")
# 草稿可编辑字段：确认/发布前允许人工改写的全部内容
EDITABLE_FIELDS = (
    "name_ru",
    "name_zh",
    "title_source",
    "title_candidates",
    "desc_ru",
    "desc_zh",
    "category_id",
    "type_id",
    "attrs",
    "depth_mm",
    "width_mm",
    "height_mm",
    "weight_g",
    "price",
    "vat",
    "currency",
)
_INT_FIELDS = ("category_id", "type_id", "depth_mm", "width_mm", "height_mm", "weight_g")


class ImageConflictError(RuntimeError):
    """同一 sha256 已归属另一草稿：拒绝重复入库，避免静默丢图或重复落盘。"""

    def __init__(self, sha256: str, owner_draft_id: int) -> None:
        super().__init__(f"图片 sha256={sha256} 已归属草稿 id={owner_draft_id}")
        self.sha256 = sha256
        self.owner_draft_id = owner_draft_id


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _loads(value: Any) -> Any:
    if value in (None, ""):
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


class Store:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.Lock()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def healthcheck(self) -> bool:
        try:
            with self.connect() as conn:
                conn.execute("SELECT 1 FROM drafts LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    # ---- drafts ----
    @staticmethod
    def _row_to_draft(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        for field in _JSON_FIELDS:
            data[field] = _loads(data.get(field))
        data["title_candidates"] = data.get("title_candidates") or []
        data["attrs"] = data.get("attrs") or {}
        data["needs_review"] = data.get("needs_review") or []
        return data

    def upsert_draft(self, payload: Mapping[str, Any]) -> tuple[int, bool]:
        """按 offer_id 幂等写入。返回 (draft_id, 是否新建)。"""
        offer_id = str(payload["offer_id"]).strip()
        if not offer_id:
            raise ValueError("offer_id 不能为空")
        now = _now()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id, created_at FROM drafts WHERE offer_id = ?", (offer_id,)
            ).fetchone()
            values = {
                "name_ru": payload.get("name_ru"),
                "name_zh": payload.get("name_zh"),
                "title_source": payload.get("title_source"),
                "title_candidates": _dumps(payload.get("title_candidates") or []),
                "desc_ru": payload.get("desc_ru"),
                "desc_zh": payload.get("desc_zh"),
                "category_id": payload.get("category_id"),
                "type_id": payload.get("type_id"),
                "attrs": _dumps(payload.get("attrs") or {}),
                "depth_mm": payload.get("depth_mm"),
                "width_mm": payload.get("width_mm"),
                "height_mm": payload.get("height_mm"),
                "weight_g": payload.get("weight_g"),
                "price": payload.get("price"),
                "vat": payload.get("vat"),
                "currency": payload.get("currency"),
                "needs_review": _dumps(payload.get("needs_review") or []),
                "source": payload.get("source"),
                "batch_id": payload.get("batch_id"),
            }
            if existing is None:
                cursor = conn.execute(
                    """
                    INSERT INTO drafts (offer_id, status, created_at, updated_at,
                                        {cols})
                    VALUES (?, 'DRAFT', ?, ?, {marks})
                    """.format(
                        cols=", ".join(values),
                        marks=", ".join("?" for _ in values),
                    ),
                    (offer_id, now, now, *values.values()),
                )
                return int(cursor.lastrowid), True
            draft_id = int(existing["id"])
            assignments = ", ".join(f"{col} = ?" for col in values)
            conn.execute(
                f"UPDATE drafts SET {assignments}, updated_at = ? WHERE id = ?",
                (*values.values(), now, draft_id),
            )
            return draft_id, False

    def list_drafts(self, status: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM drafts WHERE status = ? ORDER BY id DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM drafts ORDER BY id DESC").fetchall()
        return [self._row_to_draft(row) for row in rows]

    def get_draft(self, draft_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        return self._row_to_draft(row) if row else None

    def get_draft_by_offer_id(self, offer_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM drafts WHERE offer_id = ?", (offer_id,)
            ).fetchone()
        return self._row_to_draft(row) if row else None

    def update_draft(self, draft_id: int, fields: Mapping[str, Any]) -> bool:
        updates: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in EDITABLE_FIELDS:
                continue
            if key in _JSON_FIELDS:
                updates[key] = _dumps(value)
            elif key in _INT_FIELDS:
                updates[key] = None if value in (None, "") else int(value)
            else:
                updates[key] = value
        if not updates:
            return False
        assignments = ", ".join(f"{col} = ?" for col in updates)
        with self.connect() as conn:
            cursor = conn.execute(
                f"UPDATE drafts SET {assignments}, updated_at = ? WHERE id = ?",
                (*updates.values(), _now(), draft_id),
            )
            return cursor.rowcount > 0

    def set_status(self, draft_id: int, status: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE drafts SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now(), draft_id),
            )

    def set_publish_request(self, draft_id: int, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE drafts SET publish_request = ?, updated_at = ? WHERE id = ?",
                (value, _now(), draft_id),
            )

    def set_publish_result(self, draft_id: int, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE drafts SET publish_result = ?, updated_at = ? WHERE id = ?",
                (value, _now(), draft_id),
            )

    def list_pending_requests(self) -> list[dict[str, Any]]:
        """待处理发布请求：publish_request 非空且未以 DONE 开头。"""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM drafts
                WHERE publish_request IS NOT NULL
                  AND TRIM(publish_request) <> ''
                  AND publish_request NOT LIKE 'DONE%'
                ORDER BY id ASC
                """
            ).fetchall()
        return [self._row_to_draft(row) for row in rows]

    def list_drafts_with_open_runs(self, states: Sequence[str]) -> list[dict[str, Any]]:
        """存在「写意图未收口」运行记录的草稿（崩溃恢复扫描用，与 publish_request 无关）。"""
        names = [str(state) for state in states]
        if not names:
            return []
        marks = ", ".join("?" for _ in names)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM drafts
                WHERE id IN (
                    SELECT draft_id FROM publish_runs WHERE state IN ({marks})
                )
                ORDER BY id ASC
                """,
                tuple(names),
            ).fetchall()
        return [self._row_to_draft(row) for row in rows]

    # ---- images ----
    def add_image(
        self,
        *,
        draft_id: int,
        filename: str,
        sha256: str,
        size_bytes: int,
        public_url: str,
    ) -> int:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id, draft_id FROM images WHERE sha256 = ?", (sha256,)
            ).fetchone()
            if existing is not None:
                if int(existing["draft_id"]) == int(draft_id):
                    return int(existing["id"])
                raise ImageConflictError(sha256, int(existing["draft_id"]))
            cursor = conn.execute(
                """
                INSERT INTO images (draft_id, filename, sha256, bytes, public_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (draft_id, filename, sha256, size_bytes, public_url, _now()),
            )
            return int(cursor.lastrowid)

    def list_images(self, draft_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM images WHERE draft_id = ? ORDER BY id ASC", (draft_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_images(self, draft_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM images WHERE draft_id = ?", (draft_id,))

    # ---- publish_runs ----
    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        for field in ("request_body", "response_body", "error_details", "items_result"):
            data[field] = _loads(data.get(field))
        return data

    def create_run(self, *, draft_id: int, state: str, request_body: Any = None) -> int:
        now = _now()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO publish_runs (draft_id, state, request_body, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (draft_id, state, _dumps(request_body), now, now),
            )
            return int(cursor.lastrowid)

    def update_run(self, run_id: int, **fields: Any) -> None:
        allowed = {
            "task_id",
            "state",
            "request_body",
            "response_body",
            "error_code",
            "error_message",
            "error_details",
            "items_result",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        for key in ("request_body", "response_body", "error_details", "items_result"):
            if key in updates:
                updates[key] = _dumps(updates[key])
        assignments = ", ".join(f"{col} = ?" for col in updates)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE publish_runs SET {assignments}, updated_at = ? WHERE id = ?",
                (*updates.values(), _now(), run_id),
            )

    def latest_run(self, draft_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM publish_runs WHERE draft_id = ? ORDER BY id DESC LIMIT 1",
                (draft_id,),
            ).fetchone()
        return self._row_to_run(row) if row else None

    def latest_run_with_task_id(self, draft_id: int) -> dict[str, Any] | None:
        """最近一条已持久化 task_id 的运行记录（重新查询 / 禁止重新发布的判据）。"""
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM publish_runs
                WHERE draft_id = ? AND task_id IS NOT NULL AND task_id > 0
                ORDER BY id DESC LIMIT 1
                """,
                (int(draft_id),),
            ).fetchone()
        return self._row_to_run(row) if row else None

    def latest_run_in_states(
        self, draft_id: int, states: Sequence[str]
    ) -> dict[str, Any] | None:
        """最近一条处于指定状态的运行记录。

        用于崩溃/重启恢复：写意图（submitting）或已拿到 task_id 但尚未收口（submitted）
        的记录一旦存在，就绝不允许自动重发写请求。
        """
        names = [str(state) for state in states]
        if not names:
            return None
        marks = ", ".join("?" for _ in names)
        with self.connect() as conn:
            row = conn.execute(
                f"""
                SELECT * FROM publish_runs
                WHERE draft_id = ? AND state IN ({marks})
                ORDER BY id DESC LIMIT 1
                """,
                (int(draft_id), *names),
            ).fetchone()
        return self._row_to_run(row) if row else None

    # ---- option_cache ----
    def get_cache(self, key: str) -> Any | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload, fetched_at, ttl_seconds FROM option_cache WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        fetched_at = datetime.fromisoformat(row["fetched_at"])
        age = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        if age > float(row["ttl_seconds"]):
            return None
        return _loads(row["payload"])

    def set_cache(self, key: str, payload: Any, ttl_seconds: int) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO option_cache (key, payload, fetched_at, ttl_seconds)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    payload = excluded.payload,
                    fetched_at = excluded.fetched_at,
                    ttl_seconds = excluded.ttl_seconds
                """,
                (key, _dumps(payload), _now(), int(ttl_seconds)),
            )

    # ---- ingest_log ----
    def log_ingest(self, file: str, status: str, error: str | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO ingest_log (file, status, error, created_at) VALUES (?, ?, ?, ?)",
                (file, status, error, _now()),
            )

    def list_ingest_log(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ingest_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]


def attach_images(store: Store, drafts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把图片列表挂到草稿上，供 API 与 payload 构建使用。"""
    enriched: list[dict[str, Any]] = []
    for draft in drafts:
        item = dict(draft)
        item["images"] = store.list_images(int(item["id"]))
        enriched.append(item)
    return enriched
