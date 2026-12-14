"""② 图床适配层：腾讯云 COS 实现（架构 §6.3/§7.2）。

- SDK cos-python-sdk-v5 惰性 import：本模块可无 SDK 被 import；
  仅在构造实例时检查 SDK 与凭证，缺失抛 ConfigurationError（消息只列字段名/依赖名，绝不含凭证值）。
- 桶 ACL 公有读私有写；URL：https://<bucket>.cos.<region>.myqcloud.com/<key>
  COS_USE_ACCELERATE=true 时切 https://<bucket>.cos.accelerate.myqcloud.com/<key>（H1 失败时启用）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.config import ConfigurationError, Settings
from app.listing.image_host.adapter import is_valid_public_image_url

COS_SDK_PACKAGE = "cos-python-sdk-v5"


class CosImageHostAdapter:
    provider = "cos"

    def __init__(self, settings: Settings) -> None:
        # 凭证惰性校验：消息只列字段名
        settings.validate_image_host_credentials()
        self._bucket = (settings.cos_bucket or "").strip()
        self._region = (settings.cos_region or "").strip()
        self._use_accelerate = settings.cos_use_accelerate
        self._secret_id = settings.cos_secret_id
        self._secret_key = settings.cos_secret_key
        self._client: object | None = None

    def _ensure_sdk_client(self) -> object:
        """惰性 import SDK；缺 SDK 抛 ConfigurationError，不触网。"""
        if self._client is not None:
            return self._client
        try:
            from qcloud_cos import CosConfig, CosS3Client  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ConfigurationError(
                f"缺少可选依赖 {COS_SDK_PACKAGE}；请安装后重试，或改用 IMAGE_HOST_PROVIDER=mock"
            ) from exc
        config = CosConfig(
            Region=self._region,
            SecretId=self._secret_id.get_secret_value().strip() if self._secret_id else "",
            SecretKey=self._secret_key.get_secret_value().strip() if self._secret_key else "",
        )
        self._client = CosS3Client(config)
        return self._client

    def _public_url(self, key: str) -> str:
        if self._use_accelerate:
            host = f"{self._bucket}.cos.accelerate.myqcloud.com"
        else:
            host = f"{self._bucket}.cos.{self._region}.myqcloud.com"
        return f"https://{host}/{key}"

    def upload(self, local_path: str) -> str:
        client = self._ensure_sdk_client()
        path = Path(local_path)
        ext = path.suffix.lower()
        key = f"listing/{hashlib.sha256(path.read_bytes()).hexdigest()}{ext}"
        client.upload_file(Bucket=self._bucket, Key=key, LocalFilePath=str(path))  # type: ignore[attr-defined]
        return self._public_url(key)

    def validate_url(self, url: str) -> bool:
        return is_valid_public_image_url(url) and "myqcloud.com" in url
