"""REST 只读端点：供 Web 前端与 Skill 调用；写端点默认禁写。"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.api.errors import AppError, ErrorCode, ok_envelope
from app.governance.confirmation import ConfirmationGate, build_confirmation_gate
from app.governance.dryrun import mark_dry_run


class PrepareRequest(BaseModel):
    op: str
    target: str
    payload: dict[str, Any] = Field(default_factory=dict)
    actor: str
    ttl_seconds: int = 300


class CommitRequest(BaseModel):
    confirm_token: str
    confirm_actor: str
    confirm_credential: str


router = APIRouter(prefix="/api")


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


def _dashboard(request: Request):
    return request.app.state.dashboard_service


def _confirmation_gate(request: Request) -> ConfirmationGate:
    """写操作 prepare 首次调用时才取签名密钥并构造闸门，随后复用。"""
    gate = getattr(request.app.state, "confirmation_gate", None)
    if gate is None:
        gate = build_confirmation_gate(request.app.state.settings)
        request.app.state.confirmation_gate = gate
    return gate


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    return ok_envelope({"status": "ok", "data_mode": _dashboard(request).data_mode}, _rid(request))


@router.get("/seller-info")
def seller_info(request: Request) -> dict[str, Any]:
    return ok_envelope(_dashboard(request).get_seller_info(request_id=_rid(request)), _rid(request))


@router.get("/warehouses")
def warehouses(request: Request) -> dict[str, Any]:
    return ok_envelope(_dashboard(request).list_warehouses(request_id=_rid(request)), _rid(request))


@router.get("/products")
def products(
    request: Request,
    cursor: Optional[str] = None,
    limit: int = 50,
    status: Optional[str] = None,
) -> dict[str, Any]:
    return ok_envelope(
        _dashboard(request).list_products(cursor=cursor, limit=limit, status=status, request_id=_rid(request)),
        _rid(request),
    )


@router.get("/orders")
def orders(
    request: Request,
    cursor: Optional[str] = None,
    limit: int = 50,
    status_from: Optional[str] = None,
    status_to: Optional[str] = None,
) -> dict[str, Any]:
    return ok_envelope(
        _dashboard(request).list_orders(
            cursor=cursor,
            limit=limit,
            status_from=status_from,
            status_to=status_to,
            request_id=_rid(request),
        ),
        _rid(request),
    )


@router.get("/dashboard")
def dashboard(
    request: Request,
    cursor: Optional[str] = None,
    limit: int = 50,
    product_status: Optional[str] = None,
    status_from: Optional[str] = None,
    status_to: Optional[str] = None,
) -> dict[str, Any]:
    return ok_envelope(
        _dashboard(request).get_dashboard(
            cursor=cursor,
            limit=limit,
            product_status=product_status,
            status_from=status_from,
            status_to=status_to,
            request_id=_rid(request),
        ),
        _rid(request),
    )


@router.post("/changes/prepare")
def prepare_change(request: Request, body: PrepareRequest) -> dict[str, Any]:
    """dry-run 提议：生成确认令牌，不调用写接口。"""
    gate = _confirmation_gate(request)
    result = gate.prepare(
        op=body.op,
        target=body.target,
        payload=body.payload,
        actor=body.actor,
        ttl_seconds=body.ttl_seconds,
        request_id=_rid(request),
    )
    return ok_envelope(result, _rid(request))


@router.post("/changes/commit")
def commit_change(request: Request, body: CommitRequest) -> dict[str, Any]:
    """阶段 1-3 写端点默认禁写；确认闸门由单测覆盖。"""
    raise AppError(
        ErrorCode.E_DRY_RUN,
        "写操作默认禁用（阶段 5 前不启用）；请通过单测验证确认闸门",
        request_id=_rid(request),
    )


@router.get("/demo/suggestions")
def demo_suggestions(request: Request, limit: int = 50) -> dict[str, Any]:
    from app.agent.decision_engine import DecisionEngine

    products = _dashboard(request).list_products(limit=limit, request_id=_rid(request)).items
    suggestions = DecisionEngine().suggest_low_stock(products)
    return ok_envelope(mark_dry_run({"suggestions": [s.model_dump() for s in suggestions]}), _rid(request))
