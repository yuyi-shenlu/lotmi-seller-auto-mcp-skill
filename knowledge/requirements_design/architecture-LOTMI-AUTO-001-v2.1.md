# 架构设计文档 LOTMI-AUTO-001（v2.1 · GitHub/Skill 调研整合版）

## 1. 文档元信息

| 字段 | 值 |
| --- | --- |
| 文档 ID | ARCH-LOTMI-AUTO-001-v2.1 |
| 版本 | v2.1（第 1 轮返工基础上的增量整合，上限 2 轮；retry_count 1/2） |
| 状态 | **draft**（待人工批准 MVP 范围、补充凭证、确认集成层选型后转 baseline） |
| 任务 ID | LOTMI-AUTO-001 |
| based_on | **`architecture-LOTMI-AUTO-001-v2.md`**（v2 基线，逐字保留）、**`research-report-LOTMI-AUTO-001.md`**（门禁 C 契约调研，RESEARCH-20261211-001）、**`research-report-LOTMI-AUTO-001-github-skill.md`**（门禁 C GitHub/Skill 专项调研，RESEARCH-20261212-002） |
| 返工依据 | 审查报告 `REVIEW-LOTMI-AUTO-001-ARCH-v1`（REJECT：3 HIGH + 2 MEDIUM + 1 LOW） |
| 责任 Agent | architect-v21（ai-team-workflow v2.1 架构设计 / 基线维护角色） |
| 更新时间 | 2026-12-12 GMT+8 |

> 本 Agent 仅产出架构文档，不编写任何业务代码、不安装包、不运行真实探针。文中所有代码路径与探针命令均为规划，未执行；不读取、不输出任何密钥明文。v1、v2 文档均保留不覆盖。

> **返工对应**：F-01 → §8（探针重写）、F-02 → §11（回滚 runbook + 阶段交付项）、F-03 → §6.2/§6.3/§12（确认闸门）、F-04 → §5.3 + §6.1（只读语义 + endpoint 映射）、F-05 → §8.1（可计算指标）、F-06 → §7（集成层选型）；F-07 正面项（§3 门禁 A 逐条引用、无密钥明文、AI 一期建议+人工确认）保持不破坏。

> **v2.1 增量整合说明**：本次仅把 GitHub/Skill 专项调研结论整合进架构（§1 元信息、§4.1 论证补充、§7.1 新增节、§10 浏览器路线说明与待决项、§13 变更日志），**未改动门禁 A/B/C 的判据与 F-01~F-06 已修复内容**；§8 探针判据、§11 runbook、§6.2 confirm_token 机制、§12 四类测试逐字保持不变。

## 2. 需求摘要

用户为 Lotmi 卖家，希望「通过 API 实现店铺全自动化」，覆盖四大域：商品刊登与管理、订单与履约发货、数据监控与选品、客服评价与售后；期望交付「服务器部署 Web 端 + AI Agent 自动决策 + Skill + MCP + WorkBuddy 直接下令」。一期按最小闭环 MVP 起步。

架构目标（本期）：
1. 推荐并锁定一个**最高价值、可只读验证、写操作可人工确认、凭证不全时可先搭骨架**的 MVP 闭环；
2. 建立统一 API 接入层（双 Header 鉴权、按方法限流、退避、错误归一化、**接口版本切换抽象层**）——依据调研 F1/F2/F4/F12，真实契约为 **POST-only RPC-over-HTTP + `Client-Id`/`Api-Key` 双 Header**；
3. 预留四大域模块边界与 Skill/MCP/WorkBuddy 工具契约；
4. 落地安全基线：密钥 env 读取不落日志、dry-run、人工确认闸门、操作审计日志；
5. AI 决策一期限定为「**建议 + 人工确认**」，禁止全自动写（F-07 保持）。

**推荐 MVP 闭环：①只读数据看板（店铺/仓库信息 + 商品列表 + 订单列表 + 简易统计）**。理由与候选对比见 §5.3；该推荐**需人工批准**。所有真实 API 调用的动词按 §6.1 的 endpoint 契约执行，**不存在「全 GET」假设**。

## 3. 基线诊断依据（门禁 A）

门禁 A 核对结果：**通过**。任务卡 `baseline_diagnosis_refs` 非空（3 项，task-card L36-L39），且按 v2.1 门禁 C 要求，**依据以调研报告 `research-report-LOTMI-AUTO-001.md` 为准**。逐项说明其如何驱动本设计决策，并逐条引用报告章节：

| # | 基线依据 | 调研报告对应章节 | 驱动的设计决策 |
| --- | --- | --- | --- |
| 1 | 平台与技术调研（Lotmi=Ozon 跨境升级；后台 seller.lotmi.cn；Seller API 兼容 Ozon，主机 api-seller.ozon.ru；双 Header；2026-12 末限流、2027-02 末～03 初关停；履约 GRS/FBS/FBP） | §3 F1/F2/F4/F16-F18；§7 endpoint_contract；§8 lifecycle | ① API 接入层按 **POST-only RPC-over-HTTP + 双 Header** 实现（§4/§6.1/§7）；② 接口切换抽象层为强制设计，base_url 与每个端点路径/版本配置化以吸收 C1/C6 冲突与关停风险（§4.1、§11）；③ 履约模式差异封装在订单域，MVP 只做统一只读字段抽象（§5.1）；④ 2026-12 末限流 → 按方法 Token-Bucket + 退避为 P0（§6.4）。 |
| 2 | 连通性探针（`/v1/seller/api/getSellerInfo`、`/v1/warehouse/list` POST 均返回 404 纯文本而非 API JSON；主机可达但路径/代理异常） | §3 F6/F7/F14/F15；§4 I2-I5；§7「错误响应判别表」；§6 conflicts C1 | ① H1 判 `unverified_high_risk`，**不得把 Ozon 兼容性当既定事实**，且**404 纯文本不得判 H1=false**（§8）；② 支持 Mock 数据源先搭骨架，真实联调为独立阶段（§10）；③ 错误归一化把「404 纯文本」识别为 `E_ADAPTER_PATH`（探针无效·环境异常），把「404 + JSON code=5 + Invalid Api-Key」识别为 `E_AUTH`（§6.4）；④ 用「GET 已知端点得 405 空体 vs 404 纯文本」判别是否抵达 Ozon 网关（§8 H3）。 |
| 3 | 凭证盘点（`api-key.env` 为 36 字节 UUID 单值、无 `=`、无换行 → Api-Key，缺 Client-Id） | §5 unverified 1/7；§7 契约「鉴权」列 | ① 配置模型支持双字段，启动 fail-fast 校验，缺失 Client-Id 明确报错但不打印任何值（§6.5、§11）；② 密钥仅 env/.env 读取、`.env` 入 `.gitignore`、日志对 header/UUID 形态脱敏（§7、§12）；③ Client-Id 补充为人工阻塞项（§8 H1/H2）。 |
| 4 | **门禁 C 新增调研报告**（v2.1 强制） | 全文 §1-§10；特别 §4 I6（H1 不得因调研升级为 verified）、§4 I7（关停时间不硬编码）、§6 C1/C6（端点/版本冲突并列） | ① 删除 v1「全 GET」错误论据，改「只读语义、动词按 endpoint 契约」（§5.3/§6.1）；② 确认闸门补齐摘要范围、原子状态、确认人身份与审计绑定（§6.2，F-03）；③ 回滚目标改为受阶段约束交付项 + 可执行 runbook（§11，F-02）；④ 集成层选型入 §7（F-06）。 |

> 约束：文档与对话中只出现字段名、格式与路径，绝不出现密钥明文。**门禁 A 项 1-3 的逐条引用与无密钥明文为 F-07 正面项，本次修订完整保留并强化。**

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
│             │ Lotmi原生适配器(阶段交付项) │ Mock │ 限流/退避/错误归一化 │
├─────────────────────────────────────────────────────────────┤
│ 基础设施层   配置(env) │ 存储(SQLite→PG) │ 定时调度 │ 日志/审计库  │
└─────────────────────────────────────────────────────────────┘
```

### 4.1 API 接入层（接口切换抽象层，强制）
- 定义 `SellerApiClient` 抽象协议（方法：`get_seller_info` / `list_warehouses` / `list_products` / `list_orders` / 预留 `create_product` / `ship_order` …）。**方法语义为「只读/写」，真实 HTTP 动词由适配器内的 endpoint 契约表决定（§6.1），不在抽象层暴露 GET/POST 假设。**
- `OzonCompatAdapter`：当前实现，指向配置化 base_url（默认 `https://api-seller.ozon.ru`），双 Header 鉴权。**标注为「基于未验证假设 H1」**，整体可替换。
- `LotmiNativeAdapter`：**阶段交付项（老接口关停前必须完成，见 §10 阶段 4.5 / §11）——当前未实现，不得作为现有回滚目标**（F-02）。承担新域名/新协议/新授权（应用市场一键授权）适配。
- `MockAdapter`：凭证不全 / 联调前使用，返回 fixture 数据，保证骨架可跑通；**降级时数据可用性声明见 §11.2**。
- `AdapterFactory`：由配置 `API_PROVIDER=ozon_compat|lotmi_native|mock` 选择实现；**业务域只依赖抽象协议**，切换适配器不改领域代码（§11）。每个 provider 绑定一个 last-known-good 配置产物（§11.1）。
- 横切能力（基类统一实现）：Header 注入与脱敏、按方法 Token-Bucket 限流、指数退避+抖动、错误归一化（含 404 双语义）、`Retry-After` 遵循、熔断。

> **接入层必须自研且强制抽象的论证（门禁 C GitHub/Skill 专项，据 `research-report-LOTMI-AUTO-001-github-skill.md`）**：专项调研核实四个候选 Ozon MCP（DeviceIngineering、mrsxs、PCDCK、woyaxnini）的鉴权/限流/端点均**硬编码 Ozon 语义**——环境变量清单里只有 `OZON_CLIENT_ID`/`OZON_API_KEY` 等，**均无 `base_url`/host 可配置项**（报告 F4/F8/F12/F15），且 mrsxs 明确「只请求官方规范登记的接口路径」（F8），因此**上游实现无法零改造指向 Lotmi 网关**，直接复用会把 Ozon 基址与路径语义固化进系统；同时 Lotmi 老接口存在 **2026-12 末限流、2027-02 末～03 初关停**的时间表（背景报告 F17，非硬编码日期）。两相结合，接入层必须**自研**并强制把 `base_url`、端点路径与版本全部配置化（§6.1/§11），并保留 `OzonCompatAdapter` / `LotmiNativeAdapter` / Mock **三态可替换**结构——否则关停或新网关出现时无切换位。**此处仅增补论证，不改动上述三态适配器本体的任何设计。**

### 4.2 领域服务层
封装四大域业务语义与 DTO 归一化；对上提供稳定领域接口，对下通过抽象协议调 API。履约模式 GRS/FBS/FBP 差异封装在订单域（一期仅统一只读字段，不处理写流程差异）。

### 4.3 编排与 Agent 层
- `WorkflowEngine`：编排跨领域只读/写流程。
- `DecisionEngine`：产出 `Suggestion`（建议动作 + 理由 + 置信度 + 预估影响），**不直接调用写接口**。
- `ConfirmationGate` + `AuditLogger`：写操作两阶段提交（prepare→commit）与全量审计（§6.2）。

### 4.4 接入层
Web（FastAPI 单进程 serve 静态前端）、Skill、MCP、WorkBuddy 指令统一经由同一领域接口与确认闸门，避免权限旁路（§6.2/§6.4）。具体技术选型见 §7 集成层增补（F-06）。

### 4.5 基础设施层
配置（pydantic-settings + env）、存储（SQLite 一期 / PostgreSQL 生产备选；确认状态与审计表同库，支持原子事务）、调度（APScheduler）、结构化日志与审计库。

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
`mvp_dashboard` 调用商品域/订单域/API 接入层的只读能力，产出：店铺与仓库概览、商品列表（分页/筛选）、订单列表（状态/时间筛选）、关键指标（在售 SKU 数、待处理订单数等）。数据先由 `MockAdapter` 供给，凭证具备且探针通过后切 `OzonCompatAdapter` 真实联调。**所有只读调用按 §6.1 契约使用 POST + JSON body（空 body 也带 `Content-Type: application/json`）。**

### 5.3 MVP 推荐与候选对比（**需人工批准**）

推荐 **①只读数据看板**。评估矩阵（F-04 修订：**候选①②③统一采用同一风险前提——H1/H2/H3 均未验证、真实 API 不可达时，以 Mock 骨架可演示为交付基线；真实数据联调为独立门禁**）：

| 候选 | 价值（待人工确认） | 可只读验证 | 写操作可人工确认 | 凭证不全可搭骨架 | 结论 |
| --- | --- | --- | --- | --- | --- |
| **①只读数据看板** | 中高（判断：商品/订单可见性是四大域自动化的公共前提，是「数据监控与选品」域地基）——**价值判断待人工确认，依据：任务卡仅声明四大域全选，未提供用户优先级排序** | ✅ **只读语义**，真实动词按 §6.1（仓库/商品/货件均为 POST）；**H1/H2/H3 未通过时仍可交付 Mock 骨架 + 可演示看板** | ✅ 一期零写操作，天然安全；同时把 dry-run/确认闸门/审计骨架建好供后续启用 | ✅ 抽象层 + Mock 可先跑通，凭证到位后切真实 | **推荐（待人工批准）** |
| ②商品刊登（采集→翻译→定价→发布） | 高，但强写操作，依赖翻译/定价外部服务（**待人工确认价值排序**） | ⚠️ 同前提：核心为写，只读部分仅类目/属性；真实动词按契约 POST | ⚠️ 需完整确认闸门与回滚，复杂度高 | ⚠️ 同前提：Mock 可搭骨架但无法验证发布链路，且外部依赖多 | 不适合一期 |
| ③订单→发货回传闭环 | 高，但发货回传为写，依赖物流承运商与真实运单号（**待人工确认价值排序**） | ⚠️ 同前提：订单列表只读部分可 Mock 验证，闭环核心是写 | ⚠️ 需承运商对接 + 确认 + 回滚 | ⚠️ 同前提：H1/H2/H3 未验证时真实闭环失败风险高 | 放①验证通过后 |

一句话理由：一期用**零写风险**的只读闭环验证 API 兼容性（H1）、密钥有效性（H2）与网络连通（H3），并同步搭好全部安全骨架，是「价值/风险/可验证性」最优解。**注意**：真实动词为 POST 而非 GET，H1/H2 探针的正确性依赖 §6.1 契约与 §8 判别逻辑，而非「全 GET」。

## 6. 接口与数据契约

### 6.1 内部模块接口与真实 endpoint/动词映射（F-04 修订）

**内部模块接口（草案）**：
- `SellerApiClient.list_products(params) -> Page<ProductDTO>`；`list_orders(params) -> Page<OrderDTO>`；`get_seller_info() -> SellerDTO`；`list_warehouses() -> list[WarehouseDTO]`。
- `DomainService.get_dashboard(params) -> DashboardDTO`（`mvp_dashboard` 聚合商品/订单/指标）。
- 分页统一 `{items, cursor, has_more}`；DTO 字段归一化（时间统一 ISO8601/UTC，金额含 currency，状态枚举映射）。

**真实 endpoint / HTTP 动词映射（来自调研报告 §7，来源标注见该表；禁止模糊表述）**：

| 抽象能力 | 真实 endpoint（默认候选） | HTTP 动词 | 鉴权 | 关键参数 | 一期状态 | 报告来源 |
| --- | --- | --- | --- | --- | --- | --- |
| `get_seller_info` | `/v1/seller/info` 或 `/v1/seller/api/getSellerInfo`（双候选，冲突 C1 未消歧，配置化） | **POST** | `Client-Id` + `Api-Key` | 空 JSON body | 只读，实现 | §7 / C1 |
| `list_warehouses` | `/v1/warehouse/list` | **POST** | 同上 | 空 JSON body | 只读，实现（H1 首选探针端点） | §7 |
| `list_products` | `/v3/product/list`（可回退 `/v2/product/list`，冲突 C6） | **POST** | 同上 | `filter` / `last_id` / `limit` | 只读，实现 | §7 / C6 |
| `list_orders` | `/v3/posting/fbs/list`（FBO：`/v2/posting/fbo/list`，FBO 端点为未核实项） | **POST** | 同上 | `dir` / `limit` / `offset` / `since` / `to` | 只读，实现 | §7 |
| `create_product` | `/v3/product/import` | **POST** | 同上 | `items[]` | 写，契约占位，默认禁写 | §7 |
| `ship_order` | `/v4/posting/fbs/ship` | **POST** | 同上 | 货件/装箱参数 | 写，契约占位，默认禁写 | §7 |

> 契约约束：`Content-Type: application/json`；空参数也发 `{}`；**对 RPC 端点发 GET 会返回 405 空体**（报告 F2），仅用于 H3 诊断，不作为业务调用。base_url、每个端点路径与版本均由配置注入，禁止硬编码单一值（应对 C1/C5/C6）。

### 6.2 写操作两阶段契约与确认闸门（F-03 重点重写）

一期仅定义、不启用全自动写；但闸门本身按生产可用标准设计：

**（1）prepare（提议阶段）**
- `prepare(op, target, payload, actor, ttl_seconds=300, dry_run=True) -> {plan, confirm_token, canonical_digest, expires_at}`。
- **canonical 摘要范围（强制）**：对 `canonical(op, target, payload, actor, expires_at)` 做确定性序列化（键排序、无空白、类型规范化的 JSON）后计算 HMAC-SHA256（签名密钥来自服务端 env，独立管理，**不使用 Api-Key**）。摘要覆盖 **op / target / payload / actor / expires_at 五个字段全部内容**，缺一不可；`plan` 为摘要的可读呈现，不参与授权。
- 默认 `dry_run=true`，**不调用写接口**，写审计 `DRY_RUN`；生成 `confirm_token`（不透明随机串，与摘要关联），服务端持久化记录状态 `prepared`。

**（2）confirm_token 服务端状态（强制持久化 + 原子消费）**
- 审计/状态表 `confirmation_records` 字段：`token_hash`（仅存哈希，不存明文 token）、`canonical_digest`、`op`、`target`、`actor`（提议人）、`status ∈ prepared|consumed|revoked|expired`、`expires_at`、`created_at`、`confirmed_by`、`confirmed_at`、`request_id`。
- 状态机 `prepared → consumed | revoked | expired`；消费必须在**单条 SQL 原子更新**中完成：`UPDATE ... SET status='consumed', confirmed_by=?, confirmed_at=? WHERE token_hash=? AND status='prepared' AND expires_at > now()`，以**影响行数=1** 作为成功唯一判据；跨进程/重启均依赖数据库事务，**禁止用进程内 dict/内存缓存承载状态**。设置唯一约束与过期清理任务。

**（3）commit（确认阶段，强制二次鉴权）**
- `commit(confirm_token, confirm_actor, confirm_credential) -> {result}`。
- 校验顺序：① `confirm_actor` 身份鉴权 + `confirm_credential`（二次确认凭据，如一次性口令/独立确认凭证；**与提议人 actor 分离，禁止同一主体自批**）；② 重算 `canonical(op, target, payload, actor, expires_at)` 并与存储的 `canonical_digest` 逐字节比对（防 payload/op 篡改）；③ 校验未过期且 status=prepared；④ **原子消费**（影响行数必须为 1，否则判重放/并发消费并返回 `E_CONFIRM_CONSUMED`）；⑤ 执行写操作。任一步失败均记审计并拒绝。
- 规则：所有写工具默认 `dry_run=true`；`confirm_token` 单独泄露**不足以**执行写操作（缺确认人身份与二次凭据）。

**（4）审计绑定（强制）**
- 审计字段 `who/what/when/target/before/after/token_id/result`；`who` 必须同时记录**提议人 actor 与确认人 confirm_actor**，并通过 `token_hash` 与 `confirmation_records` 关联；`what` 含 op 与 canonical_digest。审计只存 token 哈希与摘要，不存可复用 token 明文。

**（5）一期边界**：上述闸门代码骨架一期实现并测试（Mock 写），真实写工具仍默认禁写；写能力上线需 §10 阶段 5 另行立项 + 人工批准。

### 6.3 对外 Skill / MCP / WorkBuddy 工具契约草案（一期只读）

| 工具名 | 输入 | 输出 | 权限级别 | 一期状态 |
| --- | --- | --- | --- | --- |
| `lotmi.get_seller_info` | `{}` | `SellerDTO` | `read` | 实现（Mock/真实） |
| `lotmi.list_products` | `{cursor?, limit?, status?}` | `Page<ProductDTO>` | `read` | 实现 |
| `lotmi.list_orders` | `{cursor?, limit?, status_from?, status_to?}` | `Page<OrderDTO>` | `read` | 实现 |
| `lotmi.get_dashboard` | `{range?}` | `DashboardDTO` | `read` | 实现 |
| `lotmi.prepare_change` | `{op, target, payload, dry_run?}` | `{plan, confirm_token, canonical_digest, expires_at}` | `write:dry-run` | 契约定义，默认禁写 |
| `lotmi.commit_change` | `{confirm_token, confirm_actor, confirm_credential}`（**F-03：新增确认人身份与二次凭据**） | `{result}` | `write:confirmed` | 契约定义，需人工审批后启用 |

所有工具输出统一信封：`{ok: bool, data?, error?: {code, message, retryable, upstream_status}, request_id}`。MCP server 暴露上述只读工具；Skill 封装为可组合动作；WorkBuddy 指令经同一确认闸门，杜绝旁路（实现选型见 §7）。

### 6.4 统一错误码与限流/退避约定（F-01 语义统一）

- 错误码（**404 双语义严格区分，来自报告 §7 判别表**）：
  - `E_AUTH`：401 / `code=16`，403 / `code=7`，**404 + JSON `code=5` 且 message 含 `Invalid Api-Key`** → 判鉴权失败（H2=false 的数学判据）。
  - `E_NOT_FOUND`：404 + JSON 信封但非 Invalid Api-Key（业务记录不存在，如 posting_number/product_id 不在本店）。
  - `E_ADAPTER_PATH`：**404 纯文本 `404 page not found` / `text/plain`，或任何非 JSON 信封的异常响应 → 「探针无效·环境异常」（代理/路径/网关无路由）**。判为路径/代理异常，**不得判 H1=false、不得触发切换 `LotmiNativeAdapter`**。
  - `E_RATE_LIMIT`：429 / `code=8`；`E_SERVER`：5xx；`E_NETWORK`：连接超时/拒绝/DNS；`E_VALIDATION`；`E_CONFIRM_REQUIRED` / `E_CONFIRM_CONSUMED`；`E_DRY_RUN`；`E_ADAPTER_UNSUPPORTED`。
  - 内部诊断信号 `E_METHOD_PROBE`：GET 已知端点得 405 空体 = 已抵达 Ozon 网关（仅用于 H3 来源判别，不进业务错误码对外暴露）。
- 限流：按 `Client-Id + 方法（endpoint）` 维度 Token-Bucket，QPS 由 env 配置（默认保守值如 100 req/min/方法，报告 C2/C3 冲突不硬编码）；命中 429 遵循 `Retry-After` 或指数退避；若实测存在 `X-RateLimit-*` 头则自适应读取（报告 C2）。库存类写接口按报告 F13 做同 SKU+仓 2 分钟冷却（一期不启用）。
- 重试：仅对 `E_RATE_LIMIT`/`E_SERVER`/`E_NETWORK`，最多 3 次，指数退避 base 1s + 抖动；连续失败触发熔断。**`E_ADAPTER_PATH` 不重试到业务层，直接标记探针无效并进入 §8 H3 诊断。**

### 6.5 密钥与日志约定
- 从 env/`.env` 读取 `CLIENT_ID`（正整数）与 `API_KEY`（UUID），`.env` 入 `.gitignore`；启动校验缺失项，**只报字段名不打印值**。
- 日志中间件对 header 及 UUID 形态值统一脱敏为 `***`；审计库不存密钥；文档/对话仅出现字段名与格式。确认闸门签名密钥独立 env，同样禁止明文（F-07 保持）。

## 7. 技术选型与理由（F-06 增补集成层）

| 层 | 选择 | 理由 | 替代方案（未选） |
| --- | --- | --- | --- |
| 语言 | Python 3.11+ | 类型提示、异步生态、AI/Agent 库丰富，团队接入成本低 | Node/TS：前端同语言但 Agent 生态弱 |
| Web 框架 | FastAPI | 异步、Pydantic 校验、**自动生成 OpenAPI 便于生成 Skill/MCP 工具契约** | Flask：更轻但需手写校验/文档；Django：过重 |
| HTTP 客户端 | httpx | 异步原生、连接池、超时/重试可控，便于 respx mock | requests：同步，异步场景弱 |
| 配置 | pydantic-settings | 类型化 env 校验，fail-fast，天然脱敏钩子 | 裸 os.environ：易漏校验 |
| 存储 | SQLite（一期）→ PostgreSQL（生产备选） | 一期只读、单服务器、零运维；**确认状态与审计同库以保证原子事务**；多用户/并发时切 PG | 直接 PG：一期运维负担大 |
| 调度 | APScheduler | 进程内轻量定时同步 | Celery+Redis：分布式但运维重 |
| 日志 | 标准 logging + 脱敏 Filter | 简单可控，满足审计 | structlog：可选增强 |
| 测试 | pytest + pytest-asyncio + respx | 异步单测 + httpx mock，无需真实网络 | — |
| 前端 | FastAPI 直接 serve 轻量静态页（HTMX/Alpine.js） | 同进程单域部署，规避 CORS/多进程运维 | Vue/React SPA：一期引入构建与部署复杂度 |
| **MCP 协议/SDK** | **协议规范 2025-11-25（稳定版）起步，官方 Python MCP SDK（`mcp`）以 Streamable HTTP 单端点暴露只读工具；阶段 0 复核 WorkBuddy 客户端支持后决定是否升 2026-07-28** | 报告 F21：2026-07-28 为无状态新规范（移除 initialize/会话、强制 `server/discover`、`Mcp-Method`/`Mcp-Name` 头、Origin 校验），破坏性较强；一期只读工具用稳定版更稳，升级路径清晰；竞品 `ozon-mcp` 已验证 12 工具模式（F20） | 直接上 2026-07-28：需客户端同步支持，否则握手不兼容 |
| **Skill 封装** | 每工具一个 SKILL.md + 参数 schema，内部调用同一 FastAPI 领域接口；**不直连 Seller API、不持有密钥** | 保证所有入口经统一确认闸门（§4.4），避免权限旁路；与 MCP 工具共享 `lotmi.*` 契约 | 独立脚本直连 API：密钥分散、审计缺失 |
| **WorkBuddy 入口与统一鉴权** | WorkBuddy 通过 MCP/Skill 调工具；身份映射到 `actor` 字段，写操作须提供 `confirm_actor` + `confirm_credential`（§6.2）；统一鉴权在网关层处理 | 满足「WorkBuddy 直接下令」且写操作不可绕过确认闸门；一期只读无写风险 | WorkBuddy 直连 API：绕过审计与闸门，禁止 |

> **阶段 0 待决项（F-06）**：① MCP 协议版本（2025-11-25 vs 2026-07-28）取决于 WorkBuddy 客户端支持矩阵；② `confirm_actor` 身份体系（WorkBuddy 账号 / 独立二次确认凭据）需人工确认。**对一期影响**：均为只读 MVP，工具契约与 Mock 骨架不受阻；仅真实写能力（阶段 5）在待决项确定前不得启用。若阶段 0 无法确认，按上表默认值实施并在阶段 5 前复核。

### 7.1 开源复用评估（门禁 C GitHub/Skill 专项）

依据 `research-report-LOTMI-AUTO-001-github-skill.md`（RESEARCH-20261212-002）的实测数据，对候选开源项目与 Skill/Plugin 市场能力做复用评估。下表数值以 GitHub API 实测为准（访问日 2026-12-12）；工具/端点数为 README 自述。

| 项目 | Stars / Forks | 语言 | License (SPDX) | 最后 push | 可复用点 | 风险 / 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| `DeviceIngineering/ozon-mcp-server` | 17 / 11 | Python | MIT | 2026-09-05 | 156 工具（README 另称 151）；Web dashboard + 诊断、multi-store；双 Header 鉴权写法可参考 | **可安全借鉴设计**（MIT 可商用，保留版权声明）；约 3 个月未更新；**无 base_url 配置项** |
| `mrsxs/ozon-seller-mcp` | 0 / 0 | JavaScript | **无（null）** | 2026-11-14 | 482 端点（默认 25 工具）、**默认只读 + 写操作拦截**、官方 OpenAPI Schema 校验、组合只读工具、本地限流缓存；附带已核实的 `ozon-seller-assistant.skill` | **功能契合度最高但无 LICENSE 硬阻断**（不可商用分发/衍生，除非作者书面授权）；0 stars、约 1 个月历史；**无 base_url，声明只请求官方规范登记路径** |
| `PCDCK/ozon-mcp` | 27 / 11 | Python | MIT | 2026-04-17 | 466 方法 / 15 高层工具、自动分页、429 指数退避 + Retry-After、统一错误信封、工作流与安全分级 | **可借鉴工作流设计**；创建后无 push，停更约 8 个月需自行 fork 维护；**无 base_url 配置项** |
| `woyaxnini/mcp-ozon-seller` | 8 / 2 | TypeScript | **NOASSERTION**（README: MIT + Commons Clause） | 2026-04-17 | 26 工具 / 7 组、stdio + HTTP 双模式 | **Commons Clause 商业限制**（「托管服务出售需作者许可」）；停更约 8 个月；**无 base_url 配置项**；商业部署默认视为受限 |
| `miilv/ozon-seller-api-skill` | 4 / 2 | JavaScript | **无（null）** | 2026-04-30 | `SKILL.md` + 2.7MB `swagger.json` + `lookup-operation.js`；Swagger 驱动的只读文档查询思路 | **仅借鉴 Swagger 驱动思路**；它是**文档查询 Skill，非可执行 API 客户端**（自述「not a user-facing Ozon API client」）；无 LICENSE，不建议直接商用分发 |
| 浏览器三项目（`microsoft/playwright-mcp` / `browser-use/browser-use` / `ChromeDevTools/chrome-devtools-mcp`） | 40,905 / 123,243 / 63,365 | TypeScript / Python / TypeScript | Apache-2.0 / MIT / Apache-2.0 | 2026-12-10 / 2026-12-11 / 2026-12-11 | 通用后台点击/输入/读取与自主任务能力，高星活跃 | 非 Lotmi 专用插件；**一期不引入**（见 §10 浏览器路线说明），仅作二期补充操作适配器预研位 |

> **总原则：所有上游项目仅作设计参考，不得列为生产依赖。** 四候选 MCP 均硬编码 Ozon 语义且无 `base_url` 配置，叠加许可证与活跃度硬伤（报告 I1/I2/I3、§10），**不能作为一期生产依赖**；本架构的 API 接入层、MCP Server、Web 看板均以自研为主，上游仅作模式借鉴。

**reuse-vs-build 结论与理由**（报告 §9）：

- **(a) API 接入层（双 Header 鉴权 / 限流 / 退避 / 错误归一化）：必须自研。** 四项目鉴权/限流均硬编码 Ozon 语义、无 `base_url` 配置，且 Lotmi 关停时间表要求适配器可替换、错误码需按 §6.4 的 `E_ADAPTER_PATH`/`E_AUTH` 等归一化，无法直接复用（报告 F4/F8/F12/F15）。
- **(b) MCP Server 工具集：参考 mrsxs / PCDCK 模式后自研只读子集。** 设计上最值得参考 `mrsxs`（默认只读 + 写拦截 + Schema 校验 + 组合工具 + 限流缓存）与 `PCDCK`（15 工具 / 工作流 / 统一错误信封 / 安全分级）；但 mrsxs 无 license 硬阻断、PCDCK 停更约 8 个月、均无 `base_url`，故只读子集自研，把上游当模式参考，不直接复用任何上游代码（报告 F5–F9/F11/F12）。
- **(c) Web 只读看板：自研轻量页。** 现有 dashboard 均绑定 Ozon 业务语义与 Python/FastAPI 全栈（DeviceIngineering），移植成本高于自建读 API 接入层的小页面；一期只需仓库/商品/货件/卖家信息只读视图（报告 F3/F11）。

**许可证规避原则**：避开**无 LICENSE**（mrsxs、miilv，默认保留所有权利，复用/分发/衍生需作者授权）与 **MIT + Commons Clause**（woyaxnini，商业托管受限）两类项目；MIT 项（DeviceIngineering、PCDCK）可作设计参考并保留版权声明。**当前候选中不存在 GPL/AGPL 项，但引入任何新依赖时仍须逐字核对 LICENSE 并保持对 copyleft 的警惕**（报告 §10）。

**Skill 市场与本地 skill 检索结论**：本地 `~/.workbuddy/skills/` 共 30 个目录，**无 Ozon/Lotmi/电商 Seller 专用 skill**；Skill 市场命中 `marketplace-ru`、`cross-border-listing-ops`、`marketplace-tools`（覆盖 Ozon/WB/YM，但**非 Lotmi、非源码**，仅作能力边界参考，未安装）；Plugin/Connector 市场命中多个 Ozon 连接器（含 **lotmi 定价计算器**，如 `ozonwbhelper-seller-tools`），均为第三方托管、需单独授权、**非可复用源码，一期不引入**；WebSearch 未命中 Lotmi 专用 MCP/Skill 项目。故架构不应写成「生态完全空白」，但也没有可直接复用的 Lotmi 专用源码（报告 F19–F21/F24、§8）。

## 8. 核心假设与最小验证（门禁 B，F-01/F-05 重写）

门禁 B 核对结果：**通过**（状态合法且与调研报告一致）。四个假设状态：H1/H2 `unverified_high_risk`（报告 I6：不得因调研升级为 verified）、H3 `unverified_minimal_probe`、H4 `verified_in_literature`。**未验证假设一律不视为既定事实**；架构通过适配器抽象 + Mock 解耦，即使 H1/H2/H3 全部失败骨架仍可运行。

**统一前置：真实 endpoint + HTTP 动词 + 最小只读端点清单（来自调研报告 §7）**
1. 基址 `https://api-seller.ozon.ru`（配置化，可替换）；**所有业务调用 POST + `Content-Type: application/json`**。
2. 最小只读端点清单（按优先级）：`/v1/warehouse/list`（POST，首选 H1 探针）→ `/v1/seller/info` 与 `/v1/seller/api/getSellerInfo`（POST 双候选，C1）→ `/v3/product/list`（POST）→ `/v3/posting/fbs/list`（POST）。
3. 鉴权头：`Client-Id: <正整数>` + `Api-Key: <UUID>`；错误判别严格按 §6.4 / 报告 §7 判别表（**404 JSON code=5=鉴权失败；404 纯文本=探针无效**）。

| 假设 | 状态 | 独立、可证伪的最小探针（描述 / 成本 / 成功失败标准） |
| --- | --- | --- |
| **H1** Lotmi API 兼容 Ozon，可用配置化 base_url + 双 Header 调用 | `unverified_high_risk` | **描述**：用户提供 Client-Id 后，对**已确认存在的端点** `/v1/warehouse/list` 发 **POST**（空 JSON body + 双 Header）。**成本**：<15 分钟。**成功**：HTTP 200 + **API JSON 信封**（`result[]` 含仓库列表）→ H1 可升级为 `verified`。**失败判据（严格区分）**：① **404 纯文本 / 任何非 JSON 信封 → 记 `E_ADAPTER_PATH`／「探针无效·环境异常」，H1 保持 `unverified_high_risk`，不得判 H1=false，不得触发切 LotmiNativeAdapter**，转 H3 诊断；② 404 + JSON code=5 Invalid Api-Key → `E_AUTH`，属 H2 失败，H1 保持 unverified（仅说明 Key 问题，不能证伪兼容性）；③ 401/403 → 鉴权/权限问题，H1 保持 unverified；④ 429/5xx → 退避重试后重判。**不依赖 H2/H3 先通过即可执行；只是结论需按上述判据归因。** |
| **H2** env 中 UUID 是有效未过期 Api-Key | `unverified_high_risk` | **描述**：**独立探针**——在任一「已确认有效端点」（优先 `/v1/warehouse/list` POST，若 H1 因环境异常未通过，可在已确认返回 JSON 信封的端点上执行）发一次带双 Header 的 POST，仅观察**鉴权结果**。**成本**：<15 分钟（可与 H1 合并执行但判定独立）。**成功**：返回 **API JSON 信封且非 `E_AUTH`**（含 200 或业务 404 JSON）→ Key 被接受，H2 可升级。**失败**：仅 `E_AUTH`（401 / 403 / **404 + JSON code=5 + `Invalid Api-Key`**）→ 判 H2=false，需用户重新提供凭证。**明确不判失败**：404 纯文本（探针无效·环境异常，H2 保持 unverified）、429/5xx（重试）、网络失败（转 H3）。**H2 不依赖 H1 先通过**。 |
| **H3** 沙箱/服务器出口可直连 Lotmi API（无需代理白名单） | `unverified_minimal_probe` | **描述**：在目标出口对比两次请求：**(a)** `curl -v --noproxy '*' -X GET https://api-seller.ozon.ru/v1/warehouse/list`（直连，无 body）；**(b)** 同一命令走环境代理。**成本**：<15 分钟。**成功判据（按连接/TLS/响应来源判定，而非任意状态码）**：TCP 连接建立 + TLS 握手成功 + 收到 **405 空体**（报告 F2：GET 对 RPC 端点由 Ozon 网关返回 405）或 JSON 信封 → 证明请求**抵达 Ozon 网关**，直连可达。**失败/异常判据**：① 连接超时/拒绝/DNS 失败 → 判 `E_NETWORK`，需代理白名单；② **404 纯文本 `404 page not found`/`text/plain`** → 判 `E_ADAPTER_PATH`，响应**非 Ozon 网关来源**（代理拦截/路径错误/网关无路由，依 F14/F15），**不得据状态码判定「可达」**，须对比 (a)/(b) 差异定位来源；③ (a) 失败而 (b) 成功抵达 → 需代理白名单。**产出**：记录两次的 TCP/TLS 结果、响应首行、Content-Type、响应体前 200 字符（脱敏），用于来源判定。 |
| **H4** MVP 可只用只读 + 人工确认写完成，无需全自动写权限 | `verified_in_literature` | 已验证（主流 ERP 与工作流安全实践支持先只读后写；报告 F19/F20）。本设计据此将 AI 限定为「建议 + 人工确认」，并在 §8.1 列明升级全自动前提。 |

### 8.1 AI 全自动写的升级前提（当前禁止；F-05 改为可计算、可审计指标）

满足全部条件、由指定责任人回溯审计日志核验并经人工审批后，方可解除「建议 + 人工确认」限制：

1. **探针与运行稳定性**：H1/H2/H3 均升级为 `verified`；且 **OzonCompatAdapter 或替代适配器连续运行 ≥30 天，期间按日统计的 API 成功率 ≥99.5%（分母=该日全部业务请求，分子=返回 JSON 信封且非 5xx 的请求；排除已报备的计划维护窗口）**。
2. **建议准确率（可计算口径）**：回溯窗口 **90 天**，样本量下限 **≥200 条**人工确认过的建议；分母 = 窗口内全部 `Suggestion`（含未采纳），分子 = 经确认人采纳且执行后未被回滚的建议；**准确率 ≥99%**；确认人字段须在审计日志中逐条可追溯（F-05 要求）。
3. **事故统计口径**：统计窗口内**误写事故数 = 0**（误写事故定义：未经确认执行、或执行结果与 `canonical_digest` 不符、或需反向回滚的写操作）；一期零写操作不构成该条件的满足证据，必须在阶段 5 真实写运行满 30 天后重新统计。**注意：`无误写事故` 不能单靠「没有写操作」满足。**
4. **接口风险解除（替换原「≥2027-03 后确认」的被动时间条件）**：以验收证据替代——**`LotmiNativeAdapter`（或新网关适配器）已上线并连续运行 ≥30 天，且该期间其错误率（`E_AUTH` + `E_ADAPTER_PATH` + 5xx 合计）低于 0.5%**，并留存切换与回滚演练记录；若老接口确认关停，以实际关停公告为强制切换触发（§11.1），不以日期猜测放行。
5. **闸门生产可用**：§6.2 的原子消费、确认人二次鉴权、审计绑定已上线，且 §12 四类测试场景全部通过并有演练记录。
6. **单独立项人工批准**。

> **证据来源统一**：以上指标均从结构化审计日志与适配器请求日志回溯生成（按 `request_id` / `token_hash` / `confirm_actor` 关联），由指定责任人签字确认后写入变更记录；不接受口头声明或配置假设作为证据。

## 9. 影响文件范围（规划，不创建）

```
lotmi-auto/
├── app/
│   ├── main.py                      # FastAPI 入口
│   ├── config.py                    # env 读取/校验/脱敏 + base_url/端点映射配置
│   ├── api/
│   │   ├── client.py                # SellerApiClient 抽象协议
│   │   ├── base.py                  # 按方法限流/退避/错误归一化/404 双语义/脱敏日志基类
│   │   ├── endpoint_contract.py     # endpoint/动词/参数映射（来自调研 §7，配置化）
│   │   ├── adapters/
│   │   │   ├── ozon_compat.py       # Ozon 兼容适配器（当前，依赖 H1）
│   │   │   ├── lotmi_native.py      # Lotmi 原生适配器（阶段交付项，未实现）
│   │   │   └── mock.py              # Mock 数据源
│   │   ├── factory.py               # 按 API_PROVIDER 选择适配器（绑定 LKG 配置）
│   │   └── errors.py                # 错误码归一化（E_ADAPTER_PATH/E_AUTH 分流）
│   ├── domains/{catalog,order,analytics,service,mvp_dashboard}/
│   ├── agent/{decision_engine.py,suggestions.py}
│   ├── governance/{dryrun.py,confirmation.py,audit.py}  # 摘要/原子消费/审计
│   ├── integrations/{skill/,mcp/}   # Skill / MCP 工具定义（§7 选型）
│   ├── web/                         # 静态页/模板
│   └── infra/{scheduler.py,db.py}   # 含 confirmation_records 表与原子更新
├── tests/{unit/,integration/}       # 含确认闸门四类专项测试
├── deploy/
│   ├── rollback_runbook.md          # §11 可执行回滚 runbook（阶段交付）
│   └── lkg/                         # last-known-good 适配器版本/配置产物
├── .env.example                     # 仅字段名，无明文
├── .gitignore
├── pyproject.toml
└── README.md
```
（现有 `knowledge/**`、`api-key.env` 不改动；以上均为规划，未创建任何代码文件。）

## 10. 实施步骤（分阶段，MVP 优先）

- **阶段 0 · 人工阻塞项 + 门禁前置（必须先完成）**：人工批准 MVP=①只读看板；补充 Client-Id；确认网络/代理（H3）；提供部署环境信息；确认 §7 两个阶段 0 待决项（MCP 版本、确认人身份体系）。门禁 A/B/C 复核（本报告即门禁 C 产物）。
- **阶段 1 · 骨架**：config fail-fast + 脱敏；API 抽象协议 + endpoint_contract + `MockAdapter` + `OzonCompatAdapter` 骨架；错误码（404 双语义）/按方法限流/退避/熔断；FastAPI 入口；确认状态表与审计骨架（§6.2）。全程 Mock，无需真实凭证。
- **阶段 2 · MVP 只读闭环**：商品/订单只读 DTO + `mvp_dashboard` 聚合 + Web 看板 + APScheduler 定时同步；端到端用 respx/Mock 验证。
- **阶段 3 · 接入契约**：MCP 只读工具 + Skill 封装 + WorkBuddy 指令入口（统一经确认闸门）；写工具仅定义契约、默认禁写。
- **阶段 4 · 真实联调**：执行 §8 的 P0/H1/H2/H3 探针（**P0 = endpoint 契约轻校验：对已知端点 GET 得 405 或 POST 得 JSON 信封，确认到达 Ozon 网关**）；H1/H2 通过且 404 纯文本归因完成后切 `OzonCompatAdapter` 真实数据；`E_ADAPTER_PATH` 一律记为探针无效并按 H3 定位，**不得据此切换适配器**；回归测试。
- **阶段 4.5 · 关停前阶段交付项（F-02）**：在老接口 2026-12 限流窗口内、2027-02 末～03 初关停前，**完成 `LotmiNativeAdapter`（新域名/新授权/新协议适配）并通过 §11.3 切换演练**；未完成则列阻塞风险并升级人工决策（HUMAN_DECISION）。
- **阶段 5 · 写能力（另行立项）**：启用 dry-run/确认闸门/审计，逐域上线②刊登、③发货；以 §8.1 指标达标与人工审批为前提。
- **阶段 6 · 决策增强**：满足 §8.1 全部前提后申请全自动。

> **浏览器自动化路线说明（门禁 C GitHub/Skill 专项；非新增实施阶段）**：**一期不引入浏览器自动化路线**——`Playwright MCP`（40,905★/Apache-2.0）、`Browser Use`（123,243★/MIT）、`Chrome DevTools MCP`（63,365★/Apache-2.0）均技术成熟高星活跃（报告 §11 F22），但一期只读 MVP 的数据应来自结构化 Seller API，用不到写操作，浏览器路线核心价值（后台写操作）在一期无场景，且需维护登录态/反爬/页面改版。三者仅作**二期「补充操作适配器」的预留位**（架构保留该接口位，届时按 `microsoft/playwright-mcp` 评估引入），一期仅技术预研、不落地代码（报告 I6、§11）。

> **补充待决项（人工决策 / 验证，报告 §5/§12(3)）**：以下事项**不得由调研自动「-verified」升级**，须人工确认——① **mrsxs / miilv 授权合法性**：是否向作者申请书面授权，否则仅借鉴思路、不复用代码；② **`help.lotmi.cn/zh/api/intro` 正文**：本次抓取失败（team-lead 实测确认为 **307 循环重定向，`?__rr=N` 递增**，无法取到 Seller API 契约正文），需人工从卖家后台 API 文档页复核 base_url / 鉴权头 / 版本；③ **WorkBuddy 运行时 MCP 协议版本**：实际支持 2025-11-25 还是 2026-07-28（影响自研 MCP Server 选型，呼应 §7 阶段 0 待决项）；④ **base_url 源码级确认**：四候选 MCP 的 README 均未列 base_url 配置项，采用前须做源码级穷尽验证。

## 11. 风险与回滚方案（F-02 重写：可执行 runbook）

| 风险 | 等级 | 缓解 | 回滚（目标必须是已实现或阶段交付项） |
| --- | --- | --- | --- |
| 接口关停（老接口 2026-12 限流、2027-02/03 关停，报告 C5 未官方确认） | HIGH | 适配器抽象层；base_url/端点配置化；默认保守 QPS + 退避 + 熔断；**阶段 4.5 完成 LotmiNativeAdapter** | 切到 LKG `OzonCompatAdapter` 配置产物 / 降 QPS / 暂停同步；若新适配器故障则回切 LKG 旧适配器（§11.1） |
| 密钥风险（缺 Client-Id、有效期、泄露） | HIGH | env 读取、fail-fast、日志脱敏、`.env` 入 gitignore；不落文档/对话 | 轮换/吊销泄露密钥；停用后重新注入 env |
| 写操作误操作 | HIGH（一期已规避） | 默认 dry-run + 确认闸门（摘要/原子消费/二次鉴权）+ 快照 + 全量审计 | 依审计执行反向操作；暂停写工具；一期零写操作为最强回滚 |
| 限流 | MED | 按方法 Token-Bucket + 指数退避 + `Retry-After` + 熔断 | 降 QPS / 暂停定时任务 / 切 Mock |
| H1 不成立（Ozon 兼容假设失败） | HIGH | 适配器可替换；Mock 保证骨架可用；未验证不落地为事实 | **404 纯文本不得触发切换**；仅当 H1 在有效端点上被明确证伪（如持续 `E_ADAPTER_UNSUPPORTED`/协议不符）才切 Mock 或启动 LotmiNativeAdapter 调研，MVP 保持只读可演示 |

### 11.1 适配器切换 runbook（可执行）

**last-known-good（LKG）产物定义与保管**
- 每个 provider 维护一份 LKG 产物：适配器代码版本 tag + `endpoint_contract` 配置快照 + base_url/限流参数 + `API_PROVIDER` 值；存入版本库 `deploy/lkg/<provider>/`，变更需评审。
- 一期 LKG：`api-seller.ozon.ru` + `OzonCompatAdapter` + `/v1/warehouse/list` 等端点配置（在 H1 通过后冻结）；`MockAdapter` 始终可用但不作为「生产可用回滚目标」（无真实数据，见 §11.2）。
- `LotmiNativeAdapter` **当前不存在 LKG 产物**——其完成（阶段 4.5）并演练通过后才可成为回滚目标。

**切换触发条件（可判定）**
1. 官方关停/限流公告生效（以站内信/帮助中心为准，报告 C5）；
2. 当前适配器在有效端点上连续 15 分钟错误率 > 5%（`E_AUTH`/`E_ADAPTER_PATH`/5xx 合计，排除探针无效的 `E_ADAPTER_PATH` 单独归因）；
3. H1 在有效端点上被明确证伪（非 404 纯文本）；
4. §8.1 第 4 条新适配器验收证据达成后的计划切换。

**切换步骤**：① 冻结写（一期本就零写）→ ② 选定目标 LKG 产物并核对版本 tag → ③ 更新 `API_PROVIDER` 与端点配置 → ④ 用 §11.3 用例做 canary 验证 → ⑤ 全量切换并观察 30 分钟错误率 → ⑥ 变更记录登记触发条件、执行人、验证结果。任一步失败立即回退到原 LKG 产物。

### 11.2 Mock 降级的数据可用性声明（强制）
- `MockAdapter`/fixture **不提供真实店铺数据**：商品/订单/仓库均为示例数据，时间戳为生成时点，**不得用于经营决策、对账或对外展示为实时数据**；前端须标注「演示数据/Mock」。
- Mock 降级可保证「骨架可运行、端到端可演示、测试可回归」，但**不构成生产可用的真实数据回滚**；若业务要求真实数据，则唯一回滚目标是已冻结的 LKG 真实适配器，否则升级 HUMAN_DECISION。

### 11.3 切换后验证用例（每次切换必跑）
1. H1 探针：对 `/v1/warehouse/list` POST 得 200 + JSON `result[]`（或 Mock 等价 fixture）；
2. H2 鉴权：同请求非 `E_AUTH`；
3. `list_products` 分页游标正确性（首页 + 下一页 `last_id`）；
4. `list_orders` 时间过滤与状态归一化；
5. `get_dashboard` 聚合数值与源 DTO 一致；
6. 错误分流：构造 404 纯文本 → `E_ADAPTER_PATH`；构造 404 JSON code=5 → `E_AUTH`（单测，非真实探针）；
7. 观察 30 分钟错误率低于阈值。

### 11.4 回滚演练频率
- 基线演练：阶段 4 真实联调前 1 次；阶段 4.5 新适配器上线前 1 次；
- 例行演练：**每季度 1 次**，且在预估关停窗口前 30 天追加 1 次；
- 每次演练输出演练报告（触发条件、切换耗时、验证用例结果、回切结果）并归档到 `deploy/rollback_runbook.md` 记录。

## 12. 测试策略与验收标准

对应任务卡 `acceptance_criteria`（task-card L51-L56）：
- **门禁 A/B/C 章节**：本文档 §3/§8 + 调研报告覆盖 → 满足。
- **未验证假设探针计划**：§8 表含描述/成本/成功失败标准，且端点/动词来自 §6.1/调研 §7 → 满足。
- **四大域边界 / 接口契约 / 密钥 / dry-run / 接口切换**：§5/§6/§4.1 覆盖 → 满足。
- **一期 MVP 范围与人工批准**：§5.3 推荐 + §10 阶段 0 阻塞项 → 满足（待批准）。
- **执行审查 PASS**：由独立审查 Agent 依 `review-checklist` 阶段一逐项审查。

测试层次：
- 单元测试：错误码映射（**404 纯文本→`E_ADAPTER_PATH`、404 JSON code=5→`E_AUTH`**）、限流器、退避算法、日志脱敏、endpoint/动词映射；
- **确认闸门四类专项测试（F-03，强制）**：① **重放**：同一 `confirm_token` 二次 commit 被拒（原子消费影响行数=0）；② **跨进程消费**：两个进程并发 commit 仅一个成功；③ **过期**：超过 `expires_at` 的 token 被拒；④ **payload/op 篡改**：修改 payload 或 op 后摘要比对失败被拒。另测无 `confirm_actor`/二次凭据被拒、提议人自批被拒、审计 `who` 与 token 关联完整。
- 集成测试：Mock 服务端到端跑通 MVP 看板；MCP 工具 schema 校验；OpenAPI 一致性；适配器切换 LKG 产物验证用例（§11.3）。
- 探针测试：H1/H2/H3 **人工触发**，不自动执行、不入 CI；结果按 §8 判据记录归因。
- 验收门槛：核心模块测试通过率 100%、覆盖率 ≥80%；MVP 闭环端到端通过；日志/代码/文档无密钥明文；架构审查 verdict=PASS。

## 13. 变更日志

| 版本 | 日期 | 变更 | 作者 |
| --- | --- | --- | --- |
| v1.0 | 2026-12-11 | 初稿：门禁 A/B 通过；推荐 MVP=只读数据看板；定义五层架构、接口切换抽象层、工具契约、安全与回滚基线。状态 draft。 | architect |
| v2.0 | 2026-12-11 | 第 1 轮返工（based_on `research-report-LOTMI-AUTO-001.md`）：F-01 重写 §8 三探针为独立可证伪、404 纯文本统一 `E_ADAPTER_PATH`、H2 独立判定、H3 用 noproxy/代理对比 + 405 来源判别；F-02 补 §11 可执行 runbook + LKG 产物 + Mock 数据声明 + LotmiNativeAdapter 列阶段交付项；F-03 补 §6.2 canonical 摘要范围、服务端原子状态、确认人二次鉴权、审计绑定与 §12 四类测试；F-04 §5.3/§6.1 改只读语义 + endpoint/动词映射 + 同风险前提 + 价值待人工确认；F-05 §8.1 改为可计算指标与审计证据；F-06 §7 补 MCP/Skill/WorkBuddy 集成层选型与阶段 0 待决项；保留 F-07 正面项。 | architect-v2 |
| v2.1 | 2026-12-12 | **GitHub/Skill 专项调研结论整合，未改动门禁 A/B/C 与 F-01~F-06 修复**（based_on 增列 `research-report-LOTMI-AUTO-001-github-skill.md`）：§1 元信息升 v2.1/draft 并补 based_on 三份报告；§4.1 补「接入层必须自研 + 强制抽象 base_url/端点版本 + 三态适配器」论证（不改动适配器本体）；§7 新增 §7.1 开源复用评估（五项目 + 浏览器三项目核实表、上游仅作设计参考不得列为生产依赖、三项 reuse-vs-build 结论、许可证规避原则、Skill 市场/本地检索结论）；§10 补浏览器路线说明（一期不引入，仅二期补充操作适配器预留位，不新增阶段）与补充待决项（mrsxs/miilv 授权、`help.lotmi.cn` 307 循环重定向正文、WorkBuddy MCP 协议版本、base_url 源码级确认）；§8 探针判据、§11 runbook、§6.2 confirm_token、§12 四类测试逐字保持不变。 | architect-v21 |
