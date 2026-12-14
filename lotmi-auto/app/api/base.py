"""API 接入层横切基类：双 Header、脱敏日志、按端点限流、退避、熔断。

仅对 E_RATE_LIMIT / E_SERVER / E_NETWORK 重试；E_ADAPTER_PATH 不重试到业务层，
也不计入熔断，避免 404 纯文本触发适配器切换。
"""

from __future__ import annotations

import logging
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from app.api.client import SellerApiClient
from app.api.endpoint_contract import EndpointContract, EndpointSpec
from app.api.errors import (
    RETRYABLE_CODES,
    AppError,
    ErrorCode,
    network_error,
    normalize_response,
)
from app.api.normalize import (
    normalize_order_page,
    normalize_product_page,
    normalize_seller_info,
    normalize_warehouse_list,
)
from app.config import Settings

logger = logging.getLogger("lotmi.api.base")


@dataclass
class TokenBucket:
    rate: float
    capacity: int
    time_fn: Callable[[], float] = field(default=time.monotonic)
    sleep_fn: Callable[[float], None] = field(default=time.sleep)

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Tuple[float, float]] = {}

    def try_acquire(self, key: str, tokens: float = 1.0) -> Tuple[bool, float]:
        """返回 (是否获得令牌, 需要等待秒数)。"""
        with self._lock:
            now = self.time_fn()
            available, last = self._buckets.get(key, (float(self.capacity), now))
            replenished = min(float(self.capacity), available + (now - last) * self.rate)
            if replenished >= tokens:
                self._buckets[key] = (replenished - tokens, now)
                return True, 0.0
            wait = max(0.0, (tokens - replenished) / self.rate)
            self._buckets[key] = (replenished, now)
            return False, wait

    def acquire(self, key: str) -> None:
        while True:
            ok, wait = self.try_acquire(key)
            if ok:
                return
            self.sleep_fn(wait)


@dataclass
class CircuitBreaker:
    threshold: int = 5
    reset_seconds: float = 30.0
    time_fn: Callable[[], float] = field(default=time.monotonic)

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: Optional[float] = None

    @property
    def is_open(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return False
            if self.time_fn() - self._opened_at >= self.reset_seconds:
                self._failures = 0
                self._opened_at = None
                return False
            return True

    def before_call(self) -> None:
        if self.is_open:
            raise AppError(ErrorCode.E_NETWORK, "熔断器已打开，暂停上游调用", retryable=True)

    def on_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def on_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.threshold:
                self._opened_at = self.time_fn()


def compute_backoff(
    attempt: int,
    *,
    base: float = 1.0,
    cap: float = 30.0,
    jitter: float = 0.1,
    rng: Optional[Callable[[], float]] = None,
) -> float:
    """指数退避 + 抖动。attempt 从 0 开始。"""
    random_fn = rng or random.random
    raw = min(cap, base * (2 ** max(0, attempt)))
    factor = 1.0 + jitter * (random_fn() * 2 - 1)
    return max(0.0, raw * factor)


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


def merge_minimal_body(minimal: Mapping[str, Any], supplied: Mapping[str, Any]) -> dict[str, Any]:
    """最小合法请求体打底，调用方参数覆盖；filter 对象做浅合并。"""
    body: dict[str, Any] = dict(minimal)
    body.update(supplied)
    base_filter = minimal.get("filter")
    extra_filter = supplied.get("filter")
    if isinstance(base_filter, Mapping) and isinstance(extra_filter, Mapping):
        body["filter"] = {**base_filter, **extra_filter}
    return body


class ApiBase(SellerApiClient):
    """真实适配器骨架基类；Mock 适配器不继承 HTTP 执行路径。"""

    def __init__(self, settings: Settings, contract: Optional[EndpointContract] = None) -> None:
        self.settings = settings
        self.contract = contract or EndpointContract(settings)
        self.limiter = TokenBucket(settings.request_qps, settings.bucket_capacity)
        self.breaker = CircuitBreaker(
            settings.circuit_breaker_threshold,
            settings.circuit_breaker_reset_seconds,
        )

    def _headers(self) -> dict[str, str]:
        return self.settings.auth_headers()

    def _execute_http(
        self,
        *,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: Mapping[str, Any],
        timeout: float,
        request_id: Optional[str],
    ) -> Tuple[int, bytes, Mapping[str, str]]:
        raise AppError(ErrorCode.E_ADAPTER_UNSUPPORTED, "适配器未实现 HTTP 执行器")

    def _request(
        self,
        key: str,
        params: Optional[Mapping[str, Any]] = None,
        *,
        request_id: Optional[str] = None,
    ) -> Any:
        spec: EndpointSpec = self.contract.get(key)
        if spec.operation == "write":
            raise AppError(ErrorCode.E_DRY_RUN, "写接口默认禁写，阶段 5 前不执行")
        self.limiter.acquire(spec.path)
        self.breaker.before_call()
        headers = self._headers()
        # 真实只读端点用最小合法请求体打底，避免上游 400；调用方可覆盖任意字段
        body = merge_minimal_body(
            self.contract.minimal_body(key),
            EndpointContract.default_body(spec, dict(params or {})),
        )

        last_error: Optional[AppError] = None
        for attempt in range(self.settings.max_retries + 1):
            try:
                status, raw, resp_headers = self._execute_http(
                    method=spec.method,
                    path=spec.path,
                    headers=headers,
                    body=body,
                    timeout=self.settings.timeout_seconds,
                    request_id=request_id,
                )
                data = normalize_response(status, raw, headers=resp_headers, request_id=request_id)
                self.breaker.on_success()
                return data
            except AppError as exc:
                # E_ADAPTER_PATH 明确不重试、不熔断，避免 404 纯文本触发切换
                if exc.code not in RETRYABLE_CODES:
                    raise
                last_error = exc
                self.breaker.on_failure()
                if attempt >= self.settings.max_retries:
                    raise
                retry_after = parse_retry_after(exc.details.get("retry_after"))
                delay = compute_backoff(
                    attempt,
                    base=self.settings.backoff_base_seconds,
                    cap=self.settings.backoff_cap_seconds,
                    jitter=self.settings.backoff_jitter,
                )
                if retry_after is not None:
                    delay = max(delay, retry_after)
                logger.warning(
                    "上游可重试错误 code=%s attempt=%s delay=%.2fs request_id=%s",
                    exc.code,
                    attempt + 1,
                    delay,
                    request_id,
                )
                time.sleep(delay)
            except Exception:  # noqa: BLE001 - 网络异常归一化为 E_NETWORK
                last_error = network_error(Exception(), request_id=request_id)
                self.breaker.on_failure()
                if attempt >= self.settings.max_retries:
                    raise last_error
                time.sleep(
                    compute_backoff(
                        attempt,
                        base=self.settings.backoff_base_seconds,
                        cap=self.settings.backoff_cap_seconds,
                        jitter=self.settings.backoff_jitter,
                    )
                )
        raise last_error or AppError(ErrorCode.E_NETWORK, "网络请求失败", retryable=True)

    # ---- 只读能力：方法语义，不暴露 HTTP 动词假设 ----
    def get_seller_info(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        # 真实响应是顶层 company/subscription；Mock 内部结构由归一化函数判别透传。
        return normalize_seller_info(self._request("get_seller_info", request_id=request_id))

    def list_warehouses(self, *, request_id: Optional[str] = None) -> Mapping[str, Any]:
        # 真实响应顶层是 warehouses 数组；Mock 内部结构由归一化函数判别透传。
        return normalize_warehouse_list(self._request("list_warehouses", request_id=request_id))

    def list_products(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            # 官方商品列表分页字段是 last_id，不是 cursor
            params["last_id"] = cursor
        if status:
            params["filter"] = {"visibility": status}
        return normalize_product_page(self._request("list_products", params, request_id=request_id))

    def list_orders(
        self,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        status_from: Optional[str] = None,
        status_to: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Mapping[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            # FBS v4 分页字段是 cursor，不再用 offset
            params["cursor"] = cursor
        window: dict[str, str] = {}
        if status_from:
            window["since"] = status_from
        if status_to:
            window["to"] = status_to
        if window:
            # filter 在 minimal_body 中已含必填 since/to，这里浅合并覆盖
            params["filter"] = window
        # FBS 端点已实测 HTTP 200：顶层 postings/cursor/has_next（无 result/total）
        return normalize_order_page(self._request("list_orders", params, request_id=request_id))
