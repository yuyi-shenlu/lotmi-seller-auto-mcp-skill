"""提交前预检：任一阻塞项不过就不发写请求。

预检是「建错商品」与「币种类 400」的唯一硬拦截，所以宁可多打几次只读上游，也不在写请求上试错。
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping
from urllib.parse import urlparse

import httpx

from . import options
from .config import REAL, ConfigurationError
from .lotmi_client import LotmiClient, LotmiError
from .payload import NAME_MAX_LEN, TYPE_ATTRIBUTE_ID
from .store import Store

KEY_EXPIRY_WARNING = timedelta(days=7)
IMAGE_PROBE_TIMEOUT = 10.0


class PreflightError(RuntimeError):
    """预检无法进行（凭证缺失、账户币种读不到等）。"""


@dataclass(frozen=True)
class PreflightIssue:
    code: str
    field: str
    message: str
    blocking: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "field": self.field,
            "message": self.message,
            "blocking": self.blocking,
        }


@dataclass(frozen=True)
class ImageProbeResult:
    ok: bool
    reason: str


ImageProbe = Callable[[str], ImageProbeResult]


def default_image_probe(url: str) -> ImageProbeResult:
    """无认证 GET：Lotmi 侧下载图片时不带任何凭证，本地必须用同样方式自检。"""
    try:
        with httpx.Client(timeout=IMAGE_PROBE_TIMEOUT, follow_redirects=True) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        return ImageProbeResult(False, f"GET 失败：{type(exc).__name__}")
    if response.status_code != 200:
        return ImageProbeResult(False, f"HTTP {response.status_code}")
    content_type = response.headers.get("content-type", "")
    if not content_type.lower().startswith("image/"):
        return ImageProbeResult(False, f"Content-Type 非 image/*（{content_type or '空'}）")
    if len(response.content) <= 0:
        return ImageProbeResult(False, "响应体为空")
    return ImageProbeResult(True, "ok")


def resolve_account_currency(client: LotmiClient) -> str:
    """账户币种是 currency_code 的唯一来源——官方要求与个人中心设置一致，否则报错。"""
    try:
        payload = client.seller_info()
    except (LotmiError, ConfigurationError) as exc:
        raise PreflightError(f"读取账户信息失败：{exc}") from exc
    company = payload.get("company") if isinstance(payload, Mapping) else None
    currency = str((company or {}).get("currency") or "").strip().upper()
    if not currency:
        raise PreflightError("账户信息缺少 company.currency")
    return currency


def _parse_expires_at(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _check_category(
    item: Mapping[str, Any], client: LotmiClient, store: Store, issues: list[PreflightIssue]
) -> None:
    category_id = int(item["description_category_id"])
    type_id = int(item["type_id"])
    try:
        entries = options.category_options(client, store)
    except (LotmiError, ConfigurationError) as exc:
        issues.append(
            PreflightIssue("options_unavailable", "category", f"类目树读取失败：{exc}")
        )
        return
    match = next(
        (
            entry
            for entry in entries
            if entry["description_category_id"] == category_id and entry["type_id"] == type_id
        ),
        None,
    )
    if match is None:
        issues.append(
            PreflightIssue(
                "category_not_found",
                "description_category_id",
                f"类目/类型组合不存在：{category_id}/{type_id}",
            )
        )
        return
    if match["disabled"]:
        issues.append(
            PreflightIssue(
                "category_disabled",
                "description_category_id",
                f"类目不可创建商品：{match['category_path']} / {match['type_name']}",
            )
        )


def _check_required_attributes(
    item: Mapping[str, Any], client: LotmiClient, store: Store, issues: list[PreflightIssue]
) -> None:
    try:
        attributes = options.category_attributes(
            client,
            store,
            category_id=int(item["description_category_id"]),
            type_id=int(item["type_id"]),
        )
    except (LotmiError, ConfigurationError) as exc:
        issues.append(
            PreflightIssue("options_unavailable", "attributes", f"类目属性读取失败：{exc}")
        )
        return
    provided = {int(entry.get("id") or 0) for entry in item.get("attributes") or []}
    for attribute in attributes:
        if not attribute.get("is_required"):
            continue
        attr_id = int(attribute["id"])
        if attr_id in provided:
            continue
        # 官方：传了 type_id 就不必再写 id=8229 的属性
        if attr_id == TYPE_ATTRIBUTE_ID and int(item["type_id"]) > 0:
            continue
        issues.append(
            PreflightIssue(
                "required_attribute_missing",
                f"attributes[{attr_id}]",
                f"缺少必填属性 {attr_id}（{attribute.get('name') or '未命名'}）",
            )
        )


def _check_currency(
    item: Mapping[str, Any], client: LotmiClient, issues: list[PreflightIssue]
) -> None:
    try:
        account_currency = resolve_account_currency(client)
    except PreflightError as exc:
        issues.append(PreflightIssue("currency_unavailable", "currency_code", str(exc)))
        return
    if str(item.get("currency_code") or "").upper() != account_currency:
        issues.append(
            PreflightIssue(
                "currency_mismatch",
                "currency_code",
                f"币种与账户不一致：payload={item.get('currency_code')} 账户={account_currency}",
            )
        )


def _check_quota(
    client: LotmiClient, issues: list[PreflightIssue], items_count: int
) -> None:
    try:
        payload = client.upload_quota()
    except (LotmiError, ConfigurationError) as exc:
        issues.append(PreflightIssue("quota_unavailable", "quota", f"配额读取失败：{exc}"))
        return
    for field in ("daily_create", "total"):
        bucket = payload.get(field) if isinstance(payload, Mapping) else None
        if not isinstance(bucket, Mapping):
            continue
        limit = bucket.get("limit")
        usage = bucket.get("usage")
        if not isinstance(limit, int) or not isinstance(usage, int):
            continue
        if limit < 0:
            continue
        if usage + items_count > limit:
            issues.append(
                PreflightIssue(
                    "quota_exhausted",
                    field,
                    f"{field} 配额不足：已用 {usage} + 本次 {items_count} > 上限 {limit}",
                )
            )


def _check_key_expiry(client: LotmiClient, issues: list[PreflightIssue]) -> None:
    try:
        payload = client.roles()
    except (LotmiError, ConfigurationError) as exc:
        issues.append(PreflightIssue("roles_unavailable", "api_key", f"密钥信息读取失败：{exc}"))
        return
    expires_at = _parse_expires_at(
        payload.get("expires_at") if isinstance(payload, Mapping) else None
    )
    if expires_at is None:
        issues.append(
            PreflightIssue("key_expiry_unknown", "api_key", "无法解析 /v1/roles 的 expires_at")
        )
        return
    now = datetime.now(timezone.utc)
    if expires_at <= now:
        issues.append(
            PreflightIssue("key_expired", "api_key", f"密钥已于 {expires_at.isoformat()} 过期")
        )
    elif expires_at - now <= KEY_EXPIRY_WARNING:
        issues.append(
            PreflightIssue(
                "key_expiring",
                "api_key",
                f"密钥将于 {expires_at.isoformat()} 到期，请尽快续期",
                blocking=False,
            )
        )


def _check_item_shape(item: Mapping[str, Any], issues: list[PreflightIssue]) -> None:
    name = str(item.get("name") or "")
    if len(name) > NAME_MAX_LEN:
        issues.append(
            PreflightIssue(
                "name_too_long", "name", f"name 超长（{len(name)}/{NAME_MAX_LEN}）"
            )
        )
    for field in ("depth", "width", "height", "weight"):
        value = item.get(field)
        if not isinstance(value, int) or value <= 0:
            issues.append(
                PreflightIssue("dimension_invalid", field, f"{field} 必须为正整数（当前 {value}）")
            )


def _check_images(
    item: Mapping[str, Any], image_probe: ImageProbe, issues: list[PreflightIssue]
) -> None:
    for url in item.get("images") or []:
        result = image_probe(url)
        if not result.ok:
            issues.append(
                PreflightIssue(
                    "image_unreachable", "images", f"图片不可达：{url}（{result.reason}）"
                )
            )


def _host_of(url: Any) -> str:
    try:
        return (urlparse(str(url)).hostname or "").strip().lower()
    except ValueError:
        return ""


def is_non_public_host(host: str) -> bool:
    """回环 / 私有 / 链路本地 / 未指定地址一律视为非公网（Lotmi 下载不到图片）。

    域名不做 DNS 解析（避免外部依赖与阻塞）；只按字面量与 IP 段判定。
    """
    name = str(host or "").strip().strip("[]").lower()
    if not name:
        return True
    if name == "localhost" or name.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return False
    return bool(
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_unspecified
    )


def _check_public_image_hosts(
    item: Mapping[str, Any], publish_mode: str | None, issues: list[PreflightIssue]
) -> None:
    """图片基址必须是公网可达地址。

    `real` 模式下**阻塞**（否则预检在本机自洽通过、真实提交才暴露 all_image_failed）；
    其余模式（含 dry_run）只告警。
    """
    blocking = publish_mode == REAL
    seen: set[str] = set()
    for url in item.get("images") or []:
        host = _host_of(url)
        if host in seen:
            continue
        seen.add(host)
        if is_non_public_host(host):
            issues.append(
                PreflightIssue(
                    "image_base_not_public",
                    "images",
                    f"图片基址非公网可达（Lotmi 无法下载）：host={host or '空'}",
                    blocking=blocking,
                )
            )


def run_preflight(
    *,
    item: Mapping[str, Any],
    client: LotmiClient,
    store: Store,
    image_probe: ImageProbe | None = None,
    items_count: int = 1,
    publish_mode: str | None = None,
) -> list[PreflightIssue]:
    issues: list[PreflightIssue] = []
    probe = image_probe or default_image_probe
    _check_item_shape(item, issues)
    _check_category(item, client, store, issues)
    _check_required_attributes(item, client, store, issues)
    _check_currency(item, client, issues)
    _check_quota(client, issues, items_count)
    _check_key_expiry(client, issues)
    _check_public_image_hosts(item, publish_mode, issues)
    _check_images(item, probe, issues)
    return issues


def blocking_issues(issues: list[PreflightIssue]) -> list[PreflightIssue]:
    return [issue for issue in issues if issue.blocking]
