"""只读决策引擎：基于 DTO 生成 Suggestion，不触发任何写操作。"""

from __future__ import annotations

from typing import Iterable

from app.agent.suggestions import Suggestion
from app.domains.catalog.dto import ProductDTO


class DecisionEngine:
    def suggest_low_stock(self, products: Iterable[ProductDTO]) -> list[Suggestion]:
        suggestions: list[Suggestion] = []
        for product in products:
            if product.status == "active" and product.stock < 10:
                suggestions.append(
                    Suggestion(
                        action="replenish_stock",
                        reason="在售商品库存低于安全阈值",
                        confidence=0.8,
                        estimated_impact="需人工确认后生成补货计划",
                        op="catalog.update_stock",
                        target=product.sku,
                        payload={"sku": product.sku, "stock": product.stock},
                    )
                )
        return suggestions
