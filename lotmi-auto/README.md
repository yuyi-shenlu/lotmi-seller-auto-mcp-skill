# Lotmi Auto · 阶段 1-3（只读 MVP + 安全闸门）+ 真实只读联调

默认 `API_PROVIDER=mock`，**零写操作、不触网、无需真实凭证**。所有看板数据均为演示数据/Mock，不得用于经营决策、对账或对外展示为实时数据。

## 官方 API 事实（2026-12-12 实查官方文档）

- 基址：`https://api-seller.lotmi.cn`（旧 `api-seller.ozon.ru` 不是 Lotmi 官方地址，仅作历史说明）。
- 鉴权：`Client-Id` + `Api-Key` 双 Header + `Content-Type: application/json`，无 OAuth/Bearer。密钥有效期 **3 个月**，到期需在个人中心「设置 → 卖家 API」重新生成；可通过 `POST /v1/roles` 的 `expires_at` 查询到期时间。
- IP 白名单：密钥编辑页「允许网络」以 CIDR 填写许可地址；非许可来源返回 `Api-Key is restricted to specific IP addresses`，代码中归一化为 `E_IP_WHITELIST`。
- 错误体：`rpcStatus{code:integer,message,details}`。官方只给错误文本，**未确认鉴权失败的数字 code**；代码按文本判定，不依赖 code=5。相关文本包括 `Invalid Api-Key, please check the key and try again`、`Api-key is deactivated, use another one or generate a new one`、`Api-Key is missing a required role for a method`、`Api-Key is restricted to specific IP addresses`。
- HTTP 语义：403 拒绝访问、400 参数有误、404 未找到、409 冲突、500 内部错误；429 限流并带 `Ratelimit-Remaining` / `Retry-After`（仅 429 返回）。默认同一 Client ID 每秒最多 50 请求，代码侧 `REQUEST_QPS` 默认 50，可用环境变量下调。

## 本地运行

```bash
cd C:/Users/admin/Lotmi/lotmi-auto
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/`。验证接口：

```bash
curl http://127.0.0.1:8000/api/health
curl "http://127.0.0.1:8000/api/dashboard?limit=5"
```

## 切换 Mock / 真实

- Mock：`API_PROVIDER=mock`（默认）。
- `API_PROVIDER=ozon_compat`：现应理解为 **Lotmi 兼容适配器**（沿用 Ozon 风格的 POST + JSON 路径），基址为上述 lotmi.cn；真实**只读**只需 `CLIENT_ID` / `API_KEY`，无需 `CONFIRM_SIGNING_KEY`。写操作（阶段 5）的确认闸门 prepare/commit 才需要独立的 `CONFIRM_SIGNING_KEY`。真实只读联调已实测通过（商品/仓库/卖家/订单均 HTTP 200），可按运维流程切换；写接口仍默认禁写（阶段 5 单独立项 + 人工批准）。
- Lotmi 原生：`API_PROVIDER=lotmi_native`，当前所有方法抛 `E_ADAPTER_UNSUPPORTED`；阶段 4.5 完成前不得作为回滚目标。

真实只读端点默认版本：仓库 `/v2/warehouse/list`（v1 实测新基址 404 纯文本，仅作可配置回退）、商品 `/v3/product/list`（必须带 `filter`，分页用 `last_id`，总数用 `result.total_items`）、订单 `/v4/posting/fbs/list`（`filter` + `limit` 必填，`filter.since` / `filter.to` 必填 ISO8601，分页用 `cursor`）、卖家信息主候选 `/v1/seller/info`（HTTP 200，顶层 `company`/`subscription`/`ratings`）；回退 `/v1/seller/api/getSellerInfo` 实测 404 纯文本、确认无效。所有路径均可通过环境变量覆盖，见 `.env.example`。

配置从上一级 `C:/Users/admin/Lotmi/api-key.env` 读取；只读模式只需 `CLIENT_ID`、`API_KEY`，写操作另需 `CONFIRM_SIGNING_KEY`。环境变量名同名可覆盖。缺失字段只报字段名，不打印值。

## 真实只读联调

已完成只读联调验证（HTTP 200，密钥/IP 白名单均生效），可按下列方式启动真实模式：

```bash
cd C:/Users/admin/Lotmi/lotmi-auto
API_PROVIDER=ozon_compat .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 真实只读凭证在上一级 `api-key.env` 配置 `CLIENT_ID` / `API_KEY`（或用同名环境变量覆盖）即可启动；**无需 `CONFIRM_SIGNING_KEY`**，该密钥只在写操作（阶段 5）确认闸门 prepare/commit 时才要求，且启动时不再读取。缺省不打印任何值。启动日志会输出 `data_mode=live provider=ozon_compat`，`GET /api/health` 返回 `data_mode: "live"`。
- 已真实验证的只读接口摘要（脱敏描述）：
  - `POST /v3/product/list`：`result.items` 返回商品，`result.total_items` / `result.total` 为 **41 SKU**，分页游标为 `result.last_id`；`offer_id`、`sku`、`has_fbo_stocks`、`has_fbs_stocks`、`archived` 已映射到内部 DTO。
  - `POST /v2/warehouse/list`：顶层 `warehouses` 数组（无分页信封），包含 **OGL物流** 仓库及 `address_info.address` / `address_info.utc`。
  - `POST /v1/seller/info`：HTTP 200，顶层 `company`/`subscription`/`ratings`（无 result 信封）；卖家名 Wild path、订阅 PREMIUM，已归一化为内部 SellerDTO 字段（真实响应无 `created_at`，保持空串）。
  - `POST /v4/posting/fbs/list`：HTTP 200，顶层 `postings`/`cursor`/`has_next`（无 `result` 信封、无 `total`）；订单 v4 顶层 `postings` 已实测，归一化已适配顶层优先并兼容 `result.postings`，`has_next` 映射到 `Page.has_more`，无 `total` 时保持 `None` 不臆造。
- 响应归一化位于 `app/api/normalize.py`，为纯函数；Mock 内部结构（含卖家 fixture）原样透传，Mock 看板不受影响。
- 安全边界：真实模式**仍禁止一切写操作**，写方法与 `POST /api/changes/commit` 继续返回 `E_DRY_RUN`；密钥有效期 **3 个月**，到期需重新生成；调用来源 IP 必须在密钥的 CIDR 白名单内，否则返回 `E_IP_WHITELIST`；`404` 纯文本判 `E_ADAPTER_PATH`，不触发适配器切换。限流（默认 50 QPS，可调）、退避、熔断、日志脱敏均保留。

## 测试

```bash
.venv/Scripts/python.exe -m pytest -q
```

覆盖：404 双语义、官方鉴权文本与 IP 白名单分类、429 头信息、限流/退避/脱敏、端点契约与最小合法请求体、canonical 摘要确定性、确认闸门四类场景（重放/并发/过期/篡改）、Mock 看板端到端、REST 只读与写禁写。集成测试全部 Mock，不跑真实 API 探针。

## MCP / Skill

- MCP：`python -m app.integrations.mcp.server`，协议 2025-11-25 起步，默认 Streamable HTTP。
- Skill：`app/integrations/skill/` 下每工具一个 `SKILL.md`，人工复制到本地 skill 目录，不自动安装。

## 安全须知

- 写接口 `create_product` / `ship_order` 及 REST `POST /api/changes/commit` 默认返回 `E_DRY_RUN`；
- 确认令牌仅返回一次，服务端只存 token 哈希与摘要；签名密钥独立，不复用 Api-Key；
- 提议人不得自批，commit 需确认人身份 + 二次凭据；原子消费影响行数必须为 1；
- 404 纯文本判 `E_ADAPTER_PATH`（探针无效·环境异常），不判鉴权失败、不触发适配器切换；
- 日志对所有 header/UUID/token 形态脱敏；禁止把密钥写入代码、文档或对话。
