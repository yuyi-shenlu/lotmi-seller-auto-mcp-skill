"""结构化日志脱敏过滤器。

对 header、UUID、token、长十六进制串统一替换为 ***；日志中禁止出现密钥明文。
"""

from __future__ import annotations

import logging
import re

_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_KV_RE = re.compile(
    r"(?i)\b(client[-_ ]?id|api[-_ ]?key|authorization|confirm[-_ ]?credential|confirm[-_ ]?token|token)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-+/=]+")
_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")


def redact(text: object) -> str:
    value = "" if text is None else str(text)
    value = _KV_RE.sub(r"\1\2***", value)
    value = _BEARER_RE.sub("Bearer ***", value)
    value = _UUID_RE.sub("***", value)
    value = _LONG_HEX_RE.sub("***", value)
    return value


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            # 先格式化，再整体脱敏，避免 args 中残留敏感值
            rendered = redact(record.getMessage())
            record.msg = rendered
            record.args = ()
            if record.exc_text:
                record.exc_text = redact(record.exc_text)
        except Exception:
            record.msg = "***"
            record.args = ()
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(RedactionFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
