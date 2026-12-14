"""Lotmi HTTP 客户端：双 Header、限流、429 退避、错误全量保真。

与本机 `app/api/errors.py` 的关键区别：这里**不做**错误归一化——上游 `rpcStatus{code,message,details}`
原样挂到异常对象上，因为「失败可定位」是硬验收项。
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Mapping

import httpx

from .config import ConfigurationError, Settings

RETRY_AFTER_HEADERS = ("Item-Retry-After", "Retry-After")
DEFAULT_RATE_LIMIT_DELAY = 1.0


class LotmiError(Exception):
    """Lotmi 调用异常基类。"""


class LotmiApiError(LotmiError):
    """上游返回非 2xx。rpc_status 保留上游原始信封，不做本地改写。"""

    def __init__(
        self,
        *,
        path: str,
        status: int,
        rpc_status: Mapping[str, Any] | None,
        raw_text: str,
        retry_after: float | None = None,
    ) -> None:
        message = ""
        if isinstance(rpc_status, Mapping):
            message = str(rpc_status.get("message") or "")
        super().__init__(f"{path} -> HTTP {status}: {message or raw_text[:200]}")
        self.path = path
        self.status = status
        self.rpc_status = dict(rpc_status) if isinstance(rpc_status, Mapping) else None
        self.raw_text = raw_text
        self.retry_after = retry_after

    @property
    def rpc_code(self) -> Any:
        return (self.rpc_status or {}).get("code")

    @property
    def rpc_details(self) -> Any:
        return (self.rpc_status or {}).get("details")

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "rpc_status": self.rpc_status,
            "raw_text": self.raw_text,
            "retry_after": self.retry_after,
        }


class LotmiTransportError(LotmiError):
    """网络层失败（连接/超时/编码）。写请求不重试，避免超时后重复提交。"""

    def __init__(self, *, path: str, cause: BaseException) -> None:
        super().__init__(f"{path} -> 传输失败: {type(cause).__name__}: {cause}")
        self.path = path
        self.cause = cause

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "error": type(self.cause).__name__,
            "message": str(self.cause),
        }


class _TokenBucket:
    def __init__(
        self,
        rate: float,
        capacity: int,
        time_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._rate = rate
        self._capacity = float(capacity)
        self._time_fn = time_fn
        self._sleep_fn = sleep_fn
        self._lock = threading.Lock()
        self._available = float(capacity)
        self._last = self._time_fn()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = self._time_fn()
                self._available = min(
                    self._capacity, self._available + (now - self._last) * self._rate
                )
                self._last = now
                if self._available >= 1.0:
                    self._available -= 1.0
                    return
                wait = (1.0 - self._available) / self._rate
            self._sleep_fn(wait)


def _header_value(headers: Mapping[str, str], name: str) -> str | None:
    lowered = name.lower()
    for key, value in headers.items():
        if key.lower() == lowered:
            return value
    return None


def _parse_retry_after(headers: Mapping[str, str]) -> float | None:
    for name in RETRY_AFTER_HEADERS:
        raw = _header_value(headers, name)
        if not raw:
            continue
        try:
            return max(0.0, float(raw))
        except ValueError:
            continue
    return None


def _parse_json(text: str) -> Any:
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


class LotmiClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._sleep = sleep_fn
        self._limiter = _TokenBucket(
            settings.request_qps, settings.bucket_capacity, sleep_fn=sleep_fn
        )
        self._client = httpx.Client(
            base_url=settings.base_url,
            timeout=settings.timeout_seconds,
            transport=transport,
        )
        self.read_calls = 0
        self.write_calls = 0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "LotmiClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        if not self._settings.has_credentials:
            raise ConfigurationError("配置缺失字段: LOTMI_CLIENT_ID, LOTMI_API_KEY")
        return {
            "Client-Id": self._settings.client_id,
            "Api-Key": self._settings.api_key,
            "Content-Type": "application/json",
        }

    def _post(self, path: str, body: Mapping[str, Any] | None, *, is_write: bool) -> Any:
        headers = self._headers()
        payload = dict(body or {})
        # 写请求不自动重试：超时后重复提交风险高于收益（offer_id 幂等只防重复创建，不防原因不可判定）
        max_attempts = 1 if is_write else self._settings.max_retries + 1
        last_transport_error: LotmiTransportError | None = None
        for attempt in range(max_attempts):
            self._limiter.acquire()
            if is_write:
                self.write_calls += 1
            else:
                self.read_calls += 1
            try:
                response = self._client.post(path, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                last_transport_error = LotmiTransportError(path=path, cause=exc)
                if attempt + 1 >= max_attempts:
                    raise last_transport_error from exc
                self._sleep(min(30.0, 2.0**attempt))
                continue
            status = response.status_code
            text = response.text
            if 200 <= status < 300:
                data = _parse_json(text)
                if data is None:
                    raise LotmiApiError(
                        path=path,
                        status=status,
                        rpc_status=None,
                        raw_text=text,
                        retry_after=_parse_retry_after(response.headers),
                    )
                return data
            retry_after = _parse_retry_after(response.headers)
            if status == 429 and attempt + 1 < max_attempts:
                # 官方要求按 Item-Retry-After 退避，而不是本地拍脑袋的指数退避
                self._sleep(
                    retry_after if retry_after is not None else DEFAULT_RATE_LIMIT_DELAY
                )
                continue
            raise LotmiApiError(
                path=path,
                status=status,
                rpc_status=_parse_json(text),
                raw_text=text,
                retry_after=retry_after,
            )
        raise last_transport_error or LotmiTransportError(
            path=path, cause=RuntimeError("重试次数耗尽")
        )

    # ---- 只读 ----
    def seller_info(self) -> Any:
        return self._post("/v1/seller/info", {}, is_write=False)

    def roles(self) -> Any:
        return self._post("/v1/roles", {}, is_write=False)

    def upload_quota(self) -> Any:
        return self._post("/v4/product/info/limit", {}, is_write=False)

    def category_tree(self, language: str = "DEFAULT") -> Any:
        return self._post(
            "/v1/description-category/tree", {"language": language}, is_write=False
        )

    def category_attributes(
        self, *, description_category_id: int, type_id: int, language: str = "DEFAULT"
    ) -> Any:
        return self._post(
            "/v1/description-category/attribute",
            {
                "description_category_id": int(description_category_id),
                "type_id": int(type_id),
                "language": language,
            },
            is_write=False,
        )

    def attribute_values(
        self,
        *,
        description_category_id: int,
        type_id: int,
        attribute_id: int,
        limit: int = 2000,
        last_value_id: int | None = None,
        language: str = "DEFAULT",
    ) -> Any:
        body: dict[str, Any] = {
            "description_category_id": int(description_category_id),
            "type_id": int(type_id),
            "attribute_id": int(attribute_id),
            "language": language,
            "limit": int(limit),
        }
        if last_value_id is not None:
            body["last_value_id"] = int(last_value_id)
        return self._post(
            "/v1/description-category/attribute/values", body, is_write=False
        )

    def product_list(self, *, last_id: str = "", limit: int = 100) -> Any:
        return self._post(
            "/v3/product/list",
            {"filter": {"visibility": "ALL"}, "last_id": last_id, "limit": int(limit)},
            is_write=False,
        )

    def product_info_list(self, *, offer_ids: list[str]) -> Any:
        return self._post(
            "/v3/product/info/list", {"offer_id": list(offer_ids)}, is_write=False
        )

    def import_info(self, task_id: int) -> Any:
        # 上游要求 task_id > 0，否则 400；这里先本地拦一道，避免无意义的真实请求
        if int(task_id) <= 0:
            raise ValueError("task_id 必须 > 0")
        return self._post(
            "/v1/product/import/info", {"task_id": int(task_id)}, is_write=False
        )

    # ---- 写 ----
    def import_products(self, items: list[Mapping[str, Any]]) -> Any:
        return self._post("/v3/product/import", {"items": list(items)}, is_write=True)
