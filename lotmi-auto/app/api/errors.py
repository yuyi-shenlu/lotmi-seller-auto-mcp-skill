"""统一错误码与响应信封。

404 双语义为硬性要求：
- 404 纯文本 / 非 JSON 信封 -> E_ADAPTER_PATH（探针无效·环境异常），不重试、不切换适配器；
- 404 + JSON 且 message 命中官方鉴权错误文本 -> E_AUTH / E_IP_WHITELIST；
- 404 + JSON 其他 -> E_NOT_FOUND。

官方文档只给鉴权错误文本，未确认数字 code，鉴权判定一律以 message 文本为准。
错误体统一为 rpcStatus{code:integer,message,details}。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional

from fastapi.encoders import jsonable_encoder


class ErrorCode(str, Enum):
    E_AUTH = "E_AUTH"
    E_IP_WHITELIST = "E_IP_WHITELIST"
    E_NOT_FOUND = "E_NOT_FOUND"
    E_ADAPTER_PATH = "E_ADAPTER_PATH"
    E_RATE_LIMIT = "E_RATE_LIMIT"
    E_SERVER = "E_SERVER"
    E_NETWORK = "E_NETWORK"
    E_VALIDATION = "E_VALIDATION"
    E_CONFIRM_REQUIRED = "E_CONFIRM_REQUIRED"
    E_CONFIRM_CONSUMED = "E_CONFIRM_CONSUMED"
    E_DRY_RUN = "E_DRY_RUN"
    E_ADAPTER_UNSUPPORTED = "E_ADAPTER_UNSUPPORTED"
    # LOTMI-LISTING-001 新增（架构 §6.5）
    E_IMAGE_UPLOAD = "E_IMAGE_UPLOAD"          # 图床上传失败
    E_IMAGE_UNREACHABLE = "E_IMAGE_UNREACHABLE"  # 上游 all_image_failed/all_image_unprocessed
    E_CATEGORY_INVALID = "E_CATEGORY_INVALID"  # 类目/类型无效
    E_QUOTA_EXCEEDED = "E_QUOTA_EXCEEDED"      # 429，携带 Item-Retry-After
    E_IMPORT_FAILED = "E_IMPORT_FAILED"        # 逐项导入 failed


RETRYABLE_CODES = {
    ErrorCode.E_RATE_LIMIT,
    ErrorCode.E_SERVER,
    ErrorCode.E_NETWORK,
}

# 官方 Seller API 鉴权失败以文本表述（忽略大小写做子串匹配）
IP_WHITELIST_TEXT = "api-key is restricted to specific ip addresses"
AUTH_TEXT_MARKERS = (
    "invalid api-key",
    "api-key is deactivated",
    "api-key is missing a required role",
    IP_WHITELIST_TEXT,
)


@dataclass
class AppError(Exception):
    code: ErrorCode | str
    message: str
    retryable: bool = False
    upstream_status: Optional[int] = None
    request_id: Optional[str] = None
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__init__(self.message)

    def as_error_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value if isinstance(self.code, ErrorCode) else str(self.code),
            "message": self.message,
            "retryable": self.retryable,
            "upstream_status": self.upstream_status,
        }


def ok_envelope(data: Any, request_id: Optional[str] = None) -> dict[str, Any]:
    return {"ok": True, "data": jsonable_encoder(data), "request_id": request_id}


def error_envelope(error: AppError, request_id: Optional[str] = None) -> dict[str, Any]:
    rid = request_id or error.request_id
    envelope: dict[str, Any] = {"ok": False, "error": error.as_error_dict(), "request_id": rid}
    return envelope


def _parse_body(body: bytes | str | None) -> tuple[Optional[Any], str]:
    if body is None:
        return None, ""
    text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else body
    stripped = text.strip()
    if not stripped:
        return None, ""
    try:
        return json.loads(stripped), stripped
    except (ValueError, TypeError):
        return None, stripped


def _error_code_from_payload(payload: Mapping[str, Any]) -> tuple[Optional[int], str]:
    raw_code = payload.get("code", payload.get("error_code"))
    code: Optional[int] = None
    if isinstance(raw_code, int):
        code = raw_code
    elif isinstance(raw_code, str) and raw_code.strip().isdigit():
        code = int(raw_code.strip())
    message = ""
    for key in ("message", "error", "error_message", "msg"):
        value = payload.get(key)
        if isinstance(value, str):
            message = value
            break
        if isinstance(value, Mapping):
            nested = value.get("message") or value.get("error")
            if isinstance(nested, str):
                message = nested
                break
    return code, message


def _header_value(headers: Mapping[str, str], name: str) -> Optional[str]:
    lowered = name.lower()
    for key, value in headers.items():
        if key.lower() == lowered:
            return value
    return None


def _auth_error_kind(payload: Optional[Mapping[str, Any]], text: str) -> Optional[ErrorCode]:
    """返回鉴权子类；非鉴权返回 None。只对 JSON 信封或通用错误体取 message。"""
    message = ""
    if isinstance(payload, Mapping):
        _, message = _error_code_from_payload(payload)
    if not message:
        message = text
    lowered = message.lower()
    if IP_WHITELIST_TEXT in lowered:
        return ErrorCode.E_IP_WHITELIST
    if any(marker in lowered for marker in AUTH_TEXT_MARKERS):
        return ErrorCode.E_AUTH
    return None


def _raise_auth(kind: ErrorCode, status: int, request_id: Optional[str]) -> None:
    if kind == ErrorCode.E_IP_WHITELIST:
        raise AppError(
            kind,
            "Api-Key 受 IP 白名单限制（请检查允许网络/CIDR 配置）",
            upstream_status=status,
            request_id=request_id,
        )
    raise AppError(kind, "上游判定鉴权失败", upstream_status=status, request_id=request_id)


def normalize_response(
    status_code: int,
    body: bytes | str | None,
    *,
    headers: Optional[Mapping[str, str]] = None,
    request_id: Optional[str] = None,
) -> Any:
    """成功返回解析后的 JSON；失败按统一错误码抛出 AppError。"""
    payload, text = _parse_body(body)
    headers = headers or {}

    if 200 <= status_code < 300:
        if payload is None and text:
            # 2xx 非 JSON：视为路径异常，避免把代理页面当业务数据
            raise AppError(
                ErrorCode.E_ADAPTER_PATH,
                "上游返回非 JSON 信封，判为路径/代理异常",
                upstream_status=status_code,
                request_id=request_id,
            )
        return payload if payload is not None else {}

    # 404 双语义优先处理：纯文本永远是路径异常，不按文本猜鉴权
    if status_code == 404:
        if payload is None or not isinstance(payload, Mapping):
            raise AppError(
                ErrorCode.E_ADAPTER_PATH,
                "404 纯文本/非 JSON 信封，判为探针无效·环境异常；不得判鉴权失败或触发适配器切换",
                upstream_status=404,
                request_id=request_id,
            )
        kind = _auth_error_kind(payload, text)
        if kind is not None:
            _raise_auth(kind, 404, request_id)  # code 任意值均以 message 文本为准
        raise AppError(
            ErrorCode.E_NOT_FOUND,
            "业务记录不存在",
            upstream_status=404,
            request_id=request_id,
        )

    if status_code in (401, 403):
        kind = _auth_error_kind(payload, text)
        _raise_auth(kind or ErrorCode.E_AUTH, status_code, request_id)

    if status_code == 429:
        raise AppError(
            ErrorCode.E_RATE_LIMIT,
            "上游限流",
            retryable=True,
            upstream_status=429,
            request_id=request_id,
            details={
                "retry_after": _header_value(headers, "Retry-After"),
                "ratelimit_remaining": _header_value(headers, "Ratelimit-Remaining"),
                "item_retry_after": _header_value(headers, "Item-Retry-After"),
            },
        )

    # 其他状态码也以官方鉴权文本为准（code 取值未确认，不参与判定）
    kind = _auth_error_kind(payload, text)
    if kind is not None:
        _raise_auth(kind, status_code, request_id)

    if 500 <= status_code < 600:
        raise AppError(
            ErrorCode.E_SERVER,
            "上游服务错误",
            retryable=True,
            upstream_status=status_code,
            request_id=request_id,
        )

    if payload is None and 400 <= status_code < 500:
        raise AppError(
            ErrorCode.E_ADAPTER_PATH,
            "异常响应非 JSON 信封，判为路径/代理异常",
            upstream_status=status_code,
            request_id=request_id,
        )

    raise AppError(
        ErrorCode.E_VALIDATION,
        "请求参数或业务规则校验失败",
        upstream_status=status_code,
        request_id=request_id,
    )


def network_error(exc: BaseException, request_id: Optional[str] = None) -> AppError:
    # 不记录异常中的 URL/header，避免携带敏感信息
    return AppError(
        ErrorCode.E_NETWORK,
        "网络连接失败",
        retryable=True,
        request_id=request_id,
    )
