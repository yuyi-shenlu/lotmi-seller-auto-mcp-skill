"""SQLite 存储：确认状态与审计同库，保证原子事务。

标准库 sqlite3 即可满足一期单进程需求；busy_timeout + 单条原子 UPDATE 支持并发连接测试。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS confirmation_records (
    token_hash        TEXT PRIMARY KEY,
    canonical_digest  TEXT NOT NULL,
    canonical_payload TEXT NOT NULL,
    op                TEXT NOT NULL,
    target            TEXT NOT NULL,
    actor             TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('prepared','consumed','revoked','expired')),
    expires_at        TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    confirmed_by      TEXT,
    confirmed_at      TEXT,
    request_id        TEXT
);
CREATE INDEX IF NOT EXISTS idx_confirmation_status ON confirmation_records(status, expires_at);

CREATE TABLE IF NOT EXISTS audit_logs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    who       TEXT NOT NULL,
    what      TEXT NOT NULL,
    when_at   TEXT NOT NULL,
    target    TEXT NOT NULL,
    before    TEXT,
    after     TEXT,
    token_id  TEXT NOT NULL,
    result    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_token ON audit_logs(token_id);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # 使用默认 rollback journal；busy_timeout 足以支撑一期与并发单测。
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def init_db(db_path: str | Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
    finally:
        conn.close()
