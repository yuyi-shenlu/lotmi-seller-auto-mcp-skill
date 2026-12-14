"""按端点 Token-Bucket 限流器。"""

from __future__ import annotations

import pytest

from app.api.base import TokenBucket


def test_token_bucket_refills_and_separates_endpoints() -> None:
    now = [0.0]
    bucket = TokenBucket(rate=1.0, capacity=1, time_fn=lambda: now[0])

    ok, wait = bucket.try_acquire("/v1/warehouse/list")
    assert ok is True and wait == 0.0

    ok, wait = bucket.try_acquire("/v1/warehouse/list")
    assert ok is False and wait == pytest.approx(1.0)

    ok, _ = bucket.try_acquire("/v3/product/list")
    assert ok is True  # 不同端点独立桶

    now[0] = 1.0
    ok, wait = bucket.try_acquire("/v1/warehouse/list")
    assert ok is True and wait == 0.0
