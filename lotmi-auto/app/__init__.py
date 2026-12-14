"""Lotmi 自动化系统应用包。

安全约束：本包不得读取、打印或记录任何密钥明文；所有敏感字段通过
pydantic-settings 的 SecretStr 承载。
"""

__version__ = "0.1.0"
