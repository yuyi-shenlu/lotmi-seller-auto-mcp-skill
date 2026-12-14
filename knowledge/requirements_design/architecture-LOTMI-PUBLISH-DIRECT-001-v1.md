# 架构文档 LOTMI-PUBLISH-DIRECT-001

## 元信息

- **doc_id**: `ARCH-LOTMI-PUBLISH-DIRECT-001-v1`
- **version**: `v1.0`
- **status**: PENDING_REVIEW
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **owner**: architect Agent
- **reviewers**: execution_reviewer, human
- **created_at**: 2026-12-12T16:40:00+08:00
- **approved_at**: （待审批）

---

## 1. 需求摘要

草稿箱点「发布」后，由**脱离 agent 会话的独立常驻进程**直接调用 Lotmi 写接口真实创建商品（1–10 件试水），链路**旁路**项目安全闸门（ConfirmationGate / ApprovalVerifier / ALLOW_REAL_WRITE / 独立二次确认），结果与失败原因回写草稿表。

成功后长什么样：WorkBuddy 草稿箱点「发布」→ 守护进程拾取 → 预检（类目/属性/币种/图片/配额）→ 真实 `POST /v3/product/import` → 拿 `task_id` → 轮询 `/v1/product/import/info` → 「发布结果」写入 task_id 与逐项 status/错误码 → 成功项 `审核状态` 回写 `PUBLISHED`。失败不静默、不无限重试。

**本次架构已证伪任务卡的三项前置假设**（类目占位值无效、币种不匹配、payload 缺必填属性），见 §2/§7。**在 §9 Step 0 的五项人工输入到位前，不得声称可发布。**

---

## 2. 基线诊断依据（门禁 A — 强制章节）

### 诊断来源列表

| # | 来源 | 类型 | 关键发现 |
|---|------|------|---------|
| 1 | `knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md` | 探针记录 | H1(Ozon 兼容)证伪；基址 `api-seller.lotmi.cn`；错误信封 `{"code":3,"message":...}`；鉴权失败是文本；白名单 IP `<LOCAL_PUBLIC_IP>/32` |
| 2 | `knowledge/execution_records/trial-listing-first-dryrun-20261212.md` | 试跑记录 | 全链路 dry-run 跑通，零真实写 |
| 3 | `knowledge/requirements_design/lotmi-api-console-facts.md` | 事实基线 | 285 接口；**仅只读端点已核对，写端点未核对** |
| 4 | `HANDOVER.md` §5/§6/§8 | 交接文档 | watcher 会话级生命周期；六条件解锁；七项工程遗留 |
| 5 | `88676207/lotmi-swagger-parsed.json`（2.35 MB / 285 path，2026-12-12 09:12 浏览器缓存） | **官方 OpenAPI 3.0 原始件** | **本次写端点契约核对的唯一事实源**；命令行直抓 `docs.lotmi.cn` 被 Antibot 403 挑战页拦截（`?__rr=N` 重定向循环），改用本地缓存件 |
| 6 | 本次只读实测（`api-seller.lotmi.cn`，双 Header） | **实测探针** | `/v1/seller/info` 200、`/v1/description-category/tree` 200、`/v1/description-category/attribute` 200、`/v4/product/info/limit` 200、`/v1/product/import/info` 400（`task_id` 必须 >0） |
| 7 | 本次独立进程实测（WorkBuddy DB 脚本） | **实测探针** | 非 agent 会话可读草稿表；但 stdout 为 GBK；`python3` 是 Store stub |
| 8 | 代码事实（`base.py` / `client.py` / `ozon_compat.py` / `lotmi_native.py` / `batch_gate.py` / `submitter.py` / `batch_builder.py` / `config.py`） | 代码核验 | 见下 |
| 9 | `pytest -q` 实跑 | 基线 | **145 passed**，全绿 |

### 核心结论

**现有链路缺的不是「一个开关」，而是四层能力。**（a）**传输层**：`ApiBase._request` 对 `operation=="write"` 硬拦截抛 `E_DRY_RUN`，`SellerApiClient.create_product` 与两个适配器的 `create_product` 均为占位抛错——真实写从未被实现过，闸门只是最后一道锁。（b）**契约层**：`batch_builder` 的 14 字段 payload 与官方 schema 存在**三处实质不符**（缺必填 `attributes`、多出官方不存在的顶层 `brand`、`currency_code` 值与账户币种冲突），即使拆掉闸门也会被上游 400 拒绝。（c）**数据层**：草稿表的类目/类型是演示占位值，经实时类目树核验**根本不存在**；且目标类目有 5 个必填属性，草稿表无对应字段。（d）**运行时层**：watcher 依赖 agent 会话存活、硬编码 WorkBuddy 版本路径、硬编码 `python3`（本机为不可用的 Store stub）、且子进程编码未固定（默认 GBK）。

**为什么「关个开关」不成立**：闸门（BatchGate/ConfirmationGate/ApprovalVerifier/ALLOW_REAL_WRITE）位于 `BatchSubmitter.submit(unlocked=...)` 之上，`unlocked=False` 恒返回 dry-run 标记、**根本不触碰 client 写方法**。即使把 `ALLOW_REAL_WRITE` 置 true 并注入一个恒返回 True 的 ApprovalVerifier，请求也到不了 HTTP——`ApiBase._request` 会先抛 `E_DRY_RUN`。反之，绕过闸门直连 client 也不通：适配器 `create_product` 是抛错占位。**闸门与写实现是两道独立的锁，本次要同时拆/建。**

**结论：必须「旁路闸门 + 新建写通道 + 重建 payload 映射 + 修正草稿数据」四件事一起做，且类目/属性/币种/图片四项数据缺口必须由人类补齐。**

---

## 3. 架构总览

一句话：**在既有只读链路旁新增一条「直连写」通道与一个 Windows 常驻守护进程，闸门代码原样保留、仅发布链路不经过它。**

```mermaid
graph TD
    A[WorkBuddy 草稿箱<br/>点发布] -->|写 发布请求 字段| B[(云端草稿表<br/>jtshVF4CP3e9wodUdO8b5P)]
    D[守护进程<br/>Windows 计划任务] -->|wbipc 命名管道<br/>query_database_record.py| B
    D --> E[Preflight 预检]
    E -->|类目树/属性/配额/币种<br/>图片 HEAD| F[Lotmi 只读 API]
    E -->|任一不过| G[写 发布结果=阻塞原因<br/>发布请求=DONE ❌]
    E -->|通过| H[DirectPublisher<br/>旁路闸门]
    H -->|POST /v3/product/import| I[Lotmi 写 API]
    I -->|task_id| J[StatusTracker<br/>轮询 /v1/product/import/info]
    J -->|imported| K[回写 审核状态=PUBLISHED<br/>发布结果=task_id+逐项]
    J -->|failed| G
    K --> B
    G --> B
```

关键流向：草稿表读写**全部经 WorkBuddy 宿主 IPC**（不是直连数据库）；Lotmi 侧只读端点用于预检，写端点仅一个 `/v3/product/import`。

---

## 4. 模块职责

| 模块 | 职责 | 输入 | 输出 | 状态 |
|------|------|------|------|------|
| `deploy/publish_daemon.py` | 常驻轮询、单实例锁、崩溃自愈、日志/状态文件、WorkBuddy 脚本桥 | 草稿表记录 | 发布结果回写 | **新增**（替换 watcher 角色） |
| `deploy/wb_bridge.py` | 解析 WorkBuddy 脚本目录、注入 `PYTHONIOENCODING=utf-8`、调用 query/update | 脚本名 + payload | 解析后 JSON | **新增** |
| `app/listing/orchestration/direct_publisher.py` | 预检 + 直连写 + task_id 轮询 + 结果归并；**不引用 BatchGate/ConfirmationGate** | DraftItem + TableRow | `PublishOutcome` | **新增** |
| `app/listing/orchestration/preflight.py` | 类目/类型存在性、必填属性齐备、账户币种一致、图片公网可达、配额余量 | payload + 只读 client | 通过 / 阻塞原因列表 | **新增** |
| `app/api/base.py` | `_request` 增加 `write_policy` 门（**默认 deny**，行为不变）；新增保真错误分支 | — | — | **修改** |
| `app/api/adapters/ozon_compat.py` | `create_product` 改为走 `_request("create_product", ...)`（默认策略下仍抛 `E_DRY_RUN`）；新增 `import_info` / `category_tree` / `category_attribute` / `product_info_limit` 方法 | — | — | **修改** |
| `app/api/errors.py` | 400 分支保留上游 `rpcStatus{code,message,details}` 到 `AppError.details` | — | — | **修改** |
| `app/listing/orchestration/batch_builder.py` | `attributes` 恒输出；删除顶层 `brand`（改走 attribute id=31）；`currency_code` 由账户币种决定 | — | — | **修改** |
| `app/listing/orchestration/status_tracker.py` | 去 `dry_run:True` 硬编码；错误码优先匹配 `errors[].code`；补 `product_id`/`description` | — | — | **修改** |
| `app/config.py` | 新增 `publish_mode`(real/dry_run)、`wb_db_scripts_dir`、`write_allowlist` | — | — | **修改** |
| `app/governance/*`、`batch_gate.py`、`submitter.py` | **不动**。REST/MCP 的 `/api/changes/*` 保持禁写 | — | — | **复用** |
| `deploy/listing_publish_watcher.py` | 保留为 dry-run 演示脚本，**不再作为发布入口** | — | — | **复用/冻结** |

---

## 5. 接口与数据契约

### 5.1 官方写端点（**已对 swagger 核实**）

`POST https://api-seller.lotmi.cn/v3/product/import` — `ProductAPI_ImportProductsV3`「创建或更新商品」
请求体 `{"items":[<v3ImportProductsRequestItem>]}`（`requestBody.required=true`），单次 ≤100 件。
响应 200 `{"result":{"task_id":<int>}}`；400/403/404/409/500 均为 `rpcStatus`；429 带 `Item-Retry-After` / `Item-Rate-Limit-Remaining`。

**语义关键**：该方法是 **create-or-update，以 `offer_id` 为幂等键**——重复提交同一 `offer_id` 是更新而非重复创建。这是写路径重试安全性的基础。

`v3ImportProductsRequestItem` 官方 `required`（14 项）：
`attributes, description_category_id, depth, dimension_unit, height, images, name, offer_id, price, type_id, vat, weight, weight_unit, width`
（`currency_code`、`barcode`、`old_price`、`primary_image`、`color_image`、`complex_attributes`、`promotions`、`pdf_list`、`geo_names`、`service_type`、`new_description_category_id` 均为可选）

### 5.2 `batch_builder.build_import_item` 现状 vs 官方 schema 差异（**逐字段核对**）

| 字段 | 官方 | 本地现状 | 判定 |
|------|------|---------|------|
| `name` | string，错误表 `name_too_long`=**255** | `draft.name_ru`，`TITLE_MAX_LEN=255` | ✅ 一致（字段描述写 500，错误表 255，本地取 255 正确） |
| `offer_id` | string ≤50 | `row.offer_id`，`OFFER_ID_MAX_LEN=50` | ✅ |
| `description_category_id` / `type_id` | **integer(int64)** | `TableRow` 已转 `int` | ✅ 类型一致；**值无效**（见 §7 H5） |
| `depth`/`width`/`height`/`weight` | **integer(int32)**，不得为 0 | `TableRow` 已转 `int`，校验 >0 | ✅ |
| `dimension_unit` / `weight_unit` | string，mm/cm/in、g/kg/lb | 同 | ✅ |
| `price` / `vat` | **string**；vat ∈ {0,0.05,0.07,0.1,0.2,0.22} | `str`；`VAT_VALUES` 同集合 | ✅ |
| `images` | array[string]，≤30（传 `primary_image` 时 ≤29），JPG/PNG，公网可达**且无需授权** | `MIN/MAX_IMAGES=1..30`，扩展名 .jpg/.jpeg/.png | ✅ 上限一致；**来源为 Mock，URL 不可达** |
| `attributes` | **必填** | **仅 `if attributes:` 时才写入** | ❌ **缺陷 1**：空则缺键 → 400 |
| `currency_code` | 可选，但**必须与个人中心币种一致，否则报错** | 恒写 `RUB`（默认） | ❌ **缺陷 2**：账户实测 `CNY` |
| `brand` | **官方无此顶层字段** | `item["brand"]=row.brand` | ❌ **缺陷 3**：品牌必须走 `attributes` id=31 |
| `old_price` / `barcode` | string；`old_price` 必须 > `price` | 条件写入 | ⚠️ 未校验 `old_price>price` |

### 5.3 新增/修改接口签名（契约，不含实现）

```python
# app/api/base.py
class WritePolicy(Protocol):
    def allow(self, key: str) -> bool: ...
class DenyAllWrites:            # 默认；保持既有 E_DRY_RUN 行为与 145 测试
    def allow(self, key: str) -> bool: return False
class AllowlistedWrites:
    def __init__(self, keys: frozenset[str]) -> None: ...

class ApiBase:
    def __init__(self, settings, contract=None, write_policy: WritePolicy | None = None) -> None
    # _request: 若 spec.operation == "write" 且 not write_policy.allow(key) → raise E_DRY_RUN
    # _request 新增 max_retries 覆盖参数；写调用传 0（写不自动重试）

# app/api/adapters/ozon_compat.py
def create_product(self, *, items: list[Mapping], request_id=None) -> Mapping   # 走 _request("create_product")
def get_import_info(self, *, task_id: int, request_id=None) -> Mapping          # POST /v1/product/import/info
def get_category_tree(self, *, language: str = "DEFAULT", request_id=None) -> Mapping
def get_category_attributes(self, *, description_category_id: int, type_id: int,
                            language: str = "DEFAULT", request_id=None) -> Mapping
def get_upload_quota(self, *, request_id=None) -> Mapping                       # POST /v4/product/info/limit

# app/listing/orchestration/preflight.py
@dataclass(frozen=True)
class PreflightIssue: code: str; field: str; message: str
def run_preflight(payload_item: Mapping, *, client, image_probe: Callable[[str], bool]) -> list[PreflightIssue]

# app/listing/orchestration/direct_publisher.py
@dataclass(frozen=True)
class PublishOutcome:
    ok: bool; task_id: int | None; items: list[dict]; blocked_by: list[PreflightIssue]; raw: Mapping
class DirectPublisher:
    def __init__(self, client, *, dry_run: bool, tracker: StatusTracker) -> None
    def publish(self, payload_items: list[Mapping], *, request_id=None) -> PublishOutcome

# deploy/wb_bridge.py
def resolve_wb_scripts_dir() -> Path          # env WB_DB_SCRIPTS_DIR 优先；否则 glob versions/* 取最大版本；失败 raise
def wb_script(name: str, payload: dict | None, args: list[str] | None) -> dict
    # cmd = [sys.executable, str(dir/name), ...]；env["PYTHONIOENCODING"]="utf-8"；encoding="utf-8"
```

### 5.4 提交后追踪契约（**已核实**）

`POST /v1/product/import/info {"task_id": <int>}`（`task_id` 必填且 **>0**，实测 0 → `400 {"code":3,"message":"invalid TaskGetStatusRequest.Id: value must be greater than 0"}`）
响应 `{"result":{"items":[{"offer_id","product_id","status","errors":[]}],"total":N}}`
`status ∈ {pending, imported, failed, skipped}`；
`errors[]` = `v1ItemError{code, message, state, level, description, field, attribute_id, attribute_name}`。

**注意**：官方错误码（`all_image_failed` 等）在 `errors[].code`，**不是** `message`——现有 `StatusTracker.map_item_error` 只在 message 里找，需改为 code 优先。

### 5.5 草稿表字段（**实测读取，26 字段**）

`record_id, offer_id, 俄语标题, 标题中文翻译, 候选标题, 候选中文翻译, 标题来源, 商品描述, 描述中文翻译, 商品图片, 图片URL, 审核状态, 待复核, 批次ID, 来源, 类目ID, 类型ID, 长mm, 宽mm, 高mm, 重量g, 价格, 币种, VAT, 发布请求, 发布结果`

回写映射：`发布请求` ← `"DONE " + 原文`（**成功/失败/异常三路径都必须写**，否则无限重试）；`发布结果` ← 文本摘要；`审核状态` ← `imported` 时置 `PUBLISHED`；`图片URL` ← 实际公网 URL。
**当前实测值**：`类目ID=17036735`、`类型ID=97672`、`币种=RUB`、`价格=3490`、`图片URL=""`、`审核状态=CONFIRMED`、`待复核=类目确认,材质成分复核,图片URL待图床上传`。

---

## 6. 技术选型与理由

| 选型 | 理由 |
|------|------|
| 闸门**旁路**而非删除 | 保留 `governance/*` 与 REST/MCP `/api/changes/*` 语义，145 测试零回归；发布链路可独立回退 |
| `WritePolicy` 默认 deny | 用依赖注入替代删代码：默认构造仍抛 `E_DRY_RUN`，既有断言不变；仅守护进程显式注入 allowlist |
| Windows **计划任务**（登录时触发 + 每 5 分钟重复） | 原生、无需第三方；「仅用户登录时运行」正好匹配 WorkBuddy 宿主 IPC 需要登录态的约束 |
| 解释器 = `sys.executable`（`.venv/Scripts/python.exe` 3.13.14） | **实测 `python3` 是 Windows Store stub（"Python was not found"）**；WorkBuddy 脚本仅用标准库，3.13 可跑（AST 校验通过） |
| 子进程 `PYTHONIOENCODING=utf-8` | **实测脚本 stdout 为 GBK/CP936**；现状 `encoding="utf-8"` 会 UnicodeDecodeError，stdin 同理会把中文字段名写坏 |
| 写请求**不自动重试**（`max_retries=0`） | 避免超时后重复提交；虽 `offer_id` 幂等，但失败原因需人工判定 |
| 传输层注入测试（覆写 `_execute_http`） | 既有 `tests/unit/test_real_normalize.py` 已用此模式，零真实 HTTP 即可覆盖写路径 |
| 图片：COS / OSS / 直链透传三选一 | 复用既有 `image_host` 适配器；直链透传成本最低（草稿表已有 `图片URL` 字段） |

---

## 7. 核心假设与最小验证（门禁 B — 强制章节）

| # | 假设 | 验证状态 | 探针/证据 | 风险 |
|---|------|---------|----------|------|
| H1 | 14 字段 payload 能被写端点接受 | **verified（证伪）** | swagger `v3ImportProductsRequestItem` 逐字段核对：路径 `/v3/product/import` **正确**；但 `attributes` 必填而 builder 条件写入、`brand` 非官方字段、`currency_code` 与账户冲突 → **payload 必须重写** | 高 |
| H2 | 公网图片 URL 能被 Lotmi 下载 | **unverified_high_risk** | 无图床凭证，无法实测。官方要求已核实：JPG/PNG、≤30（传 `primary_image` 时 ≤29）、公网可达**且无需授权**；失败码 `all_image_failed` / `all_image_unprocessed` | 高 |
| H3 | 独立进程可调 WorkBuddy DB 脚本 | **verified** | 本次以非 agent 进程用 `.venv` 绝对路径实跑 `query_database_record.py` → 成功返回记录。**但依赖 WorkBuddy 客户端进程存活 + 命名管道 `\\.\pipe\wbipc-<id>` + 登录态**（`runtime/_common.py` → `workbuddy_ipc`，非沙箱路径无 IPC 即 `E_NOT_WORKBUDDY`）；发现文件 `~/.workbuddy/wbipc/endpoint.json` | 中 |
| H4 | 常驻期间出口 IP 仍在白名单 | **verified（本次）** | 本次 5 次只读请求全部 200，未出现 `Api-Key is restricted to specific IP addresses` | 中（动态 IP） |
| H5 | 草稿类目 17036735 / 97672 有效 | **verified（证伪）** | 实时拉取 `/v1/description-category/tree`（827 KB，25 个顶级类目）全树遍历：**两个 ID 均不存在** | 高 |
| H6 | 写路径需新增 | **verified** | `ApiBase._request` 硬拦截 + 三处 `create_product` 占位 | 低 |
| **H7** | 草稿 `币种=RUB` 可提交 | **verified（证伪）** | `/v1/seller/info` 实测 `company.currency="CNY"`、`country="CHN"`；官方明文「必须与个人中心币种一致，否则返回错误」 | 高 |
| **H8** | WB 脚本 stdout/stdin 为 UTF-8 | **verified（证伪）** | 实测原始字节 `\xbc\xdb\xb8\xf1` → GBK/CP936 可解、UTF-8 不可解；注入 `PYTHONIOENCODING=utf-8` 后正常 | 高 |
| **H9** | `python3` 可用作子进程解释器 | **verified（证伪）** | `C:/Users/admin/AppData/Local/Microsoft/WindowsApps/python3` → "Python was not found but can be installed from the Microsoft Store" | 高 |
| **H10** | 写失败时能拿到上游原因 | **verified（证伪）** | `errors.normalize_response` 400 分支只抛 `E_VALIDATION` 通用文案，**丢弃 `rpcStatus{code,message,details}`** → 「失败可定位」无法满足 | 高 |
| **H11** | 类目查询端点契约正确 | **verified（部分证伪）** | 5 个路径全部存在于 swagger 且实测 200；但 `minimal_body` 传 `language_name`，官方字段是 `language`（enum DEFAULT/RU/EN/TR/ZH_HANS）——实测用 `language` 成功 | 中 |
| **H12** | 目标类目必填属性已具备 | **verified（证伪）** | `/v1/description-category/attribute`（200000933/93137）返回 56 属性、**5 个必填**：9163 性别、31 服装和鞋类品牌、10096 商品颜色、8229 类型、4295 俄罗斯尺码；草稿表**无对应字段** | 高 |
| **H13** | 账户有创建配额 | **verified** | `/v4/product/info/limit` 200：`daily_create{usage:0,limit:100}`、`daily_update{usage:0,limit:2000}`、`total{usage:42,limit:1000}` + `quota_by_category` | 低 |
| **H14** | FBP 模式需要条码 | **verified_in_literature** | 官方 `ProductAPI_ImportProductsV3` 描述警告：按 FBP 从中国/香港销售须为每件商品生成条形码，合作仓无法接收无条码商品；`barcode` 为可选字段 | 中 |

### 最小探针计划（仅剩未验证项）

**H2 探针（图片公网可达）** — 阻塞项，需人类先给图床凭证或公网直链。
- 描述：先对候选图片 URL 做无认证 `GET`（200 + `Content-Type: image/*` + 字节数 >0），再单件真实提交，看 `import/info` 是否报 `all_image_failed`
- 执行成本：<30 分钟（凭证到位后）
- 成功判定：`status=imported` 且 `errors=[]`；后台可见主图
- 失败判定：`errors[].code ∈ {all_image_failed, all_image_unprocessed}` → 换 COS 加速域名（`COS_USE_ACCELERATE=true`）或换图床

**H4 探针（IP 白名单自检）** — 守护进程内置，成本 <10 分钟。
- 描述：进程启动时调 `/v1/seller/info`，失败即判白名单/凭证异常并拒绝发布
- 成功判定：HTTP 200
- 失败判定：出现 `Api-Key is restricted to specific IP addresses` → 提示人类重新加白

**H12/H5 收口探针** — 需人类确认类目后执行，成本 ≤15 分钟。
- 描述：对人工选定的 `(description_category_id, type_id)` 调 `/v1/description-category/attribute`，取 `is_required=true` 列表，逐项确认草稿表能提供
- 成功判定：5 项必填属性全部有来源（草稿表新字段 / `attributes_extra` / 人工填写）
- 失败判定：任一必填属性无来源 → 阻塞，需扩草稿表字段

---

## 8. 影响文件范围

**修改**：
- `lotmi-auto/app/api/base.py` — `_request` 增加 `write_policy` 门与 `max_retries` 覆盖
- `lotmi-auto/app/api/adapters/ozon_compat.py` — `create_product` 走 `_request`；新增 4 个只读方法
- `lotmi-auto/app/api/errors.py` — 400 分支保留上游 `rpcStatus` 到 `details`
- `lotmi-auto/app/listing/orchestration/batch_builder.py` — `attributes` 恒输出、删顶层 `brand`、`currency_code` 取账户币种
- `lotmi-auto/app/listing/orchestration/status_tracker.py` — 去 `dry_run` 硬编码、错误码 code 优先、补 `product_id`/`description`
- `lotmi-auto/app/api/endpoint_contract.py` — `minimal_body` 的 `language_name` → `language`；`import_info` 最小体 `task_id` 不得为空串
- `lotmi-auto/app/config.py` — 新增 `publish_mode` / `wb_db_scripts_dir` / `write_allowlist`

**新增**：
- `lotmi-auto/deploy/publish_daemon.py` — 常驻守护进程（单实例锁、自愈、日志、状态文件）
- `lotmi-auto/deploy/wb_bridge.py` — WorkBuddy 脚本桥（路径解析 + 编码注入）
- `lotmi-auto/app/listing/orchestration/direct_publisher.py` — 旁路闸门的直连发布器
- `lotmi-auto/app/listing/orchestration/preflight.py` — 提交前预检
- `lotmi-auto/deploy/install_scheduled_task.ps1` — 计划任务安装/卸载脚本
- `lotmi-auto/tests/listing/test_direct_publish.py` / `test_preflight.py` / `test_wb_bridge.py`

**冻结（不改）**：`app/governance/*`、`app/listing/orchestration/batch_gate.py`、`submitter.py`、`deploy/listing_publish_watcher.py`

---

## 9. 实施步骤

0. [ ] **Step 0（人类输入，阻塞）**：确认①类目/类型（候选已核验：`200000933/93137` 服装>服装>夹克；`200001520/971101865` 服装>运动服>骑行服装）②5 项必填属性值（性别/品牌/颜色/尺码）③图床方案与凭证或公网直链 ④确认账户币种按 `CNY` 提交 ⑤确认是否 FBP（决定 `barcode`）
1. [ ] Step 1：修 `wb_bridge`（`sys.executable` + `PYTHONIOENCODING=utf-8` + 版本目录 glob），用只读 query 验证返回中文正确
2. [ ] Step 2：`errors.py` 400 保真 + `base.py` `write_policy` + `ozon_compat` 写方法与 4 个只读方法；跑 `pytest -q` 确认 **145 仍全绿**
3. [ ] Step 3：`preflight.py`（类目树/属性/币种/图片 HEAD/配额），全部接只读端点
4. [ ] Step 4：`batch_builder` 契约修正 + `status_tracker` 修正
5. [ ] Step 5：`direct_publisher.py` + `publish_daemon.py`（单实例锁、日志、状态文件、三路径 DONE 前缀）
6. [ ] Step 6：`--dry-run` 模式全链路演练（预检通过 → 打印将要发送的 body → 不发写请求）
7. [ ] Step 7：计划任务安装；杀进程验证自愈；验证 agent 会话结束后仍存活
8. [ ] Step 8：**单件真实提交**（`publish_mode=real`），`import/info` 轮询到 `imported`，后台可见 → 再放开到 10 件

---

## 10. 风险与回滚方案

| 风险 | 概率 | 影响 | 缓解/回滚 |
|------|------|------|----------|
| 类目/属性错误导致商品建错 | 中 | 高 | `preflight` 硬拦截（类目树存在性 + 必填属性齐备）；先 1 件后 10 件 |
| 币种不符导致 400 | **高（已确证）** | 中 | 预检读 `/v1/seller/info` 的 `company.currency`，与 payload 比对不一致即阻塞 |
| 图片不可达 `all_image_failed` | 高 | 中 | 提交前无认证 GET 预检；失败切 `COS_USE_ACCELERATE` |
| 出口 IP 变动掉白名单 | 中 | 高 | 守护进程启动自检 `/v1/seller/info`；失败即拒绝发布并写明原因 |
| WorkBuddy 客户端未运行 → 草稿表不可达 | 中 | 高 | 守护进程捕获 `E_NOT_WORKBUDDY`，写日志 + 保持轮询，不崩溃；预检阶段即判不可用 |
| 写超时后重复提交 | 低 | 中 | 写请求 `max_retries=0`；且 `/v3/product/import` 以 `offer_id` 幂等（create-or-update） |
| 失败记录被无限重试 | 低 | 高 | 成功/失败/异常三路径**都**写 `DONE ` 前缀（历史踩坑） |
| 中文回写静默写错字段 | 中 | 高 | 强制 `PYTHONIOENCODING=utf-8`；回写后回读校验字段名 |
| 线上建错商品 | 低 | 高 | Lotmi 后台人工下架/归档（API 侧删除不在本次范围）；`publish_mode=dry_run` 一键回退 |
| 密钥 3 个月到期 | 低 | 高 | 守护进程启动时调 `/v1/roles` 查 `expires_at`，临期告警 |

**回滚**：`publish_mode=dry_run`（或 `--dry-run`）→ 立即恢复零真实写；`schtasks /delete` 卸载计划任务；代码层面因闸门未删，回滚到 watcher 即恢复原状。

---

## 11. 测试策略

- **单元（零真实 HTTP）**：沿用 `tests/unit/test_real_normalize.py` 的 `SampleHttpAdapter` 模式——覆写 `_execute_http` 返回固定 `(status, bytes, headers)`。覆盖：`write_policy` 默认 deny 仍抛 `E_DRY_RUN`；allowlist 放行且请求体符合官方 schema；400 时 `details` 保留上游 `rpcStatus`；`task_id` 轮询状态机（pending→imported / failed）；三路径 `DONE` 前缀；`wb_bridge` 路径解析与 `PYTHONIOENCODING` 注入；`preflight` 六类阻塞原因。
- **回归**：`pytest -q` **必须保持 145 全绿**（设计目标零回归；闸门与 REST/MCP 写端点不动）。若出现红灯，说明误删了写守卫——必须改为注入式策略而非删除。
- **集成（不发写）**：`--dry-run` 全链路演练，断言预检生效且 `write_calls == 0`。
- **验收（真实）**：单件提交 → `import/info` 到 `imported` → 后台可见商品与主图 → 「发布结果」含 task_id 与逐项结果 → `审核状态=PUBLISHED`；随后人工制造一次失败（故意改错类目）验证失败可定位且不重试。

---

## 12. 验收标准

- [ ] 架构覆盖任务卡 scope_in 全部 6 项
- [ ] 每个模块有明确输入输出契约（§4/§5）
- [ ] 门禁 A：`baseline_diagnosis_refs` 9 项非空且含本次实测证据
- [ ] 门禁 B：14 条假设全部标记状态；3 条未验证项均附最小探针计划
- [ ] 写端点契约以官方 swagger 核实（非 Ozon 推断），payload 差异逐字段列出
- [ ] 145 测试基线处置明确（目标零回归）
- [ ] 文件范围、风险、测试策略、回滚方案明确
- [ ] Step 0 五项人类输入未到位前不得声称可发布

---

## 变更日志

| 时间 | 版本 | 修改者 | 变更摘要 |
|------|------|--------|---------|
| 2026-12-12 | v1.0 | architect | 初版。门禁 A/B 已填充；完成写端点 swagger 契约核对与 6 项只读实测；证伪 H1/H5/H7/H8/H9/H10/H11/H12 |
