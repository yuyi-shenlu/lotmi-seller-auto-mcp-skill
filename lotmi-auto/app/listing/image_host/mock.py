"""② 图床适配层：Mock 实现——确定性、零网络（架构 §6.3）。

URL：https://mock.invalid/<sha256(file bytes)>.jpg，同一文件内容恒得同一 URL。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.listing.image_host.adapter import is_valid_public_image_url


class MockImageHostAdapter:
    provider = "mock"

    def upload(self, local_path: str) -> str:
        data = Path(local_path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        return f"https://mock.invalid/{digest}.jpg"

    def validate_url(self, url: str) -> bool:
        return is_valid_public_image_url(url) and "mock.invalid" in url
