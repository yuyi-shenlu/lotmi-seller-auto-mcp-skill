"""审计绑定：只存 token 哈希与摘要，不存可复用 token 明文。"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Mapping, Optional

from app.domains.common import to_utc_iso


class AuditLogger:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)

    def log(
        self,
        *,
        who: Mapping[str, str],
        what: str,
        target: str,
        before: Optional[Mapping[str, Any]],
        after: Optional[Mapping[str, Any]],
        token_id: str,
        result: str,
        conn: Optional[sqlite3.Connection] = None,
        when_at: Optional[str] = None,
    ) -> None:
        import json

        own_conn = conn is None
        connection = conn or sqlite3.connect(self.db_path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute(
                """
                INSERT INTO audit_logs (who, what, when_at, target, before, after, token_id, result)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    json.dumps(dict(who), ensure_ascii=False, sort_keys=True),
                    what,
                    when_at or to_utc_iso(None),
                    target,
                    json.dumps(before, ensure_ascii=False, sort_keys=True) if before is not None else None,
                    json.dumps(after, ensure_ascii=False, sort_keys=True) if after is not None else None,
                    token_id,
                    result,
                ),
            )
            if own_conn:
                connection.commit()
        finally:
            if own_conn:
                connection.close()
