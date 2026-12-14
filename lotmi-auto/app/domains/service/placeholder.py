"""客服域接口占位。一期只保留协议，不提供实现。"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Protocol

from app.api.errors import AppError, ErrorCode


class CustomerServiceProtocol(Protocol):
    def list_reviews(self, *, cursor: Optional[str] = None, limit: int = 50) -> Mapping[str, Any]: ...

    def list_questions(self, *, cursor: Optional[str] = None, limit: int = 50) -> Mapping[str, Any]: ...

    def reply(self, *, payload: Mapping[str, Any]) -> Mapping[str, Any]: ...


class CustomerServicePlaceholder:
    """客服域占位实现；任何调用均返回 E_ADAPTER_UNSUPPORTED。"""

    _MESSAGE = "客服域为一期接口占位，阶段 5 后单独立项实现"

    def list_reviews(self, *, cursor: Optional[str] = None, limit: int = 50) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, self._MESSAGE)

    def list_questions(self, *, cursor: Optional[str] = None, limit: int = 50) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, self._MESSAGE)

    def reply(self, *, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, self._MESSAGE)
