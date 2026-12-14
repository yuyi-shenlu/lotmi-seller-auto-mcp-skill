"""② 图床适配层：阿里云 OSS 实现（架构 §6.3/§7.1，备选）。

- SDK oss2 惰性 import；缺 SDK 抛 ConfigurationError，不触网。
- 桶 public-read；固定 URL：https://<bucket>.<endpoint>/<key>
- 调研 F7 注记（架构 §7.1）：部分地域 OSS 默认域名自 2025-12-22 起对图片对象
  强制下载（Content-Disposition: attachment），Lotmi 服务器拉取虽不受浏览器行为影响，
  但内联展示与部分下载器会失败——启用 OSS 作为图床前必须绑定自定义域名/传输加速域名，
  否则走 COS 或 Mock。本实现固定使用 <bucket>.<endpoint> 域名，前置条件由部署侧保证。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.config import ConfigurationError, Settings
from app.listing.image_host.adapter import is_valid_public_image_url

OSS_SDK_PACKAGE = "oss2"


class OssImageHostAdapter:
    provider = "oss"

    def __init__(self, settings: Settings) -> None:
        settings.validate_image_host_credentials()
        self._bucket_name = (settings.oss_bucket or "").strip()
        self._endpoint = (settings.oss_endpoint or "").strip()
        self._access_key_id = settings.oss_access_key_id
        self._access_key_secret = settings.oss_access_key_secret
        self._client: object | None = None

    def _ensure_sdk_client(self) -> object:
        if self._client is not None:
            return self._client
        try:
            import oss2  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ConfigurationError(
                f"缺少可选依赖 {OSS_SDK_PACKAGE}；请安装后重试，或改用 IMAGE_HOST_PROVIDER=mock"
            ) from exc
        auth = oss2.Auth(
            self._access_key_id.get_secret_value().strip() if self._access_key_id else "",
            self._access_key_secret.get_secret_value().strip() if self._access_key_secret else "",
        )
        self._client = oss2.Bucket(auth, self._endpoint, self._bucket_name)
        return self._client

    def _public_url(self, key: str) -> str:
        # 默认域名图片强制下载需自定义域名（调研 F7）——见模块 docstring 前置条件
        return f"https://{self._bucket_name}.{self._endpoint}/{key}"

    def upload(self, local_path: str) -> str:
        client = self._ensure_sdk_client()
        path = Path(local_path)
        ext = path.suffix.lower()
        key = f"listing/{hashlib.sha256(path.read_bytes()).hexdigest()}{ext}"
        client.put_object_from_file(key, str(path))  # type: ignore[attr-defined]
        return self._public_url(key)

    def validate_url(self, url: str) -> bool:
        return is_valid_public_image_url(url) and "aliyuncs.com" in url
