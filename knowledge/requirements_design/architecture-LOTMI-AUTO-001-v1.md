# 架构设计文档 LOTMI-AUTO-001（v1）

## 1. 文档元信息

| 字段 | 值 |
| --- | --- |
| 文档 ID | ARCH-LOTMI-AUTO-001-v1 |
| 版本 | v1.0 |
| 状态 | **draft**（待人工批准 MVP 范围与补充凭证后转 baseline） |
| 任务 ID | LOTMI-AUTO-001 |
| 责任 Agent | architect（ai-team-workflow v2.0 设计 / 基线维护角色） |
| 更新时间 | 2026-12-11 GMT+8 |

> 本 Agent 仅产出架构文档，不编写任何业务代码、不安装包、不运行探针。文中所有代码路径均为规划，未创建。

## 2. 需求摘要

用户为 Lotmi 卖家，希望「通过 API 实现店铺全自动化」，覆盖四大域：商品刊登与管理、订单与履约发货、数据监控与选品、客服评价与售后；期望交付「服务器部署 Web 端 + AI Agent 自动决策 + Skill + MCP + WorkBuddy 直接下令」。一期按最小闭环 MVP 起步。

架构目标（本期）：
1. 推荐并锁定一个**最高价值、可只读验证、写操作可人工确认、凭证不全时可先搭骨架**的 MVP 闭环；
2. 建立统一 API 接入层（Header 鉴权、限流、退避、错误归一化、**接口版本切换抽象层**）；
3. 预留四大域模块边界与 Skill/MCP/WorkBuddy 工具契约；
4. 落地安全基线：密钥 env 读取不落日志、dry-run、人工确认闸门、操作审计日志；
5. AI 决策一期限定为「**建议 + 人工确认**」，禁止全自动写。

**推荐 MVP 闭环：①只读数据看板（店铺/仓库信息 + 商品列表 + 订单列表 + 简易统计）**。理由与候选对比见 §5.3。该推荐**需人工批准**后方可作为 baseline。

## 3. 基线诊断依据（门禁 A）

门禁 A 核对结果：**通过**。任务卡 `baseline_diagnosis_refs` 非空，含 3 项可核查依据（task-card L36-L39）。逐项说明其如何驱动本设计决策：

| # | 基线依据（来源：任务卡） | 驱动的设计决策 |
| --- | --- | --- |
| 1 | 平台与技术调研（Lotmi=Ozon 跨境升级；后台 seller.lotmi.cn；Seller API 兼容 Ozon，主机 api-seller.ozon.ru；鉴权 Client-Id 正整数 + Api-Key UUID；老接口 2026-12 末限流、2027-02 末～03 初关停；履约 GRS/FBS/FBP） | ① API 接入层按 Ozon 兼容协议实现（§4/§7）；② **接口版本切换抽象层**为强制设计——适配器可替换，业务域不感知主机/协议变化（§4.1、§11）；③ 履约模式差异被封装在订单域内，MVP 只做统一只读字段抽象（§5.1）；④ 2026-12 末限流 → 内置限流/退避为 P0（§6.4）。 |
| 2 | 连通性探针（`/v1/seller/api/getSellerInfo`、`/v1/warehouse/list` POST 均返回 404 纯文本而非 API JSON；主机可达但路径/代理异常） | ① H1 判定为 `unverified_high_risk`，**不得把 Ozon 兼容性当既定事实**（§8）；② 设计必须支持 **mock 数据源**先搭骨架，真实联调作为独立阶段（§10 阶段 1/4）；③ 错误归一化把「404 纯文本」识别为 `E_ADAPTER_PATH` 而非业务 404，避免误判（§6.3）；④ 网络/代理确认为人工阻塞项（§8 H3、§11）。 |
| 3 | 凭证盘点（`C:/Users/admin/Lotmi/api-key.env` 为 36 字节单值、UUID 格式、无 `=`、无换行 → 判定 Api-Key，缺 Client-Id） | ① 配置模型支持双字段，启动时 **fail-fast 校验**，缺失 Client-Id 明确报错但不打印任何值（§6.5、§11）；② 密钥仅 env/.env 读取，`.env` 入 `.gitignore`，日志中间件对 header/UUID 形态脱敏（§7、§12）；③ Client-Id 补充为人工阻塞项（§8 H1/H2）。 |

> 约束：文档与对话中只出现字段名、格式与路径，绝不出现密钥明文。

## 4. 架构总览

采用五层架构，依赖方向自上而下（上层依赖下层抽象，不依赖具体实现）：

```
┌─────────────────────────────────────────────────────────────┐
│ 接入层   Web 工作台 │ Skill 工具 │ MCP Server │ WorkBuddy 指令 │
├─────────────────────────────────────────────────────────────┤
│ 编排与 Agent 层  决策引擎(建议) │ 工作流编排 │ 确认闸门/审计     │
├─────────────────────────────────────────────────────────────┤
│ 领域服务层   商品域 │ 订单域 │ 数据域 │ 客服域 │ MVP看板域       │
├─────────────────────────────────────────────────────────────┤
│ API 接入层   SellerApiClient抽象 │ Ozon兼容适配器(当前)         │
│             │ Lotmi原生适配器(预留) │ 限流/退避/错误归一化/脱敏   │
├─────────────────────────────────────────────────────────────┤
│ 基础设施层   配置(env) │ 存储(SQLite→PG) │ 定时调度 │ 日志/审计库  │
└─────────────────────────────────────────────────────────────┘
```

### 4.1 API 接入层（接口切换抽象层，强制）
- 定义 `SellerApiClient` 抽象协议（方法：`get_seller_info` / `list_warehouses` / `list_products` / `list_orders` / 预留 `create_product` / `ship_order` …）。
- `OzonCompatAdapter`：当前实现，指向 `api-seller.ozon.ru`，双 Header 鉴权。**标注为「基于未验证假设 H1」**，可整体替换。
- `LotmiNativeAdapter`：预留骨架（未实现），应对老接口关停或 Lotmi 独立域名。
- `MockAdapter`：凭证不全 / 联调前使用，返回 fixture 数据，保证骨架可跑通。
- `AdapterFactory`：由配置 `API_PROVIDER=ozon_compat|lotmi_native|mock` 选择实现；**业务域只依赖抽象协议**，切换适配器不改领域代码（§11 回滚即切换 provider 配置）。
- 横切能力（基类统一实现）：Header 注入与脱敏、Token-Bucket 限流、指数退避+抖动、错误归一化、`Retry-After` 遵循、熔断。

### 4.2 领域服务层
封装四大域业务语义与 DTO 归一化；对上提供稳定领域接口，对下通过抽象协议调 API。履约模式 GRS/FBS/FBP 差异封装在订单域（一期仅统一只读字段，不处理写流程差异）。

### 4.3 编排与 Agent 层
- `WorkflowEngine`：编排跨领域只读/写流程。
- `DecisionEngine`：产出 `Suggestion`（建议动作 + 理由 + 置信度 + 预估影响），**不直接调用写接口**。
- `ConfirmationGate` + `AuditLogger`：写操作两阶段提交（prepare→commit）与全量审计（§6.2）。

### 4.4 接入层
Web（FastAPI 单进程 serve 静态前端）、Skill、MCP、WorkBuddy 指令统一经由同一领域接口与确认闸门，避免权限旁路（§6.2/§6.4）。

### 4.5 基础设施层
配置（pydantic-settings + env）、存储（SQLite 一期 / PostgreSQL 生产备选）、调度（APScheduler）、结构化日志与审计库。

## 5. 模块职责

### 5.1 四大域边界
| 域 | 职责 | 一期范围 |
| --- | --- | --- |
| 商品域 `catalog` | 商品列表/详情、刊登、改价、上下架 | **只读**（列表 + 详情）；写接口仅定义占位 |
| 订单域 `order` | 订单列表/详情、履约发货回传、GRS/FBS/FBP 差异 | **只读**（列表 + 详情）；写接口仅定义占位 |
| 数据域 `analytics` | 数据监控、选品建议、报表 | 基于商品/订单只读数据的简易统计看板 |
| 客服域 `service` | 评价、问答、售后、回复 | 接口占位，不实现 |
| 支撑域 `mvp_dashboard` | 聚合商品/订单/店铺数据产出看板 DTO | **一期 MVP 闭环所在** |

边界规则：域间只通过 DTO 与领域接口通信，禁止跨域直接访问对方的数据访问对象；写能力统一走 `ConfirmationGate`。

### 5.2 MVP 闭环模块
`mvp_dashboard` 调用商品域/订单域/API 接入层的只读能力，产出：店铺与仓库概览、商品列表（分页/筛选）、订单列表（状态/时间筛选）、关键指标（在售 SKU 数、待处理订单数等）。数据先由 `MockAdapter` 供给，凭证具备后切 `OzonCompatAdapter` 真实联调。

### 5.3 MVP 推荐与候选对比（**需人工批准**）
推荐 **①只读数据看板**。评估矩阵：

| 候选 | 价值 | 可只读验证 | 写操作可人工确认 | 凭证不全可搭骨架 | 结论 |
| --- | --- | --- | --- | --- | --- |
| **①只读数据看板** | 高：商品/订单可见性是四大域自动化的公共前提，是「数据监控与选品」域地基 | ✅ 全 GET，直接验证 H1/H2/H3，探针端点 `/v1/warehouse/list` 可复用 | ✅ 一期零写操作，天然安全；同时把 dry-run/确认闸门/审计骨架建好供后续启用 | ✅ 抽象层+Mock 可先跑通，凭证到位无缝切真实 | **推荐** |
| ②商品刊登（采集→翻译→定价→发布） | 高，但强写操作，依赖翻译/定价外部服务 | ❌ 发布是写，H1 未验证时误发风险高 | ⚠️ 需完整确认闸门与回滚，复杂度高 | ❌ 无凭证无法联调，链路外部依赖多 | 不适合一期 |
| ③订单→发货回传闭环 | 高，但发货回传为写，依赖物流承运商与真实运单号 | ⚠️ 仅订单列表部分可读，闭环核心是写 | ⚠️ 需承运商对接+确认+回滚 | ❌ H1/H2/H3 未验证时闭环失败风险高 | 放①验证通过后 |

一句话理由：一期用**零写风险**的只读闭环验证 API 兼容性、密钥有效性与网络连通，并同步搭好全部安全骨架，是「价值/风险/可验证性」最优解。

## 6. 接口与数据契约

### 6.1 内部模块接口（草案）
- `SellerApiClient.list_products(params) -> Page<ProductDTO>`；`list_orders(params) -> Page<OrderDTO>`；`get_seller_info() -> SellerDTO`；`list_warehouses() -> list[WarehouseDTO]`。
- `DomainService.get_dashboard(params) -> DashboardDTO`（`mvp_dashboard` 聚合商品/订单/指标）。
- 分页统一 `{items, cursor, has_more}`；DTO 字段归一化（时间统一 ISO8601/UTC，金额含 currency，状态枚举映射）。

### 6.2 写操作两阶段契约（一期仅定义，不启用全自动）
- `prepare(op, payload, dry_run=True) -> {plan, confirm_token, expires_at}`：校验+生成拟执行计划，**默认 dry-run，不调用写接口**，写审计 `DRY_RUN`。
- `commit(confirm_token) -> {result}`：校验 token（绑定 payload 摘要、TTL 5 分钟、一次性），经人工确认后执行。
- 规则：所有写工具默认 `dry_run=true`；`confirm_token` 防「确认后篡改 payload」；审计记录 `who/what/when/target/before/after/token/result`。

### 6.3 对外 Skill / MCP / WorkBuddy 工具契约草案（一期只读）
| 工具名 | 输入 | 输出 | 权限级别 | 一期状态 |
| --- | --- | --- | --- | --- |
| `lotmi.get_seller_info` | `{}` | `SellerDTO` | `read` | 实现（Mock/真实） |
| `lotmi.list_products` | `{cursor?, limit?, status?}` | `Page<ProductDTO>` | `read` | 实现 |
| `lotmi.list_orders` | `{cursor?, limit?, status_from?, status_to?}` | `Page<OrderDTO>` | `read` | 实现 |
| `lotmi.get_dashboard` | `{range?}` | `DashboardDTO` | `read` | 实现 |
| `lotmi.prepare_change` | `{op, payload}` | `{plan, confirm_token}` | `write:dry-run` | 契约定义，默认禁写 |
| `lotmi.commit_change` | `{confirm_token}` | `{result}` | `write:confirmed` | 契约定义，需人工审批后启用 |

所有工具输出统一信封：`{ok: bool, data?, error?: {code, message, retryable, upstream_status}, request_id}`。MCP server 暴露上述只读工具；Skill 封装为可组合动作；WorkBuddy 指令经同一确认闸门，杜绝旁路。

### 6.4 统一错误码与限流/退避约定
- 错误码：`E_AUTH`（401/403/Invalid Api-Key）/`E_RATE_LIMIT`(429)/`E_SERVER`(5xx)/`E_NOT_FOUND`(404 JSON)/`E_ADAPTER_PATH`（404 纯文本，判为路径/代理异常而非业务 404）/`E_NETWORK`/`E_VALIDATION`/`E_CONFIRM_REQUIRED`/`E_DRY_RUN`/`E_ADAPTER_UNSUPPORTED`。
- 限流：Token-Bucket，QPS 由 env 配置（默认保守值，应对 2026-12 末限流）；命中 429 遵循 `Retry-After`。
- 重试：仅对 `E_RATE_LIMIT`/`E_SERVER`/`E_NETWORK`，最多 3 次，指数退避 base 1s + 抖动；连续失败触发熔断，避免打死端点。

### 6.5 密钥与日志约定
- 从 env/`.env` 读取 `CLIENT_ID`（正整数）与 `API_KEY`（UUID），`.env` 入 `.gitignore`；启动校验缺失项，**只报字段名不打印值**。
- 日志中间件对 header 及 UUID 形态值统一脱敏为 `***`；审计库不存密钥；文档/对话仅出现字段名与格式。

## 7. 技术选型与理由

| 层 | 选择 | 理由 | 替代方案（未选） |
| --- | --- | --- | --- |
| 语言 | Python 3.11+ | 类型提示、异步生态、AI/Agent 库丰富，团队接入成本低 | Node/TS：前端同语言但 Agent 生态弱 |
| Web 框架 | FastAPI | 异步、Pydantic 校验、**自动生成 OpenAPI 便于生成 Skill/MCP 工具契约** | Flask：更轻但需手写校验/文档；Django：过重 |
| HTTP 客户端 | httpx | 异步原生、连接池、超时/重试可控，便于 respx mock | requests：同步，异步场景弱 |
| 配置 | pydantic-settings | 类型化 env 校验，fail-fast，天然脱敏钩子 | 裸 os.environ：易漏校验 |
| 存储 | SQLite（一期）→ PostgreSQL（生产备选） | 一期只读、单服务器、零运维；多用户/并发时切 PG，抽象存储接口 | 直接 PG：一期运维负担大 |
| 调度 | APScheduler | 进程内轻量定时同步，够用 | Celery+Redis：分布式但运维重 |
| 日志 | 标准 logging + 脱敏 Filter | 简单可控，满足审计 | structlog：可选增强 |
| 测试 | pytest + pytest-asyncio + respx | 异步单测 + httpx mock，无需真实网络 | — |
| 前端 | FastAPI 直接 serve 轻量静态页（HTMX/Alpine.js） | **前后端同进程单域部署，规避 CORS/独立构建/多进程运维**，一期只读看板足够；后续可平滑拆 SPA+Nginx | Vue/React SPA：交互强但一期引入构建与部署复杂度 |

## 8. 核心假设与最小验证（门禁 B）

门禁 B 核对结果：**通过**。四个假设状态均合法（task-card L42-L49）。**未验证假设一律不视为既定事实**：架构通过适配器抽象 + Mock 数据源解耦，即使 H1/H2/H3 全部失败，骨架仍可运行、仅无法真实联调。

| 假设 | 状态 | 最小探针计划（描述 / 成本 / 成功失败标准） |
| --- | --- | --- |
| **H1** Lotmi API 兼容 Ozon，可用 api-seller.ozon.ru + 双 Header | `unverified_high_risk` | **描述**：用户提供 Client-Id 后，对 `/v1/warehouse/list` 发一次只读请求（Client-Id + env 中 Api-Key）。**成本**：<15 分钟。**成功**：HTTP 200 + API JSON（含仓库列表）。**失败**：404 纯文本/401/其他非 JSON 错误 → 按错误码判定，保留 `unverified`，改走 `LotmiNativeAdapter` 调研。 |
| **H2** env 中 UUID 是有效未过期 Api-Key | `unverified_high_risk` | **描述**：同 H1 请求，观察鉴权结果。**成本**：<15 分钟（与 H1 合并执行）。**成功**：通过鉴权并返回数据。**失败**：错误码 `E_AUTH` 或「Invalid Api-Key」→ 判失败，需用户重新提供凭证。 |
| **H3** 沙箱/服务器出口可直连 Lotmi API（无需代理白名单） | `unverified_minimal_probe` | **描述**：在目标出口执行 `curl -I https://api-seller.ozon.ru/`（主机根路径）检查响应头；必要时对比加代理结果。**成本**：<15 分钟。**成功**：收到 HTTP 响应头（任意状态码即证明 TCP/HTTPS 可达）。**失败**：连接超时/拒绝/DNS 失败 → 判定需代理白名单，纳入部署前置条件。 |
| **H4** MVP 可只用只读 + 人工确认写完成，无需全自动写权限 | `verified_in_literature` | 已验证（主流 ERP 与工作流安全实践支持先只读后写）。本设计据此将 AI 限定为「建议 + 人工确认」，并在 §8.1 列明升级全自动前提。 |

### 8.1 AI 全自动写的升级前提（当前禁止）
满足全部条件并经人工审批后方可解除「建议 + 人工确认」限制：
1. H1/H2/H3 均验证通过且稳定运行 ≥30 天；
2. 接口版本切换完成或老接口关停风险解除（≥2027-03 后确认）；
3. 建议准确率经人工确认回溯 ≥ 约定阈值（建议 ≥99%）且无误写事故；
4. 写操作审计、回滚、confirm_token 机制生产可用并演练通过；
5. 单独立项人工批准。

## 9. 影响文件范围（规划，不创建）

```
lotmi-auto/
├── app/
│   ├── main.py                      # FastAPI 入口
│   ├── config.py                    # env 读取/校验/脱敏（pydantic-settings）
│   ├── api/
│   │   ├── client.py                # SellerApiClient 抽象协议
│   │   ├── base.py                  # 限流/退避/错误归一化/脱敏日志基类
│   │   ├── adapters/
│   │   │   ├── ozon_compat.py       # Ozon 兼容适配器（当前，依赖 H1）
│   │   │   ├── lotmi_native.py      # Lotmi 原生适配器（预留骨架）
│   │   │   └── mock.py              # Mock 数据源
│   │   ├── factory.py               # 按 API_PROVIDER 选择适配器
│   │   └── errors.py                # 错误码归一化
│   ├── domains/{catalog,order,analytics,service,mvp_dashboard}/
│   ├── agent/{decision_engine.py,suggestions.py}
│   ├── governance/{dryrun.py,confirmation.py,audit.py}
│   ├── integrations/{skill/,mcp/}   # Skill / MCP 工具定义
│   ├── web/                         # 静态页/模板
│   └── infra/{scheduler.py,db.py}
├── tests/{unit/,integration/}
├── .env.example                     # 仅字段名，无明文
├── .gitignore
├── pyproject.toml
└── README.md
```
（现有 `knowledge/**`、`api-key.env` 不改动；以上均为规划，未创建任何代码文件。）

## 10. 实施步骤（分阶段，MVP 优先）

- **阶段 0 · 人工阻塞项（必须先完成）**：人工批准 MVP=①只读看板；补充 Client-Id；确认网络/代理（H3）；提供部署环境信息。门禁 A/B 复核。
- **阶段 1 · 骨架**：config fail-fast + 脱敏；API 抽象协议 + `MockAdapter` + `OzonCompatAdapter` 骨架；错误码/限流/退避/熔断；FastAPI 入口；审计骨架。全程 Mock，无需真实凭证。
- **阶段 2 · MVP 只读闭环**：商品/订单只读 DTO + `mvp_dashboard` 聚合 + Web 看板 + APScheduler 定时同步；端到端用 respx/Mock 验证。
- **阶段 3 · 接入契约**：MCP 只读工具 + Skill 封装 + WorkBuddy 指令入口（统一经确认闸门）；写工具仅定义契约、默认禁写。
- **阶段 4 · 真实联调**：执行 H1/H2/H3 探针；通过后切 `OzonCompatAdapter` 真实数据；失败则按 §8 判定并留 Mock。回归测试。
- **阶段 5 · 写能力（另行立项）**：启用 dry-run/确认闸门/审计，逐域上线②刊登、③发货。
- **阶段 6 · 决策增强**：满足 §8.1 前提后申请全自动。

## 11. 风险与回滚方案

| 风险 | 等级 | 缓解 | 回滚 |
| --- | --- | --- | --- |
| **接口关停**（老接口 2027-02/03 关停、2026-12 限流） | HIGH | 适配器抽象层；默认保守 QPS + 退避 + 熔断；监控错误率提前实现 `LotmiNativeAdapter` | 切换 `API_PROVIDER` 到稳定适配器/降 QPS/暂停同步；保留上一版本适配器可回切 |
| **密钥风险**（缺 Client-Id、有效期、泄露） | HIGH | env 读取、fail-fast、日志脱敏、`.env` 入 gitignore；不落文档/对话 | 立即轮换/吊销泄露密钥；停用后重新注入 env |
| **写操作误操作**（改价/发货/回复） | HIGH（一期已规避） | 默认 dry-run + 人工确认闸门 + confirm_token（TTL/一次性）+ 操作前快照 + 全量审计 | 依审计执行反向操作；暂停写工具；一期零写操作为最强回滚 |
| **限流** | MED | Token-Bucket + 指数退避 + `Retry-After` + 熔断 | 降 QPS 配置 / 暂停定时任务 / 切 Mock |
| **H1 不成立**（Ozon 兼容假设失败） | HIGH | 适配器可替换；Mock 保证骨架可用；未验证不落地为事实 | 切 `MockAdapter` 或启动 `LotmiNativeAdapter` 调研，MVP 保持只读可演示 |

## 12. 测试策略与验收标准

对应任务卡 `acceptance_criteria`（task-card L51-L56）：
- **门禁 A/B 章节**：本文档 §3/§8 覆盖 → 满足。
- **未验证假设探针计划**：§8 表含描述/成本/成功失败标准 → 满足。
- **四大域边界 / 接口契约 / 密钥 / dry-run / 接口切换**：§5/§6/§4.1 覆盖 → 满足。
- **一期 MVP 范围与人工批准**：§5.3 推荐 + §10 阶段 0 阻塞项 → 满足（待批准）。
- **执行审查 PASS**：由独立审查 Agent 依 `review-checklist` 阶段一逐项审查。

测试层次：
- 单元测试：错误码映射、限流器、退避算法、confirm_token 生成/校验/防篡改、日志脱敏（pytest + respx）。
- 集成测试：Mock 服务端到端跑通 MVP 看板（商品/订单/统计）；MCP 工具 schema 校验；OpenAPI 一致性。
- 探针测试：H1/H2/H3 **人工触发**，不自动执行、不入 CI。
- 验收门槛：核心模块测试通过率 100%、覆盖率 ≥80%；MVP 闭环端到端通过；日志/代码/文档无密钥明文；架构审查 verdict=PASS。

## 13. 变更日志

| 版本 | 日期 | 变更 | 作者 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-11 | 初稿：门禁 A/B 通过；推荐 MVP=只读数据看板；定义五层架构、接口切换抽象层、工具契约、安全与回滚基线。状态 draft，待人工批准与凭证补充。 | architect |
