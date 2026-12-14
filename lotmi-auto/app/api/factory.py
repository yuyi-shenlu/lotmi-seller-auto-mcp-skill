"""适配器工厂与领域服务装配。

业务域只依赖 SellerApiClient 抽象，不感知具体 provider。
"""

from __future__ import annotations

from typing import Literal, Optional

from app.api.adapters.lotmi_native import LotmiNativeAdapter
from app.api.adapters.mock import MockAdapter
from app.api.adapters.ozon_compat import OzonCompatAdapter
from app.api.client import SellerApiClient
from app.api.endpoint_contract import EndpointContract
from app.config import ApiProvider, Settings, load_settings
from app.domains.catalog.service import CatalogService
from app.domains.mvp_dashboard.service import DashboardService
from app.domains.order.service import OrderService


def data_mode(settings: Settings) -> Literal["mock", "live"]:
    """统一 data_mode 判定，供装配与启动日志共用（live = 真实只读）。"""
    return "mock" if settings.api_provider == ApiProvider.MOCK else "live"


def build_client(settings: Optional[Settings] = None) -> SellerApiClient:
    settings = settings or load_settings()
    if settings.api_provider == ApiProvider.MOCK:
        return MockAdapter()
    if settings.api_provider == ApiProvider.OZON_COMPAT:
        # 真实只读适配器：构造时 fail-fast 校验字段名；写方法仍默认禁写。
        return OzonCompatAdapter(settings)
    if settings.api_provider == ApiProvider.LOTMI_NATIVE:
        return LotmiNativeAdapter()
    raise ValueError("未知 API_PROVIDER")


def build_dashboard_service(settings: Optional[Settings] = None) -> DashboardService:
    settings = settings or load_settings()
    client = build_client(settings)
    catalog = CatalogService(client)
    orders = OrderService(client)
    return DashboardService(
        catalog=catalog,
        orders=orders,
        data_mode=data_mode(settings),
        endpoint_contract=EndpointContract(settings),
    )
