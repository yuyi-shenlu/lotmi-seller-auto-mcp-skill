"""④ 批量提交编排层：批量确认闸门——直接复用 ConfirmationGate（架构 §4/§6.4）。

不新造第二套闸门：prepare/commit 全部委托既有
app/governance/confirmation.py 的 ConfirmationGate（canonical 摘要、
二次凭据、禁自批、TTL、原子消费、审计）。

升级条件编排（审查 L1）：批准证据校验通过**显式注入**的 ApprovalVerifier 完成，
禁止隐式全局状态；默认 NoApprovalVerifier fail-closed（真实写升级时注入实现）。
commit 顺序：① approval_ref 校验 ② ALLOW_REAL_WRITE 开关 ③ 闸门 commit。
"""

from __future__ import annotations

from typing import Any, Mapping, Protocol

from app.api.errors import AppError, ErrorCode
from app.config import Settings
from app.governance.confirmation import ConfirmationGate, build_confirmation_gate

BATCH_OP = "listing.batch_import"


class ApprovalVerifier(Protocol):
    """批准证据校验协议；真实实现由编排层构造时显式注入（架构 §6.4 备注）。"""

    def verify(self, approval_ref: str) -> bool: ...


class NoApprovalVerifier:
    """fail-closed 默认实现：无任何批准证据可信。阶段 1-4 使用。"""

    def verify(self, approval_ref: str) -> bool:
        return False


class BatchGate:
    def __init__(
        self,
        settings: Settings,
        approval_verifier: ApprovalVerifier | None = None,
        gate: ConfirmationGate | None = None,
    ) -> None:
        self.settings = settings
        # 显式注入（审查 L1）：未注入则 fail-closed，绝不隐式读取全局状态
        self.approval_verifier = approval_verifier or NoApprovalVerifier()
        self.gate = gate or build_confirmation_gate(settings)

    def prepare_batch(
        self,
        batch_id: str,
        payload_items: list[Mapping[str, Any]],
        *,
        actor: str,
        ttl_seconds: int = 300,
    ) -> dict[str, Any]:
        """dry-run prepare：返回 plan/confirm_token/canonical_digest/expires_at/dry_run:true。"""
        return self.gate.prepare(
            op=BATCH_OP,
            target=batch_id,
            payload={"items": [dict(i) for i in payload_items]},
            actor=actor,
            ttl_seconds=ttl_seconds,
            dry_run=True,
        )

    def commit_batch(
        self,
        batch_id: str,
        payload_items: list[Mapping[str, Any]],
        confirm_token: str,
        confirm_actor: str,
        confirm_credential: str,
        *,
        approval_ref: str,
    ) -> dict[str, Any]:
        """commit：先验批准证据与解锁开关，全部通过才消费令牌。

        任一前置不满足 → E_DRY_RUN/E_CONFIRM_*，令牌不消费、零真实 HTTP 写。
        """
        if not approval_ref or not approval_ref.strip():
            raise AppError(
                ErrorCode.E_CONFIRM_REQUIRED,
                "缺少批准证据 approval_ref，禁止消费确认令牌",
            )
        if not self.approval_verifier.verify(approval_ref.strip()):
            raise AppError(
                ErrorCode.E_AUTH,
                "批准证据校验失败（approval_ref 不被认可）",
            )
        if not self.settings.allow_real_write:
            # 未解锁：返回 dry-run 标记，不消费令牌
            raise AppError(
                ErrorCode.E_DRY_RUN,
                "ALLOW_REAL_WRITE=false，真实写未解锁；本次 commit 为 dry-run，令牌未消费",
            )
        return self.gate.commit(
            confirm_token,
            confirm_actor,
            confirm_credential,
            op=BATCH_OP,
            target=batch_id,
            payload={"items": [dict(i) for i in payload_items]},
        )
