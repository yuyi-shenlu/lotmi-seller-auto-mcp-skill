"""② 图床适配层测试：Mock 确定性、factory env 切换、SDK 缺失行为、URL 校验、凭证不泄漏。"""

from __future__ import annotations

import logging

import pytest

from app.config import ConfigurationError, ImageHostProvider, Settings
from app.listing.image_host.adapter import is_valid_public_image_url
from app.listing.image_host.factory import create_image_host
from app.listing.image_host.mock import MockImageHostAdapter


def _settings(tmp_path, **overrides) -> Settings:
    return Settings(_env_file=None, db_path=str(tmp_path / "t.db"), **overrides)


def _make_image(tmp_path, name="img.jpg", payload=b"hello-image-bytes"):
    path = tmp_path / name
    path.write_bytes(payload)
    return path


def test_mock_url_deterministic(tmp_path):
    adapter = MockImageHostAdapter()
    path = _make_image(tmp_path)
    url1 = adapter.upload(str(path))
    url2 = adapter.upload(str(path))
    assert url1 == url2
    assert url1.startswith("https://mock.invalid/")
    assert url1.endswith(".jpg")
    # 内容不同 → URL 不同
    other = _make_image(tmp_path, name="img2.jpg", payload=b"different")
    assert adapter.upload(str(other)) != url1


def test_mock_validates_own_url_only(tmp_path):
    adapter = MockImageHostAdapter()
    url = adapter.upload(str(_make_image(tmp_path)))
    assert adapter.validate_url(url)
    assert not adapter.validate_url("https://real.example.com/x.jpg")


def test_shared_url_validation_rules():
    assert is_valid_public_image_url("https://bucket.cos.ap-shanghai.myqcloud.com/listing/a.jpg")
    assert is_valid_public_image_url("https://bucket.cos.ap-shanghai.myqcloud.com/listing/a.PNG")
    assert not is_valid_public_image_url("http://bucket.cos.ap-shanghai.myqcloud.com/a.jpg")  # 非 https
    assert not is_valid_public_image_url("https://bucket.cos.ap-shanghai.myqcloud.com/a.gif")  # 扩展名
    assert not is_valid_public_image_url("https://bucket.cos.ap-shanghai.myqcloud.com/a.jpg"
                                         "?X-Amz-Signature=abc&X-Amz-Expires=900")  # 签名
    assert not is_valid_public_image_url("https://bucket.cos.ap-shanghai.myqcloud.com/a.jpg"
                                         "?q-sign-algorithm=sha1")
    assert not is_valid_public_image_url("")


def test_factory_env_switch(tmp_path):
    settings = _settings(tmp_path, image_host_provider=ImageHostProvider.MOCK)
    assert create_image_host(settings).provider == "mock"
    settings = _settings(tmp_path, image_host_provider="mock")  # 字符串切换
    assert create_image_host(settings).provider == "mock"


def test_cos_sdk_missing_clear_configuration_error(tmp_path, monkeypatch):
    """SDK 缺失时：import 模块可用、构造可用（凭证齐备才走到 SDK 检查）。"""
    monkeypatch.setitem(__import__("sys").modules, "qcloud_cos", None)
    settings = _settings(
        tmp_path,
        image_host_provider=ImageHostProvider.COS,
        cos_secret_id="id-" + "x" * 20,
        cos_secret_key="key-" + "y" * 20,
        cos_bucket="bucket",
        cos_region="ap-shanghai",
    )
    from app.listing.image_host.cos import CosImageHostAdapter

    adapter = CosImageHostAdapter(settings)  # 构造不触网
    with pytest.raises(ConfigurationError) as exc:
        adapter.upload(str(_make_image(tmp_path)))
    assert "cos-python-sdk-v5" in str(exc.value)


def test_cos_missing_credentials_field_names_only(tmp_path):
    settings = _settings(tmp_path, image_host_provider=ImageHostProvider.COS)
    with pytest.raises(ConfigurationError) as exc:
        create_image_host(settings)
    msg = str(exc.value)
    assert "COS_SECRET_ID" in msg and "COS_BUCKET" in msg
    # 不含任何值（值本就为 None）且不破坏 mock 只读链路
    assert "=" not in msg


def test_oss_sdk_missing_clear_configuration_error(tmp_path, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "oss2", None)
    settings = _settings(
        tmp_path,
        image_host_provider=ImageHostProvider.OSS,
        oss_access_key_id="ak-" + "x" * 20,
        oss_access_key_secret="sk-" + "y" * 20,
        oss_bucket="bucket",
        oss_endpoint="oss-cn-hangzhou.aliyuncs.com",
    )
    from app.listing.image_host.oss import OssImageHostAdapter

    adapter = OssImageHostAdapter(settings)
    with pytest.raises(ConfigurationError) as exc:
        adapter.upload(str(_make_image(tmp_path)))
    assert "oss2" in str(exc.value)


def test_cos_accelerate_url_switch(tmp_path):
    """COS_USE_ACCELERATE 切全球加速域名（不触网，仅验证 URL 组装）。"""
    settings = _settings(
        tmp_path,
        image_host_provider=ImageHostProvider.COS,
        cos_secret_id="id-" + "x" * 20,
        cos_secret_key="key-" + "y" * 20,
        cos_bucket="bucket",
        cos_region="ap-shanghai",
        cos_use_accelerate=True,
    )
    from app.listing.image_host.cos import CosImageHostAdapter

    adapter = CosImageHostAdapter(settings)
    assert adapter._public_url("listing/a.jpg") == \
        "https://bucket.cos.accelerate.myqcloud.com/listing/a.jpg"


def test_credentials_never_in_logs_or_exceptions(tmp_path, caplog):
    secret = "super-secret-value-9876543210"
    settings = _settings(
        tmp_path,
        image_host_provider=ImageHostProvider.COS,
        cos_secret_id=secret,
        cos_region="ap-shanghai",  # 故意缺 key/bucket → 报错
    )
    with caplog.at_level(logging.ERROR):
        with pytest.raises(ConfigurationError) as exc:
            create_image_host(settings)
    assert secret not in str(exc.value)
    assert all(secret not in rec.getMessage() for rec in caplog.records)


def test_settings_allow_real_write_default_false(tmp_path):
    assert _settings(tmp_path).allow_real_write is False
