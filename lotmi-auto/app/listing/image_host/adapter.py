"""② 图床适配层：适配器协议与共享 URL 校验（架构 §6.3）。

validate_url 共享规则：https + JPG/PNG 扩展 + 非签名私有 URL
（拒绝携带 X-Amz-Signature / signature / token / Expires 等签名参数的 URL）。
"""

from __future__ import annotations

from typing import Protocol

from app.listing.table_import.schema import IMAGE_EXTENSIONS


class ImageHostAdapter(Protocol):
    provider: str

    def upload(self, local_path: str) -> str:
        """上传本地文件，返回公网可读、无需授权的 URL。"""
        ...

    def validate_url(self, url: str) -> bool:
        """校验 URL 合规：https、JPG/PNG、非签名私有 URL。"""
        ...


SIGNED_QUERY_MARKERS: tuple[str, ...] = (
    "x-amz-signature",
    "x-amz-expires",
    "signature=",
    "sig=",
    "token=",
    "expires=",
    "security-token=",
    "oss-signature=",
    "q-sign-algorithm=",  # COS 签名
)


def is_valid_public_image_url(url: str) -> bool:
    """共享实现：https + 图片扩展 + 无签名参数。"""
    if not isinstance(url, str) or not url:
        return False
    if not url.lower().startswith("https://"):
        return False
    path = url.split("?", 1)[0].split("#", 1)[0]
    last_segment = path.rsplit("/", 1)[-1]
    ext = ("." + last_segment.rsplit(".", 1)[-1].lower()) if "." in last_segment else ""
    if ext not in IMAGE_EXTENSIONS:
        return False
    query = url.split("?", 1)[1].lower() if "?" in url else ""
    if any(marker in query for marker in SIGNED_QUERY_MARKERS):
        return False
    return True
