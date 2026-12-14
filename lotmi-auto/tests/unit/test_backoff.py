"""指数退避 + 抖动。"""

from __future__ import annotations

import pytest

from app.api.base import CircuitBreaker, compute_backoff, parse_retry_after


def test_backoff_is_exponential_and_capped_deterministically() -> None:
    rng = lambda: 0.5  # 抖动为 0
    assert compute_backoff(0, base=1.0, cap=30.0, rng=rng) == pytest.approx(1.0)
    assert compute_backoff(1, base=1.0, cap=30.0, rng=rng) == pytest.approx(2.0)
    assert compute_backoff(2, base=1.0, cap=30.0, rng=rng) == pytest.approx(4.0)
    assert compute_backoff(10, base=1.0, cap=30.0, rng=rng) == pytest.approx(30.0)


def test_retry_after_parsing() -> None:
    assert parse_retry_after("2.5") == 2.5
    assert parse_retry_after("not-a-number") is None


def test_circuit_breaker_opens_after_threshold() -> None:
    now = [0.0]
    breaker = CircuitBreaker(threshold=2, reset_seconds=10, time_fn=lambda: now[0])
    breaker.on_failure()
    breaker.on_failure()
    assert breaker.is_open is True
    now[0] = 11.0
    assert breaker.is_open is False
