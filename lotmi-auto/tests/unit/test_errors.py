"""错误码归一化：404 双语义与官方鉴权错误文本判定。"""

from __future__ import annotations

import json

import pytest

from app.api.errors import AppError, ErrorCode, normalize_response, ok_envelope


def test_404_plain_text_maps_to_adapter_path() -> None:
    with pytest.raises(AppError) as exc_info:
        normalize_response(404, b"404 page not found", headers={"Content-Type": "text/plain"})
    assert exc_info.value.code == ErrorCode.E_ADAPTER_PATH
    assert exc_info.value.retryable is False
    assert exc_info.value.upstream_status == 404


def test_404_plain_auth_text_still_maps_to_adapter_path() -> None:
    """铁律：404 纯文本即使含鉴权字串也只判路径异常。"""
    with pytest.raises(AppError) as exc_info:
        normalize_response(404, b"Invalid Api-Key, please check the key and try again")
    assert exc_info.value.code == ErrorCode.E_ADAPTER_PATH


def test_404_json_auth_text_maps_to_auth_regardless_of_code() -> None:
    body = json.dumps({"code": 999, "message": "Invalid Api-Key, please check the key and try again"})
    with pytest.raises(AppError) as exc_info:
        normalize_response(404, body, headers={"Content-Type": "application/json"})
    assert exc_info.value.code == ErrorCode.E_AUTH
    assert exc_info.value.retryable is False


def test_404_json_other_maps_to_not_found() -> None:
    body = b'{"code":4041,"message":"posting not found"}'
    with pytest.raises(AppError) as exc_info:
        normalize_response(404, body, headers={"Content-Type": "application/json"})
    assert exc_info.value.code == ErrorCode.E_NOT_FOUND


def test_403_without_text_maps_to_auth() -> None:
    with pytest.raises(AppError) as exc_info:
        normalize_response(403, b'{"code":7,"message":"forbidden"}')
    assert exc_info.value.code == ErrorCode.E_AUTH
    assert exc_info.value.retryable is False


@pytest.mark.parametrize(
    "message",
    [
        "Invalid Api-Key, please check the key and try again",
        "Api-key is deactivated, use another one or generate a new one",
        "Api-Key is missing a required role for a method",
        "invalid API-KEY, PLEASE CHECK THE KEY AND TRY AGAIN",
    ],
)
def test_official_auth_texts_map_to_auth(message: str) -> None:
    body = json.dumps({"code": 42, "message": message, "details": []})
    with pytest.raises(AppError) as exc_info:
        normalize_response(403, body, headers={"Content-Type": "application/json"})
    assert exc_info.value.code == ErrorCode.E_AUTH
    assert exc_info.value.retryable is False


def test_ip_whitelist_text_maps_to_ip_whitelist() -> None:
    body = json.dumps(
        {"code": 3, "message": "Api-Key is restricted to specific IP addresses", "details": []}
    )
    with pytest.raises(AppError) as exc_info:
        normalize_response(403, body, headers={"Content-Type": "application/json"})
    assert exc_info.value.code == ErrorCode.E_IP_WHITELIST
    assert exc_info.value.retryable is False
    assert "白名单" in exc_info.value.message


def test_rate_limit_details_include_both_headers() -> None:
    with pytest.raises(AppError) as limited:
        normalize_response(
            429,
            b'{"code":8,"message":"too many"}',
            headers={"Retry-After": "12", "Ratelimit-Remaining": "0"},
        )
    assert limited.value.code == ErrorCode.E_RATE_LIMIT
    assert limited.value.retryable is True
    assert limited.value.details["retry_after"] == "12"
    assert limited.value.details["ratelimit_remaining"] == "0"


def test_only_rate_server_network_are_retryable() -> None:
    with pytest.raises(AppError) as server:
        normalize_response(503, b'{"code":500,"message":"busy"}')
    assert server.value.code == ErrorCode.E_SERVER
    assert server.value.retryable is True

    with pytest.raises(AppError) as validation:
        normalize_response(400, b'{"code":3,"message":"Request validation error"}')
    assert validation.value.code == ErrorCode.E_VALIDATION
    assert validation.value.retryable is False


def test_success_envelope_shape() -> None:
    envelope = ok_envelope({"value": 1}, "req-1")
    assert set(envelope) == {"ok", "data", "request_id"}
    assert envelope["ok"] is True
