"""测试夹具：全部使用临时 SQLite 与占位值，不读取真实密钥。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import ApiProvider, Settings

TEST_SIGNING_KEY = "unit-test-signing-key-only-0123456789"


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        api_provider=ApiProvider.MOCK,
        db_path=str(tmp_path / "test.db"),
        confirm_signing_key=TEST_SIGNING_KEY,
        request_qps=1000.0,
        bucket_capacity=1000,
    )
