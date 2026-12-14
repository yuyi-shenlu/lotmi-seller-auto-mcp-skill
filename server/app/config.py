"""服务器侧运行配置：全部来自环境变量，凭证不进仓库、不进日志、不进前端。

默认值刻意指向仓库内目录，便于本机自检；部署时由 systemd EnvironmentFile 覆盖为 /srv/lotmi/*。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SERVER_ROOT = Path(__file__).resolve().parents[1]

DRY_RUN = "dry_run"
REAL = "real"
PUBLISH_MODES = (DRY_RUN, REAL)


class ConfigurationError(RuntimeError):
    """配置非法。消息只列字段名，不携带值。"""


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"环境变量 {name} 不是合法数字") from exc


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"环境变量 {name} 不是合法整数") from exc


@dataclass(frozen=True)
class Settings:
    base_url: str
    client_id: str
    api_key: str
    db_path: Path
    inbox_dir: Path
    uploads_dir: Path
    public_base_url: str
    publish_mode: str
    request_qps: float
    bucket_capacity: int
    timeout_seconds: float
    max_retries: int
    poll_interval_seconds: float
    poll_max_attempts: int
    worker_interval_seconds: float
    static_dir: Path

    @property
    def is_real(self) -> bool:
        # 只有字面量 real 才放行写请求，其余一律按 dry_run 处理
        return self.publish_mode == REAL

    @property
    def has_credentials(self) -> bool:
        return bool(self.client_id and self.api_key)

    @classmethod
    def from_env(cls) -> "Settings":
        mode = _env("PUBLISH_MODE", DRY_RUN).lower()
        if mode not in PUBLISH_MODES:
            raise ConfigurationError("PUBLISH_MODE 只能是 dry_run 或 real")
        public_base = _env("LOTMI_PUBLIC_BASE_URL", "http://127.0.0.1:8090").rstrip("/")
        if not public_base:
            raise ConfigurationError("LOTMI_PUBLIC_BASE_URL 不能为空")
        qps = _env_float("LOTMI_REQUEST_QPS", 5.0)
        if qps <= 0:
            raise ConfigurationError("LOTMI_REQUEST_QPS 必须为正数")
        return cls(
            base_url=_env("LOTMI_BASE_URL", "https://api-seller.lotmi.cn").rstrip("/"),
            client_id=_env("LOTMI_CLIENT_ID"),
            api_key=_env("LOTMI_API_KEY"),
            db_path=Path(_env("LOTMI_DB_PATH", str(SERVER_ROOT / "data" / "lotmi.db"))),
            inbox_dir=Path(_env("LOTMI_INBOX_DIR", str(SERVER_ROOT / "inbox"))),
            uploads_dir=Path(_env("LOTMI_UPLOADS_DIR", str(SERVER_ROOT / "uploads"))),
            public_base_url=public_base,
            publish_mode=mode,
            request_qps=qps,
            bucket_capacity=_env_int("LOTMI_BUCKET_CAPACITY", 5),
            timeout_seconds=_env_float("LOTMI_TIMEOUT_SECONDS", 15.0),
            max_retries=_env_int("LOTMI_MAX_RETRIES", 3),
            poll_interval_seconds=_env_float("LOTMI_POLL_INTERVAL_SECONDS", 5.0),
            poll_max_attempts=_env_int("LOTMI_POLL_MAX_ATTEMPTS", 60),
            worker_interval_seconds=_env_float("LOTMI_WORKER_INTERVAL_SECONDS", 10.0),
            static_dir=Path(_env("LOTMI_STATIC_DIR", str(Path(__file__).resolve().parent / "static"))),
        )
