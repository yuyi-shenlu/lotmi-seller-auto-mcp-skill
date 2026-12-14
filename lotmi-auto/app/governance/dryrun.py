"""Dry-run 标记：一期所有写能力默认不执行。"""

from __future__ import annotations

from typing import Any, Mapping


def mark_dry_run(data: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(data)
    result["dry_run"] = True
    return result
