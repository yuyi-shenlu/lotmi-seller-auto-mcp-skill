"""③ AI 草稿层：WorkBuddy 桥接与历史标题语料导出（架构 §6.2/§7.2）。

- 真实看图生成发生在 WorkBuddy 侧；本文件只提供草稿 JSON 外部载入接口，
  不接外部多模态 API。
- 标题语料策略（v1.1）：历史标题优先——从 SellerApiClient 只读导出本店
  现有商品标题供 WorkBuddy 复用；代码里不做标题生成。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from app.api.client import SellerApiClient
from app.listing.drafting.draft_schema import DraftBatch, parse_draft_batch, parse_draft_json


def load_drafts_from_file(path: str | Path) -> DraftBatch:
    """载入 WorkBuddy 侧产出的草稿清单 JSON 文件。"""
    return parse_draft_json(Path(path).read_text(encoding="utf-8"))


def load_drafts_from_payload(payload: dict) -> DraftBatch:
    """载入 WorkBuddy 侧直接传入的草稿 dict（MCP/Skill 调用路径）。"""
    return parse_draft_batch(payload)


def export_title_corpus(
    client: SellerApiClient,
    *,
    max_products: int = 1000,
) -> list[str]:
    """只读导出历史商品标题语料（去重、去空、按首次出现顺序）。

    仅供 WorkBuddy 做标题复用参考；本函数不生成、不改写任何标题。
    """
    corpus: list[str] = []
    seen: set[str] = set()
    cursor: str | None = None
    while len(corpus) < max_products:
        result = client.list_products(cursor=cursor, limit=min(100, max_products - len(corpus)))
        items = result.get("result", {}).get("items") or result.get("items") or []
        if not items:
            break
        for entry in items:
            title = str(entry.get("name") or "").strip()
            if title and title not in seen:
                seen.add(title)
                corpus.append(title)
        cursor = result.get("result", {}).get("last_id") or result.get("last_id")
        if not cursor:
            break
    return corpus


def save_title_corpus(corpus: Iterable[str], path: str | Path) -> None:
    """语料落盘为 JSON（每行一个标题的数组），供 WorkBuddy 离线使用。"""
    Path(path).write_text(
        json.dumps(list(corpus), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
