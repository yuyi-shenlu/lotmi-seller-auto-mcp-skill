"""确认闸门四类强制专项测试 + 身份/审计测试。"""

from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier

import pytest

from app.api.errors import AppError, ErrorCode
from app.governance.confirmation import ConfirmationGate, StaticCredentialVerifier, token_hash
from tests.conftest import TEST_SIGNING_KEY

PROPOSER = "proposer-1"
CONFIRMER = "confirmer-1"
CREDENTIAL = "second-factor-123456"


def make_gate(
    db_path: Path,
    *,
    clock=None,
    token_factory=None,
    init_schema: bool = True,
) -> ConfirmationGate:
    counter = token_factory or itertools.count(1)
    return ConfirmationGate(
        db_path=str(db_path / "gate.db"),
        signing_key=TEST_SIGNING_KEY,
        verifier=StaticCredentialVerifier({CONFIRMER: CREDENTIAL}),
        clock=clock or (lambda: datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)),
        token_generator=token_factory or (lambda: f"token-{next(counter)}"),
        init_schema=init_schema,
    )


def prepare(gate: ConfirmationGate, *, payload=None, op="catalog.update_stock", ttl=300) -> dict:
    return gate.prepare(
        op=op,
        target="SKU-1001",
        payload=payload if payload is not None else {"sku": "SKU-1001", "stock": 20},
        actor=PROPOSER,
        ttl_seconds=ttl,
    )


def test_1_replay_is_rejected(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    gate.commit(plan["confirm_token"], CONFIRMER, CREDENTIAL)

    with pytest.raises(AppError) as exc:
        gate.commit(plan["confirm_token"], CONFIRMER, CREDENTIAL)
    assert exc.value.code == ErrorCode.E_CONFIRM_CONSUMED


def test_2_concurrent_cross_connection_only_one_succeeds(tmp_path: Path) -> None:
    counter = itertools.count(1)
    token_factory = lambda: f"token-{next(counter)}"
    producer = make_gate(tmp_path, token_factory=token_factory)
    plan = prepare(producer)

    barrier = Barrier(2)

    def attempt() -> str:
        # 每个线程独立 gate → 独立 SQLite 连接，验证数据库级原子消费
        gate = make_gate(tmp_path, token_factory=token_factory, init_schema=False)
        barrier.wait()
        try:
            result = gate.commit(plan["confirm_token"], CONFIRMER, CREDENTIAL)
            return "ok:" + result["canonical_digest"]
        except AppError as exc:
            return "err:" + str(exc.code.value if hasattr(exc.code, "value") else exc.code)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))

    assert sum(1 for value in results if value.startswith("ok:")) == 1
    assert sum(1 for value in results if value == "err:E_CONFIRM_CONSUMED") == 1


def test_3_expired_token_is_rejected(tmp_path: Path) -> None:
    now = [datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)]
    gate = make_gate(tmp_path, clock=lambda: now[0])
    plan = prepare(gate, ttl=-1)
    now[0] = now[0] + timedelta(seconds=1)

    with pytest.raises(AppError) as exc:
        gate.commit(plan["confirm_token"], CONFIRMER, CREDENTIAL)
    assert exc.value.code == ErrorCode.E_CONFIRM_CONSUMED


def test_4_payload_and_op_tamper_are_rejected(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    token = plan["confirm_token"]

    with pytest.raises(AppError) as payload_error:
        gate.commit(
            token,
            CONFIRMER,
            CREDENTIAL,
            payload={"sku": "SKU-1001", "stock": 99999},
        )
    assert payload_error.value.code == ErrorCode.E_VALIDATION

    with pytest.raises(AppError) as op_error:
        gate.commit(token, CONFIRMER, CREDENTIAL, op="catalog.delete_product")
    assert op_error.value.code == ErrorCode.E_VALIDATION

    # 篡改失败不应消费 token，原始 payload 仍可提交
    result = gate.commit(token, CONFIRMER, CREDENTIAL)
    assert result["status"] == "consumed"


def test_missing_confirm_actor_or_credential_is_rejected(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    with pytest.raises(AppError) as missing_actor:
        gate.commit(plan["confirm_token"], "", CREDENTIAL)
    assert missing_actor.value.code == ErrorCode.E_CONFIRM_REQUIRED

    with pytest.raises(AppError) as missing_credential:
        gate.commit(plan["confirm_token"], CONFIRMER, "")
    assert missing_credential.value.code == ErrorCode.E_CONFIRM_REQUIRED


def test_proposer_self_approval_is_rejected(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    with pytest.raises(AppError) as exc:
        gate.commit(plan["confirm_token"], PROPOSER, CREDENTIAL)
    assert exc.value.code == ErrorCode.E_AUTH


def test_bad_second_credential_is_rejected(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    with pytest.raises(AppError) as exc:
        gate.commit(plan["confirm_token"], CONFIRMER, "wrong-credential")
    assert exc.value.code == ErrorCode.E_AUTH


def test_audit_binds_both_actors_to_token_hash(tmp_path: Path) -> None:
    gate = make_gate(tmp_path)
    plan = prepare(gate)
    th = token_hash(plan["confirm_token"])
    gate.commit(plan["confirm_token"], CONFIRMER, CREDENTIAL)

    records = gate.get_audit_records(th)
    assert len(records) == 2
    assert all(record["token_id"] == th for record in records)
    who_values = [record["who"] for record in records]
    assert any(PROPOSER in value for value in who_values)
    assert any(CONFIRMER in value for value in who_values)
    assert plan["canonical_digest"] in records[-1]["what"]
