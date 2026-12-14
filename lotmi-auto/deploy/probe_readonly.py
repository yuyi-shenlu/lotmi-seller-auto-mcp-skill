"""只读联调探针 H1/H2/H3（架构 v2.1 §8）。

铁律：
- 只读：仅对已知只读端点发 POST / GET，不发任何写请求；
- 无副作用：不修改配置、不切换适配器、不写数据库；
- 不输出密钥：Header 从 api-key.env 读取，响应体做脱敏后再打印。

判据（与 app/api/errors.py 的 404 双语义一致）：
- H1：POST /v2/warehouse/list 返回 200 JSON -> Lotmi 兼容适配器可用；
- H2：404 + JSON message 命中官方鉴权文本 -> 鉴权失败（不依赖数字 code）；其他按 H1/环境判定；
- H3：GET 已知端点得 405 空体 = 抵达 Lotmi 网关；404 纯文本 = 未抵达（代理/路径异常）。
  同时对比 trust_env=False（等价 curl --noproxy '*'）与默认走系统代理，判断通道。
- 404 纯文本一律记为 E_ADAPTER_PATH（探针无效·环境异常），不判 H1=false、不触发切换。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

ENV_FILE = Path(__file__).resolve().parents[2] / "api-key.env"
BASE_URL = "https://api-seller.lotmi.cn"
WAREHOUSE_PATH = "/v2/warehouse/list"
WAREHOUSE_BODY = {"cursor": "", "limit": 10, "warehouse_ids": []}
SELLER_INFO_CANDIDATES = ["/v1/seller/info", "/v1/seller/api/getSellerInfo"]
AUTH_TEXT_MARKERS = (
    "invalid api-key",
    "api-key is deactivated",
    "api-key is missing a required role",
    "api-key is restricted to specific ip addresses",
)
TIMEOUT = 12.0
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
LONGNUM_RE = re.compile(r"\b\d{6,}\b")


def load_creds() -> tuple[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip().upper()] = value.strip()
    return values.get("CLIENT_ID", ""), values.get("API_KEY", "")


def redact(text: str) -> str:
    text = UUID_RE.sub("<uuid-redacted>", text)
    text = LONGNUM_RE.sub("<num-redacted>", text)
    return text[:400]


def classify(status: int, body: str) -> str:
    stripped = body.strip()
    try:
        payload = json.loads(stripped)
    except (ValueError, TypeError):
        payload = None
    if status == 404:
        if not isinstance(payload, dict):
            return "E_ADAPTER_PATH(404纯文本=未抵达网关/探针无效)"
        message = str(payload.get("message", payload.get("error", ""))).lower()
        if "api-key is restricted to specific ip addresses" in message:
            return "E_IP_WHITELIST(IP 白名单限制)"
        if any(marker in message for marker in AUTH_TEXT_MARKERS):
            return "E_AUTH(鉴权失败)"
        return "E_NOT_FOUND(业务不存在)"
    if 200 <= status < 300:
        return "OK(200 JSON=接口可达且鉴权通过)"
    if status in (401, 403):
        return "E_AUTH(鉴权失败)"
    if status == 429:
        return "E_RATE_LIMIT(限流)"
    if status == 405:
        return "REACHED_GATEWAY(405=抵达Lotmi网关，动词不被允许)"
    if 500 <= status < 600:
        return "E_SERVER"
    return f"OTHER({status})"


def probe(trust_env: bool, label: str) -> dict:
    client_id, api_key = load_creds()
    headers = {"Client-Id": client_id, "Api-Key": api_key, "Content-Type": "application/json"}
    out: dict = {"channel": label}
    with httpx.Client(trust_env=trust_env, timeout=TIMEOUT) as client:
        # H3 通道判别：GET 已知端点，看是否 405（抵达网关）
        try:
            resp = client.get(BASE_URL + WAREHOUSE_PATH)
            out["h3_get"] = {
                "status": resp.status_code,
                "verdict": classify(resp.status_code, resp.text),
                "body": redact(resp.text),
            }
        except Exception as exc:  # 网络异常不打印完整信息，避免携带 URL/header
            out["h3_get"] = {"status": None, "verdict": "E_NETWORK", "body": type(exc).__name__}

        # H1/H2：POST 只读端点，双 Header 鉴权
        try:
            resp = client.post(BASE_URL + WAREHOUSE_PATH, headers=headers, json=WAREHOUSE_BODY)
            out["h1_post"] = {
                "status": resp.status_code,
                "verdict": classify(resp.status_code, resp.text),
                "body": redact(resp.text),
            }
        except Exception as exc:
            out["h1_post"] = {"status": None, "verdict": "E_NETWORK", "body": type(exc).__name__}
    return out


def main() -> None:
    client_id, api_key = load_creds()
    print("=== 凭证结构（不显示值）===")
    print(f"CLIENT_ID={'SET' if client_id else 'EMPTY'} (digits={client_id.isdigit()})")
    print(f"API_KEY={'SET' if api_key else 'EMPTY'} (len={len(api_key)})")
    print("=== H3 通道对比 + H1/H2 只读探针 ===")
    for trust_env, label in ((False, "noproxy(直连)"), (True, "system-proxy(系统代理)")):
        result = probe(trust_env, label)
        print(f"\n-- {result['channel']} --")
        for key in ("h3_get", "h1_post"):
            item = result[key]
            print(f"  {key}: status={item['status']} verdict={item['verdict']}")
            print(f"        body={item['body']}")
    print("\n=== 提示 ===")
    print("若两通道均为 404 纯文本 -> 请求未抵达 Lotmi 网关，判 E_ADAPTER_PATH，保持 Mock，不切换真实适配器。")
    print("若出现 405(GET) -> 已抵达网关；再据 POST 结果判 H1/H2。")


if __name__ == "__main__":
    main()
