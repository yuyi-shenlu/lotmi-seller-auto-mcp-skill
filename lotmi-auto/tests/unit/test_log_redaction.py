"""日志与文本脱敏。"""

from __future__ import annotations

from app.logging_utils import redact


def test_redacts_uuid_and_header_values() -> None:
    placeholder = "12345678-1234-1234-1234-123456789abc"
    text = f"Api-Key: {placeholder}, Client-Id: 12345, Bearer abc.def123"
    redacted = redact(text)
    assert placeholder not in redacted
    assert "***" in redacted
    assert "12345" not in redacted
    assert "abc.def123" not in redacted


def test_redacts_long_hex_digest() -> None:
    digest = "a" * 64
    assert digest not in redact(f"digest={digest}")
