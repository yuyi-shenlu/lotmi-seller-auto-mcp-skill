"""建议 DTO：AI 一期严格限定为「建议 + 人工确认」。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Suggestion(BaseModel):
    action: str
    reason: str
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_impact: str = ""
    requires_confirmation: bool = True
    op: str | None = None
    target: str | None = None
    payload: dict = Field(default_factory=dict)
