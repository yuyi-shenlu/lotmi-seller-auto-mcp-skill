"""② 图床适配层：按 env 构造适配器（架构 §6.3）。

凭证绝不入日志/异常：ConfigurationError 消息只含字段名与依赖名。
"""

from __future__ import annotations

from app.config import ConfigurationError, ImageHostProvider, Settings
from app.listing.image_host.adapter import ImageHostAdapter
from app.listing.image_host.cos import CosImageHostAdapter
from app.listing.image_host.mock import MockImageHostAdapter
from app.listing.image_host.oss import OssImageHostAdapter


def create_image_host(settings: Settings) -> ImageHostAdapter:
    if settings.image_host_provider == ImageHostProvider.MOCK:
        return MockImageHostAdapter()
    if settings.image_host_provider == ImageHostProvider.COS:
        return CosImageHostAdapter(settings)
    if settings.image_host_provider == ImageHostProvider.OSS:
        return OssImageHostAdapter(settings)
    raise ConfigurationError("IMAGE_HOST_PROVIDER 取值非法（允许 cos/oss/mock）")
