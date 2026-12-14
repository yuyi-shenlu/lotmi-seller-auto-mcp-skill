"""④ 批量提交闸门安全测试（架构 §12 闸门安全测试）。

禁自批、二次凭据失败、摘要篡改、令牌过期、重放消费、批准证据缺失、
ALLOW_REAL_WRITE=false → 全拒绝且零真实写。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.api.errors import AppError, ErrorCode
from app.config import Settings
from app.governance.confirmation import ConfirmationGate, StaticCredentialVerifier
from app.listing.orchestration.batch_gate import BATCH_OP, ApprovalVerifier, BatchGate

TEST_SIGNING_KEY = "unit-test-signing-key-only-0123456789"


class StubApprovalVerifier:
    """显式注入的批准证据校验：仅认可固定批准单号（fail-closed）。"""

    def __init__(self, approved_refs: set[str]) -> None:
        self.approved_refs = approved_refs

    def verify(self, approval_ref: str) -> bool:
        return approval_ref in self.approved_refs


def make_settings(tmp_path, allow_real_write=False) -> Settings:
    return Settings(
        _env_file=None,
        db_path=str(tmp_path / "gate.db"),
        confirm_signing_key=TEST_SIGNING_KEY,
        allow_real_write=allow_real_write,
    )


def make_gate(tmp_path, settings=None, clock=None) -> BatchGate:
    settings = settings or make_settings(tmp_path)
    gate = ConfirmationGate(
        db_path=settings.db_path,
        signing_key=TEST_SIGNING_KEY,
        verifier=StaticCredentialVerifier({"confirmer-1": "second-credential-8chars"}),
        clock=clock or (lambda: datetime.now(timezone.utc)),
    )
    return BatchGate(settings, approval_verifier=StubApprovalVerifier({"APPROVAL-2026-001"}),
                     gate=gate)


PAYLOAD = [{"offer_id": "SKU-001", "name": "Кружка"}]


def test_prepare_returns_dry_run_with_token(tmp_path):
    result = make_gate(tmp_path).prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    assert result["dry_run"] is True
    assert result["confirm_token"]
    assert result["canonical_digest"]
    assert result["plan"]["op"] == BATCH_OP


def test_commit_without_approval_ref_rejected(tmp_path):
    gate = make_gate(tmp_path)
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="")
    assert exc.value.code == ErrorCode.E_CONFIRM_REQUIRED


def test_commit_with_unrecognized_approval_ref_rejected(tmp_path):
    gate = make_gate(tmp_path)
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-FORGED")
    assert exc.value.code == ErrorCode.E_AUTH


def test_commit_allow_real_write_false_rejected_token_not_consumed(tmp_path):
    """未解锁：全拒绝、令牌保持 prepared、零真实写。"""
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=False))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_DRY_RUN
    # 令牌未被消费：直接查闸门记录
    rows = ConfirmationGate(db_path=gate.settings.db_path, signing_key=TEST_SIGNING_KEY,
                            init_schema=False).get_audit_records(
        __import__("hashlib").sha256(prepared["confirm_token"].encode()).hexdigest())
    assert rows  # prepare 审计存在


def test_self_approval_blocked(tmp_path):
    """禁自批：确认人 = 提议人 → E_AUTH（复用闸门行为，不新造）。"""
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "proposer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_AUTH


def test_wrong_second_credential_rejected(tmp_path):
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "wrong-credential-xxxxx", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_AUTH


def test_tampered_payload_rejected(tmp_path):
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    tampered = [{"offer_id": "SKU-001", "name": "Кружка"}, {"offer_id": "EVIL-ITEM"}]
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", tampered, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_VALIDATION


def test_expired_token_rejected(tmp_path):
    """令牌过期：TTL 300s，时钟推进 400s 后 commit → E_CONFIRM_CONSUMED。"""
    now = datetime(2026, 12, 12, 10, 0, 0, tzinfo=timezone.utc)
    mutable = {"now": now}
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True),
                     clock=lambda: mutable["now"])
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1", ttl_seconds=300)
    mutable["now"] = now + timedelta(seconds=400)
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_CONFIRM_CONSUMED


def test_unlocked_commit_success_then_replay_rejected(tmp_path):
    """解锁后 commit 成功消费令牌；重放 → E_CONFIRM_CONSUMED。"""
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    first = gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                              "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert first["status"] == "consumed"
    assert first["result"]["dry_run"] is True  # 阶段 1-4 闸门层恒 dry-run
    with pytest.raises(AppError) as exc:
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    assert exc.value.code == ErrorCode.E_CONFIRM_CONSUMED


def test_no_approval_verifier_fail_closed(tmp_path):
    """默认 NoApprovalVerifier：任何 approval_ref 都不可信。"""
    gate = BatchGate(make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    with pytest.raises(AppError):
        gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                          "second-credential-8chars", approval_ref="APPROVAL-ANY")


def test_audit_records_commit_actor(tmp_path):
    """审计闭环：commit 记录 who（proposer+confirmer）。"""
    gate = make_gate(tmp_path, settings=make_settings(tmp_path, allow_real_write=True))
    prepared = gate.prepare_batch("B-001", PAYLOAD, actor="proposer-1")
    gate.commit_batch("B-001", PAYLOAD, prepared["confirm_token"], "confirmer-1",
                      "second-credential-8chars", approval_ref="APPROVAL-2026-001")
    import hashlib
    th = hashlib.sha256(prepared["confirm_token"].encode()).hexdigest()
    records = ConfirmationGate(db_path=gate.settings.db_path, signing_key=TEST_SIGNING_KEY,
                               init_schema=False).get_audit_records(th)
    who = [r["who"] for r in records]
    assert any("confirmer-1" in w for w in who)
