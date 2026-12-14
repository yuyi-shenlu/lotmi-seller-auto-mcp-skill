"""canonical 摘要确定性与覆盖范围。"""

from __future__ import annotations

from app.governance.confirmation import canonical, canonical_digest

KEY = "unit-test-canonical-key-1234567890"


def test_canonical_json_is_key_order_independent() -> None:
    expires = "2026-12-12T10:00:00Z"
    left = canonical("op.a", "sku-1", {"a": 1, "b": 2}, "proposer", expires)
    right = canonical("op.a", "sku-1", {"b": 2, "a": 1}, "proposer", expires)
    assert left == right
    assert b'"actor":"proposer"' in left
    assert b'"expires_at":"2026-12-12T10:00:00Z"' in left


def test_digest_covers_all_five_fields() -> None:
    args = ("op.a", "sku-1", {"qty": 1}, "proposer", "2026-12-12T10:00:00Z")
    base = canonical_digest(KEY, *args)
    assert canonical_digest(KEY, *args) == base
    assert canonical_digest(KEY, "op.b", args[1], args[2], args[3], args[4]) != base
    assert canonical_digest(KEY, args[0], "sku-2", args[2], args[3], args[4]) != base
    assert canonical_digest(KEY, args[0], args[1], {"qty": 2}, args[3], args[4]) != base
    assert canonical_digest(KEY, args[0], args[1], args[2], "confirmer", args[4]) != base
    assert canonical_digest(KEY, args[0], args[1], args[2], args[3], "2026-12-12T10:01:00Z") != base
