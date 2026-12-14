"""配置读取、fail-fast 校验与脱敏钩子。

铁律：
- 仅从上一级目录的 api-key.env 读取 CLIENT_ID / API_KEY（双 Header）；
- 任何异常信息只列字段名，不包含字段值；
- API_PROVIDER=mock 时无需真实凭证即可启动，真实适配器在构造时 fail-fast。
"""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path
from typing import Optional, Sequence

from pydantic import BaseModel, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
# env 文件位于代码目录的上一级，且文件名不是 .env
ENV_FILE = PROJECT_ROOT.parent / "api-key.env"


class ConfigurationError(RuntimeError):
    """配置缺失/非法。消息仅包含字段名，不携带值。"""


class ApiProvider(str, Enum):
    MOCK = "mock"
    OZON_COMPAT = "ozon_compat"
    LOTMI_NATIVE = "lotmi_native"


class ImageHostProvider(str, Enum):
    MOCK = "mock"
    COS = "cos"
    OSS = "oss"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    api_provider: ApiProvider = ApiProvider.MOCK

    # 图床（LOTMI-LISTING-001 阶段 2）：凭证全部 SecretStr，惰性校验——
    # 仅在 create_image_host 选中对应 provider 时调用 validate_image_host_credentials()
    image_host_provider: ImageHostProvider = ImageHostProvider.MOCK
    cos_secret_id: Optional[SecretStr] = None
    cos_secret_key: Optional[SecretStr] = None
    cos_bucket: Optional[str] = None
    cos_region: Optional[str] = None
    # H1 探针失败（all_image_failed）时启用 COS 全球加速域名
    cos_use_accelerate: bool = False
    oss_access_key_id: Optional[SecretStr] = None
    oss_access_key_secret: Optional[SecretStr] = None
    oss_bucket: Optional[str] = None
    oss_endpoint: Optional[str] = None

    # 真实写总开关（阶段 5）：默认 false。commit 即使令牌消费成功，
    # 也必须本开关为 true 且批准证据（approval_ref）校验通过才可发出真实 HTTP 写。
    allow_real_write: bool = False

    # 敏感字段：SecretStr 防止 repr/str 泄漏
    client_id: Optional[SecretStr] = None
    api_key: Optional[SecretStr] = None
    # 确认闸门独立签名密钥，禁止复用 Api-Key
    confirm_signing_key: Optional[SecretStr] = None

    # 官方文档 OpenAPI servers: //api-seller.lotmi.cn（实测已返回真实 JSON 信封）
    base_url: str = "https://api-seller.lotmi.cn"

    # 端点路径/版本全部配置化，应对 C1/C5/C6 冲突
    seller_info_path: str = "/v1/seller/info"
    seller_info_fallback_path: str = "/v1/seller/api/getSellerInfo"
    use_seller_info_fallback: bool = False
    # v2 为首选；v1 在新基址实测 404 纯文本，仅保留为可配置回退
    list_warehouses_path: str = "/v2/warehouse/list"
    list_warehouses_v1_fallback_path: str = "/v1/warehouse/list"
    list_products_path: str = "/v3/product/list"
    list_products_fallback_path: str = "/v2/product/list"
    use_list_products_fallback: bool = False
    list_orders_path: str = "/v4/posting/fbs/list"
    list_orders_fbo_path: str = "/v2/posting/fbo/list"
    create_product_path: str = "/v3/product/import"
    ship_order_path: str = "/v4/posting/fbs/ship"

    # 限流 / 退避 / 熔断：官方同一 Client ID 默认上限 50 QPS，可用 REQUEST_QPS 下调
    request_qps: float = 50.0
    bucket_capacity: int = 10
    max_retries: int = 3
    backoff_base_seconds: float = 1.0
    backoff_cap_seconds: float = 30.0
    backoff_jitter: float = 0.1
    circuit_breaker_threshold: int = 5
    circuit_breaker_reset_seconds: float = 30.0
    timeout_seconds: float = 10.0

    db_path: str = str(PROJECT_ROOT / "data" / "lotmi.db")
    log_level: str = "INFO"

    enable_scheduler: bool = False
    scheduler_interval_minutes: int = 30

    @field_validator("api_provider", mode="before")
    @classmethod
    def _coerce_provider(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("image_host_provider", mode="before")
    @classmethod
    def _coerce_image_host_provider(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("request_qps")
    @classmethod
    def _positive_qps(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("REQUEST_QPS 必须为正数")
        return value

    @model_validator(mode="after")
    def _validate_shapes(self) -> "Settings":
        """只校验格式，不输出值。"""
        if self.client_id is not None:
            raw = self.client_id.get_secret_value().strip()
            if raw and not raw.isdigit():
                raise ValueError("CLIENT_ID 格式非法（应为正整数）")
        if self.api_key is not None:
            raw = self.api_key.get_secret_value().strip()
            if raw and len(raw) < 16:
                raise ValueError("API_KEY 格式非法（长度不足）")
        if self.confirm_signing_key is not None:
            raw = self.confirm_signing_key.get_secret_value().strip()
            if raw and len(raw) < 16:
                raise ValueError("CONFIRM_SIGNING_KEY 格式非法（长度不足）")
        if self.bucket_capacity <= 0:
            raise ValueError("BUCKET_CAPACITY 必须为正整数")
        if self.max_retries < 0:
            raise ValueError("MAX_RETRIES 不能为负数")
        return self

    @property
    def requires_real_credentials(self) -> bool:
        return self.api_provider in {
            ApiProvider.OZON_COMPAT,
            ApiProvider.LOTMI_NATIVE,
        }

    def validate_credentials(self) -> None:
        """真实只读调用前 fail-fast：仅需双 Header；错误只列字段名。

        CONFIRM_SIGNING_KEY 属于写操作（确认闸门 prepare/commit）配置，
        由 get_confirm_signing_key() 惰性校验，不阻塞只读启动。
        """
        missing: list[str] = []
        if not self.requires_real_credentials:
            return
        if not self.client_id or not self.client_id.get_secret_value().strip():
            missing.append("CLIENT_ID")
        if not self.api_key or not self.api_key.get_secret_value().strip():
            missing.append("API_KEY")
        if missing:
            raise ConfigurationError("配置缺失字段: " + ", ".join(missing))

    def auth_headers(self) -> dict[str, str]:
        """仅在真实适配器调用时生成双 Header。"""
        self.validate_credentials()
        assert self.client_id is not None and self.api_key is not None
        return {
            "Client-Id": self.client_id.get_secret_value().strip(),
            "Api-Key": self.api_key.get_secret_value().strip(),
            "Content-Type": "application/json",
        }

    def get_confirm_signing_key(self) -> str:
        """确认闸门签名密钥，仅在写操作需要时调用；mock 模式允许开发占位值。

        真实模式缺 key 时抛 ConfigurationError（消息只列字段名），不影响只读链路。
        """
        if self.confirm_signing_key and self.confirm_signing_key.get_secret_value().strip():
            return self.confirm_signing_key.get_secret_value().strip()
        if self.api_provider == ApiProvider.MOCK:
            # 开发占位常量，不是真实密钥；真实环境必须配置 CONFIRM_SIGNING_KEY
            return "lotmi-mock-confirm-signing-dev-only-not-for-production"
        raise ConfigurationError("配置缺失字段: CONFIRM_SIGNING_KEY")

    def validate_image_host_credentials(self) -> None:
        """图床凭证惰性校验：仅选中对应 provider 时要求其字段；错误只列字段名。

        Mock 恒通过；真实只读链路（CLIENT_ID+API_KEY）不受影响。
        """
        if self.image_host_provider == ImageHostProvider.MOCK:
            return
        missing: list[str] = []
        if self.image_host_provider == ImageHostProvider.COS:
            for name, secret in (
                ("COS_SECRET_ID", self.cos_secret_id),
                ("COS_SECRET_KEY", self.cos_secret_key),
            ):
                if not secret or not secret.get_secret_value().strip():
                    missing.append(name)
            for name, value in (("COS_BUCKET", self.cos_bucket), ("COS_REGION", self.cos_region)):
                if not value or not value.strip():
                    missing.append(name)
        elif self.image_host_provider == ImageHostProvider.OSS:
            for name, secret in (
                ("OSS_ACCESS_KEY_ID", self.oss_access_key_id),
                ("OSS_ACCESS_KEY_SECRET", self.oss_access_key_secret),
            ):
                if not secret or not secret.get_secret_value().strip():
                    missing.append(name)
            for name, value in (("OSS_BUCKET", self.oss_bucket), ("OSS_ENDPOINT", self.oss_endpoint)):
                if not value or not value.strip():
                    missing.append(name)
        if missing:
            raise ConfigurationError("配置缺失字段: " + ", ".join(missing))

    @property
    def seller_info_paths(self) -> Sequence[str]:
        primary = self.seller_info_path
        fallback = self.seller_info_fallback_path
        if self.use_seller_info_fallback:
            return [fallback, primary]
        return [primary, fallback]

    @property
    def warehouse_paths(self) -> Sequence[str]:
        """仓库列表路径候选；v2 首选，v1 仅作配置化回退。"""
        return [self.list_warehouses_path, self.list_warehouses_v1_fallback_path]

    @property
    def list_products_paths(self) -> Sequence[str]:
        primary = self.list_products_path
        fallback = self.list_products_fallback_path
        if self.use_list_products_fallback:
            return [fallback, primary]
        return [primary, fallback]


# 允许测试/部署通过环境变量覆盖配置来源；默认始终指向上一级 api-key.env
def load_settings(**overrides: object) -> Settings:
    env_file = os.environ.get("LOTMI_ENV_FILE")
    if env_file:
        return Settings(_env_file=Path(env_file), **overrides)  # type: ignore[arg-type]
    return Settings(**overrides)  # type: ignore[arg-type]
