# 实现阶段独立审查报告 LOTMI-AUTO-001（API 事实精确更新 · 独立验收）

- **review_report_id**: REVIEW-LOTMI-AUTO-001-APIFIX-v1
- **task_id**: LOTMI-AUTO-001（子任务 #9「精确更新 Lotmi 官方 API 事实进代码库」，owner=engineer-api-fix）
- **review_stage**: IMPLEMENTATION_REVIEW（执行审查 / 独立验收）
- **reviewed_artifact**: `C:/Users/admin/Lotmi/lotmi-auto/`
- **verdict**: **PASS**（无 CRITICAL/HIGH；附 1 项 LOW 改进 + 2 项承接记录）
- **审查日期**: 2026-12-12 GMT+8
- **审查者**: reviewer-apifix（ai-team-workflow v2.1 执行审查 Agent，全新审查者）
- **审查基线**: `knowledge/requirements_design/lotmi-api-console-facts.md`（S1 Redoc / S2 swagger 285 接口）；`knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md`；team-lead 新基址实测 `POST /v3/product/list` → HTTP 400 code3 `Filter: value is required`
- **独立性声明**: 全部结论来自本人亲自逐文件读源码/测试、亲自执行 pytest、亲自 grep 全仓（排除 .venv）；**未采信工程师自述**；未修改任何被审代码；**全程未读取/输出 api-key.env 值**。

---

## A 组 真实 API 事实落代码（逐条证据）

### A1 基址与旧域名残留 —— PASS
- `app/config.py:51` `base_url: str = "https://api-seller.lotmi.cn"` 为默认；`Settings` 无任何 Ozon 基址字段。
- 全仓 grep（排除 .venv/.git/__pycache__，并单独排除 api-key.env）：`api-seller.ozon.ru` 仅出现在 `README.md:7` 的历史说明中（任务允许例外）；运行代码/配置/`.env.example` 零残留。`.env.example:14` 为 `BASE_URL=https://api-seller.lotmi.cn`。

### A2 端点与鉴权 —— PASS
- `app/config.py:58-59`：仓库 `list_warehouses_path="/v2/warehouse/list"` 首选、`list_warehouses_v1_fallback_path="/v1/warehouse/list"` 回退；`app/config.py:169-171 warehouse_paths` 按 [v2, v1] 顺序返回。
- `app/config.py:60 list_products_path="/v3/product/list"`；`app/config.py:63 list_orders_path="/v4/posting/fbs/list"`。
- 双 Header：`app/config.py:141-149 auth_headers()` 返回 `Client-Id` + `Api-Key` + `Content-Type: application/json`；全仓无 OAuth/Bearer/Authorization 鉴权路径（仅 `logging_utils.py:16` 有 Bearer 脱敏正则，非鉴权逻辑）。

### A3 最小合法请求体（真注入，非注释）—— PASS
- `app/api/endpoint_contract.py:126-139 minimal_body()`：仓库 `{"cursor":"","limit":10,"warehouse_ids":[]}`（含 limit，:127）；商品 `{"filter":{"visibility":"ALL"},"last_id":"","limit":100}`（含 filter+last_id，:129）；订单含 `filter.since`/`filter.to`/`limit`/`cursor`（:131-139）。
- 真实调用体确由 `app/api/base.py:124-132 merge_minimal_body()` + `:176-179` 注入 `_request`，调用方参数浅合并覆盖（filter 浅合并，:128-131）。
- 有效断言（非注释、非空壳）：`tests/unit/test_base_and_config.py:62-81` 用 `CapturingAdapter` 捕获真实请求体，断言商品 `last_id=="page-2"`、订单 `cursor=="next"` 且 `"offset" not in body`、`filter.since` 被覆盖而 `to` 保留；`tests/unit/test_endpoint_contract.py:56-79` 断言各必填字段。

### A4 分页字段与总量字段 —— PASS（附 LOW-1）
- 商品请求分页用 `last_id`：`app/api/base.py:251-253`，注释明确「官方商品列表分页字段是 last_id，不是 cursor」；测试 `test_base_and_config.py:72` 断言 `last_id=="page-2"`。
- 订单请求分页用 `cursor`：`app/api/base.py:268-270`，测试 `test_base_and_config.py:78` 断言 `cursor=="next"` 且无 `offset`。
- 总量字段 `total_items`：仅以文字写入 `app/api/endpoint_contract.py:61` 的描述串，全仓无任何代码读取 `total_items`（亦无代码读取已废弃的 `total`），`Page` DTO（`app/domains/common.py:18-21`）只有 items/cursor/has_more、无 total 字段，**无响应侧字段归一化逻辑**。因当前无真实适配器启用（见承接记录 R-2），不破坏 Mock 交付；记为 LOW-1。

### A5 限流头解析 —— PASS
- `app/api/errors.py:197-208`：429 抛 `E_RATE_LIMIT(retryable=True)`，details 写入 `retry_after`（来自 `Retry-After`）与 `ratelimit_remaining`（来自 `Ratelimit-Remaining`），大小写不敏感取值（`:118-123 _header_value`）。
- `app/api/base.py:115-121,203-211`：解析 `Retry-After` 并 `max(backoff, retry_after)` 退避。测试 `tests/unit/test_errors.py:77-87` 双头断言有效。

---

## B 组 错误码语义（审查打回根因，重点）

### B6 404 双语义 —— PASS
- `app/api/errors.py:174-182`：404 且 `payload is None` 或非 Mapping → `E_ADAPTER_PATH`（retryable 默认 False），消息明确「不得判鉴权失败或触发适配器切换」；**不依赖文本猜鉴权**。
- `app/api/errors.py:183-191`：404 + JSON 命中鉴权文本 → `E_AUTH`/`E_IP_WHITELIST`（`:185`注释 code 任意值均以 message 为准）；其他 → `E_NOT_FOUND`。
- 不重试/不切换：`app/api/errors.py:37-41 RETRYABLE_CODES` 不含 `E_ADAPTER_PATH`；`app/api/base.py:196-198` 非 retryable 直接抛；`app/api/factory.py:21-30` 无按错误码切换逻辑。
- 有效断言：`tests/unit/test_errors.py:12-17`（纯文本→E_ADAPTER_PATH）、`:20-24`（纯文本含鉴权字串仍 E_ADAPTER_PATH）、`:27-32`（JSON code=999 仍按文本→E_AUTH）、`:35-39`（JSON 其他→E_NOT_FOUND）；`tests/unit/test_base_and_config.py:37-42` 桩适配器 404 纯文本断言 `adapter.calls==1`。

### B7 鉴权失败按文本、不依赖数字 code=5 —— PASS
- `app/api/errors.py:43-50`：`AUTH_TEXT_MARKERS = ("invalid api-key", "api-key is deactivated", "api-key is missing a required role", IP_WHITELIST_TEXT)`，四类官方文本全覆盖（忽略大小写，`_auth_error_kind:133-138` lower 后子串匹配）。
- IP 白名单单列：`IP_WHITELIST_TEXT="api-key is restricted to specific ip addresses"`（`:44`）优先判定 `E_IP_WHITELIST`（`:134-135`）。
- 全仓 grep 无任何 `code==5` / `code=5` 鉴权判定（命中项均为测试里的数量 5，非错误码）。`_error_code_from_payload:97-115` 解析 code 但 `_auth_error_kind` 不用它判鉴权。
- 有效断言：`tests/unit/test_errors.py:49-63`（三类文本含全大写变体→E_AUTH）、`:66-74`（IP 文本→E_IP_WHITELIST 且不重试）、`:27-32`（code=999→E_AUTH 证明不依赖数字码）。

### B8 401/403 与 retryable 集合 —— PASS
- `app/api/errors.py:193-195`：401/403 命中文本按子类，否则默认 `E_AUTH`。
- `app/api/errors.py:37-41`：retryable 仅 `E_RATE_LIMIT/E_SERVER/E_NETWORK`；`E_IP_WHITELIST` 由 `_raise_auth:141-149` 构造、retryable 默认 False，不重试。
- 有效断言：`tests/unit/test_errors.py:42-46`（403 无文本→E_AUTH 不重试）、`:66-74`（IP 白名单不重试）、`:90-99`（仅 SERVER/RATE 可重试，VALIDATION 不可）。

---

## C 组 既有安全机制未回退

### C9 Mock 默认 + 写接口禁写 —— PASS
- `app/config.py:42 api_provider=ApiProvider.MOCK`；`app/api/factory.py:23-30` 按 provider 返回适配器。
- 写接口禁写证据链：`app/api/client.py:49-53`（基类 create_product/ship_order 抛 E_DRY_RUN）、`app/api/base.py:170-171`（operation=="write" 抛 E_DRY_RUN）、`app/api/adapters/ozon_compat.py:56-64`（覆写仍 E_DRY_RUN）、`app/api/adapters/lotmi_native.py:45-49`（E_ADAPTER_UNSUPPORTED）、REST `app/api/routes.py:124-131`（commit 抛 E_DRY_RUN）、MCP `app/integrations/mcp/server.py:79-84`（commit_change 抛 E_DRY_RUN）。
- 集成断言：`tests/integration/test_rest.py:31-55` 实测 commit→E_DRY_RUN、prepare→dry_run；`tests/integration/test_mcp.py:12-25` 注册 6 工具。

### C10 核心机制逐项确认未被破坏 —— PASS
- 确认闸门：`app/governance/confirmation.py:31-52 canonical()` 五字段（op/target/payload/actor/expires_at）排序序列化、`:55-67 canonical_digest()` HMAC-SHA256 独立密钥、`:216-217` 自批拒绝、`:239-256` 单条 SQL `UPDATE ... WHERE token_hash=? AND status='prepared' AND expires_at>?` 以 rowcount==1 原子消费、`:287-293` 审计；`app/governance/audit.py:35-50` 只存 token_hash（token_id）与摘要，无明文 token。测试 `tests/unit/test_confirmation_gate.py:50-159` + `test_canonical.py:10-27` 逐条断言（重放/并发/过期/篡改/自批/审计绑定）。
- 三态适配器：`app/api/factory.py:21-30`、`app/api/adapters/lotmi_native.py:14-49` 全抛 E_ADAPTER_UNSUPPORTED、明确「阶段 4.5 交付项，不得作为回滚目标」。
- 日志脱敏：`app/logging_utils.py:11-26 redact()` + `:29-41 RedactionFilter`；测试 `tests/unit/test_log_redaction.py:8-20`。
- 限流/退避/熔断：`app/api/base.py:30-112`（TokenBucket / CircuitBreaker / compute_backoff）；测试 `test_rate_limit.py` / `test_backoff.py` 通过。

### C11 密钥明文扫描 —— PASS
- 全仓（排除 .venv/.git/__pycache__/.pytest_cache，排除 api-key.env 本身）UUID 形态字面量仅 1 处：`tests/unit/test_log_redaction.py:9` 的测试占位符 `12345678-1234-1234-1234-123456789abc`；业务代码/配置/文档无真实密钥形态值。未读取 api-key.env 值。

---

## D 组 质量与真实性

### D12 亲自跑 pytest —— PASS
- 命令：`cd C:/Users/admin/Lotmi/lotmi-auto && .venv/Scripts/python.exe -m pytest`（并复跑 `-q`）。
- 真实结果：**43 passed, 1 warning in 1.83s**（工程师自述 43 与本人实测一致）。唯一告警为 starlette/httpx TestClient 弃用告警，无失败/错误。

### D13 测试断言有效性 —— PASS
- A/B 各项均有对应单测且断言有效（非空壳）：错误码 `tests/unit/test_errors.py`（105 行，9 组断言）、契约 `tests/unit/test_endpoint_contract.py`（88 行，含必填字段逐项断言）、真实调用体 `tests/unit/test_base_and_config.py:62-81`（捕获体断言）、404 不重试 `:37-42`、网关 fail-fast `:84-95`。

### D14 probe_readonly.py 改动核实 —— PASS
- `deploy/probe_readonly.py:25 BASE_URL="https://api-seller.lotmi.cn"`、`:26 WAREHOUSE_PATH="/v2/warehouse/list"`（首选路径）、`:27 WAREHOUSE_BODY` 含 `limit:10`（最小合法体）、`:29-34 AUTH_TEXT_MARKERS` 四类文本、`:55-80 classify()` 保留 404 纯文本→E_ADAPTER_PATH 与 IP 白名单单列、405→REACHED_GATEWAY、429→E_RATE_LIMIT。
- 判定文本与 `app/api/errors.py` 语义一致；脚本仅 GET/POST 只读、脱敏输出（`:49-52`）、不切适配器/不写库。**未执行**（与工程师声明一致，本人亦未执行真实探针，遵守用户网络约束）。改动合理、未破坏探针语义。

---

## findings

### F-APIFIX-01 [LOW] `total_items` 事实仅落文档、未落代码；无响应侧字段归一化
- **responsible_agent**: engineer-api-fix（后续阶段 4.5 承接人落实）
- **evidence**: `app/api/endpoint_contract.py:61` 描述串称「总数用 total_items」，但全仓 grep 无任何代码读取 `total_items` 或已废弃的 `total`；`app/domains/common.py:18-21 Page` 无 total 字段；`app/api/base.py` 仅请求侧 `merge_minimal_body`（:124-132），响应由 `errors.py:172 normalize_response` 原样返回 JSON，未把 Lotmi `result.last_id`/`result.total_items` 映射为 Page 的 cursor/总量。
- **impact**: 当前 Mock 模式零影响（fixture 直接返回 items/cursor/has_more）；一旦启用真实适配器，商品列表翻页续传与总量统计将无法从真实信封取数。非本次「事实精确更新」引入的回退（旧代码亦无此归一化）。
- **retest_criteria**: 阶段 4.5 Lotmi 原生适配器落地时，提供一条把 `{"result":{"items":[...],"last_id":"x","total_items":N}}` 归一化为 `{items,cursor,total,has_more}` 的单测，并断言翻页 `last_id` 被回传。

---

## 承接记录（非本次工程师缺陷，不阻塞）

- **R-1 [LOW, 既有]** REST/MCP 错误 HTTP 状态码恒 200（`app/main.py:63-72`），与前一版报告 F-I-02 一致；本次未触碰、不在 A-F 规格范围。
- **R-2 [阶段门槛]** H1（Ozon 兼容）已被事实报告证伪，真实 API 为 Lotmi 原生；`app/api/factory.py:25-27` 的真实适配器仍为指向 lotmi.cn 的 `OzonCompatAdapter`，`LotmiNativeAdapter` 全部抛 E_ADAPTER_UNSUPPORTED。**当前不具备真实联调条件**（与架构 §10 阶段 4.5 一致，非本次更新范围）。

## required_changes

阻塞交付项：**无**（verdict=PASS；无 CRITICAL/HIGH）。

非阻塞改进项：
1. 阶段 4.5 落实 F-APIFIX-01：补 `total_items`/`last_id` 响应侧归一化与翻页单测。
2. 承接 R-2：真实联调前完成 LotmiNativeAdapter 并按新基址/端点/错误码做切换演练。
3. 承接 R-1（可选）：明确或修正错误 HTTP 状态码约定。

## 是否可进入真实联调

**请求/鉴权/错误语义基础已就绪**（新基址可达、双 Header 正确、最小请求体注入、过滤必填、错误按文本判定、限流头解析均已落地并测试通过），但**尚不可直接切换真实适配器联调**——受 R-2 阶段门槛约束：Lotmi 原生适配器未实现，且 F-APIFIX-01 的响应归一化缺失。建议按架构 §10 先完成阶段 4.5 的 LotmiNativeAdapter 与归一化，再做网关放行后的真实联调。

## 待人工事项

1. 卖家后台确认 IP 白名单配置入口与 `<LOCAL_PUBLIC_IP>` 是否已生效/是否动态 IP（承接诊断记录）。
2. 批准阶段 4.5（LotmiNativeAdapter + 响应归一化 + 切换演练）后，方可进入真实联调；保持 `API_PROVIDER=mock` 直至批准。

---
**reviewer 签署**：reviewer-apifix ｜ **verdict**：PASS ｜ **日期**：2026-12-12 GMT+8
