"""Lotmi 兼容（Ozon 风格路径）适配器：真实只读已实测通过。

官方文档已确认：基址 https://api-seller.lotmi.cn，Client-Id + Api-Key 双 Header，
只读端点为 Ozon 风格 POST + JSON；商品 41 SKU、仓库 OGL物流、卖家 Wild path、
订单 /v4/posting/fbs/list 均已实测 HTTP 200。可按运维流程切换真实模式；
写接口仍为占位禁写（阶段 5 单独立项 + 人工批准），lotmi_native 为阶段 4.5 未实现项。
404 纯文本由 errors.normalize_response 判为 E_ADAPTER_PATH，不得触发切换。
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Tuple

import httpx

from app.api.base import ApiBase
from app.config import Settings


class OzonCompatAdapter(ApiBase):
    """真实 HTTP 适配器：只读已实测，写接口保持禁写。"""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        # fail-fast：构造即校验字段名，绝不打印字段值
        settings.validate_credentials()
        self.base_url = settings.base_url.rstrip("/")
        self._client = httpx.Client(timeout=settings.timeout_seconds)

    def close(self) -> None:
        self._client.close()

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
        # 业务调用使用 endpoint_contract 指定的 POST + JSON；
        # 最小合法请求体由 ApiBase._request 注入，调用方参数可覆盖
        response = self._client.request(
            method,
            f"{self.base_url}{path}",
            headers=dict(headers),
            json=dict(body),
            timeout=timeout,
        )
        return response.status_code, response.content, dict(response.headers)

    # ------------------------------------------------------------------
    # 写接口契约占位：仅定义，不执行；阶段 5 单独立项 + 人工批准
    # ------------------------------------------------------------------
    def create_product(self, *, items: list[Mapping[str, Any]], request_id: Optional[str] = None) -> Mapping[str, Any]:
        from app.api.errors import AppError, ErrorCode

        raise AppError(ErrorCode.E_DRY_RUN, "create_product 写接口占位，阶段 5 前默认禁写")

    def ship_order(self, *, payload: Mapping[str, Any], request_id: Optional[str] = None) -> Mapping[str, Any]:
        from app.api.errors import AppError, ErrorCode

        raise AppError(ErrorCode.E_DRY_RUN, "ship_order 写接口占位，阶段 5 前默认禁写")
