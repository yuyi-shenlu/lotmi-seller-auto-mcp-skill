"""写操作确认闸门：canonical 摘要 + HMAC-SHA256 + 原子消费。

关键顺序（架构 §6.2）：
1) 确认人身份 + 二次凭据校验；
2) canonical(op,target,payload,actor,expires_at) 摘要逐字节比对；
3) 未过期且 status=prepared；
4) 单条 SQL 原子 UPDATE，影响行数=1 才成功，否则 E_CONFIRM_CONSUMED；
5) 阶段 1-3 只返回 dry-run 结果，真实写留待阶段 5。

摘要签名密钥来自 CONFIRM_SIGNING_KEY，禁止复用 Api-Key。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Mapping, Optional, Protocol

from app.api.errors import AppError, ErrorCode
from app.config import ConfigurationError, Settings
from app.domains.common import to_utc_iso, utc_now
from app.governance.audit import AuditLogger
from app.governance.dryrun import mark_dry_run
from app.infra.db import connect, init_db


def canonical(
    op: str,
    target: str,
    payload: Mapping[str, Any],
    actor: str,
    expires_at: str,
) -> bytes:
    """确定性序列化：键排序、无空白、类型规范化，覆盖五个字段全量内容。"""
    document = {
        "op": str(op),
        "target": str(target),
        "payload": dict(payload),
        "actor": str(actor),
        "expires_at": str(expires_at),
    }
    return json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")


def canonical_digest(
    signing_key: str,
    op: str,
    target: str,
    payload: Mapping[str, Any],
    actor: str,
    expires_at: str,
) -> str:
    return hmac.new(
        signing_key.encode("utf-8"),
        canonical(op, target, payload, actor, expires_at),
        hashlib.sha256,
    ).hexdigest()


def token_hash(confirm_token: str) -> str:
    return hashlib.sha256(confirm_token.encode("utf-8")).hexdigest()


class ConfirmCredentialVerifier(Protocol):
    def verify(
        self,
        confirm_actor: str,
        confirm_credential: str,
        record: Mapping[str, Any],
    ) -> bool: ...


class StaticCredentialVerifier:
    """测试/受控环境用：按确认人映射独立二次凭据。"""

    def __init__(self, credentials: Mapping[str, str]) -> None:
        self._credentials = dict(credentials)

    def verify(self, confirm_actor: str, confirm_credential: str, record: Mapping[str, Any]) -> bool:
        expected = self._credentials.get(confirm_actor)
        return bool(expected) and hmac.compare_digest(expected, confirm_credential)


class MockCredentialVerifier:
    """Mock 演示用：要求非空二次凭据，不允许提议人自批。真实环境必须替换。"""

    def verify(self, confirm_actor: str, confirm_credential: str, record: Mapping[str, Any]) -> bool:
        return bool(confirm_actor.strip()) and len(confirm_credential.strip()) >= 8


def build_confirmation_gate(settings: Settings) -> "ConfirmationGate":
    """惰性构造闸门：仅写操作 prepare/commit 调用时才读取签名密钥。

    缺 key 时把 ConfigurationError 归一化为 E_VALIDATION，错误消息仍只含字段名。
    只读启动与只读端点不得调用本函数。
    """
    try:
        signing_key = settings.get_confirm_signing_key()
    except ConfigurationError as exc:
        raise AppError(ErrorCode.E_VALIDATION, str(exc)) from exc
    return ConfirmationGate(
        db_path=settings.db_path,
        signing_key=signing_key,
        verifier=MockCredentialVerifier(),
    )


@dataclass
class ConfirmationGate:
    db_path: str
    signing_key: str
    verifier: Optional[ConfirmCredentialVerifier] = None
    clock: Callable[[], datetime] = field(default=utc_now)
    token_generator: Callable[[], str] = field(default=lambda: secrets.token_urlsafe(32))
    request_id_generator: Callable[[], str] = field(default=lambda: secrets.token_hex(8))
    init_schema: bool = True

    def __post_init__(self) -> None:
        if self.init_schema:
            init_db(self.db_path)
        self.audit = AuditLogger(self.db_path)

    def _now_iso(self) -> str:
        return to_utc_iso(self.clock())

    def prepare(
        self,
        *,
        op: str,
        target: str,
        payload: Mapping[str, Any],
        actor: str,
        ttl_seconds: int = 300,
        dry_run: bool = True,
        request_id: Optional[str] = None,
    ) -> dict[str, Any]:
        if not str(actor).strip():
            raise AppError(ErrorCode.E_CONFIRM_REQUIRED, "缺少提议人 actor")
        if not dry_run:
            raise AppError(ErrorCode.E_DRY_RUN, "阶段 1-3 仅支持 dry-run prepare，真实写未启用")

        rid = request_id or self.request_id_generator()
        token = self.token_generator()
        th = token_hash(token)
        created_at = self._now_iso()
        expires_at = to_utc_iso(self.clock() + timedelta(seconds=ttl_seconds))
        canonical_bytes = canonical(op, target, payload, actor, expires_at)
        digest = hmac.new(self.signing_key.encode("utf-8"), canonical_bytes, hashlib.sha256).hexdigest()
        canonical_text = canonical_bytes.decode("utf-8")
        plan = {
            "op": op,
            "target": target,
            "actor": actor,
            "expires_at": expires_at,
            "summary": f"准备执行 {op} 于 {target}",
        }

        conn = connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO confirmation_records
                    (token_hash, canonical_digest, canonical_payload, op, target, actor,
                     status, expires_at, created_at, confirmed_by, confirmed_at, request_id)
                VALUES (?, ?, ?, ?, ?, ?, 'prepared', ?, ?, NULL, NULL, ?)
                """,
                (th, digest, canonical_text, str(op), str(target), str(actor), expires_at, created_at, rid),
            )
            self.audit.log(
                who={"proposer": str(actor)},
                what=f"{op} digest={digest}",
                target=str(target),
                before=None,
                after=plan,
                token_id=th,
                result="prepared",
                conn=conn,
                when_at=created_at,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        return mark_dry_run(
            {
                "plan": plan,
                "confirm_token": token,
                "canonical_digest": digest,
                "expires_at": expires_at,
                "request_id": rid,
            }
        )

    def commit(
        self,
        confirm_token: str,
        confirm_actor: str,
        confirm_credential: str,
        *,
        op: Optional[str] = None,
        target: Optional[str] = None,
        payload: Optional[Mapping[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> dict[str, Any]:
        # ① 确认人身份 + 二次凭据（先于摘要与状态校验）
        if not str(confirm_actor).strip() or not str(confirm_credential).strip():
            raise AppError(ErrorCode.E_CONFIRM_REQUIRED, "缺少确认人身份或二次凭据")
        rid = request_id or self.request_id_generator()
        th = token_hash(confirm_token)

        conn = connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM confirmation_records WHERE token_hash = ?", (th,)
            ).fetchone()
            if row is None:
                raise AppError(ErrorCode.E_CONFIRM_CONSUMED, "确认令牌不存在或已消费", request_id=rid)

            if row["actor"] == str(confirm_actor):
                raise AppError(ErrorCode.E_AUTH, "提议人不得自批", request_id=rid)

            verifier = self.verifier
            if verifier is None or not verifier.verify(confirm_actor, confirm_credential, dict(row)):
                raise AppError(ErrorCode.E_AUTH, "确认人身份或二次凭据校验失败", request_id=rid)

            # ② 摘要逐字节比对；支持传入 op/target/payload 做篡改检测
            stored_payload = json.loads(row["canonical_payload"])["payload"]
            check_op = row["op"] if op is None else str(op)
            check_target = row["target"] if target is None else str(target)
            check_payload = stored_payload if payload is None else dict(payload)
            recomputed = canonical_digest(
                self.signing_key,
                check_op,
                check_target,
                check_payload,
                row["actor"],
                row["expires_at"],
            )
            if not hmac.compare_digest(recomputed, row["canonical_digest"]):
                raise AppError(ErrorCode.E_VALIDATION, "摘要比对失败：payload/op 可能被篡改", request_id=rid)

            # ③+④ 未过期、prepared 状态下单条 SQL 原子消费
            confirmed_at = self._now_iso()
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """
                UPDATE confirmation_records
                SET status = 'consumed', confirmed_by = ?, confirmed_at = ?
                WHERE token_hash = ? AND status = 'prepared' AND expires_at > ?
                """,
                (str(confirm_actor), confirmed_at, th, confirmed_at),
            )
            if cursor.rowcount != 1:
                conn.rollback()
                raise AppError(
                    ErrorCode.E_CONFIRM_CONSUMED,
                    "确认令牌已消费、已撤销或已过期（原子消费影响行数不为 1）",
                    request_id=rid,
                )

            self.audit.log(
                who={"proposer": row["actor"], "confirmer": str(confirm_actor)},
                what=f"{check_op} digest={row['canonical_digest']}",
                target=check_target,
                before=None,
                after={"status": "consumed", "canonical_digest": row["canonical_digest"]},
                token_id=th,
                result="consumed",
                conn=conn,
                when_at=confirmed_at,
            )
            conn.commit()
        except AppError:
            # AppError 可能在事务外抛出，rollback 在无事务时安全
            conn.rollback()
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        return {
            "status": "consumed",
            "canonical_digest": row["canonical_digest"],
            "result": mark_dry_run({"message": "阶段 1-3 不执行真实写操作"}),
            "request_id": rid,
        }

    def get_audit_records(self, th: str) -> list[dict[str, Any]]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute("SELECT * FROM audit_logs WHERE token_id = ? ORDER BY id", (th,)).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()
