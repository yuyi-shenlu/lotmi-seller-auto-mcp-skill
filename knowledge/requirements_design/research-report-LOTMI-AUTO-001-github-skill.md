# 调研报告 LOTMI-AUTO-001（门禁 C · GitHub / Skill 可复用能力专项）

> 模板来源：`C:/Users/admin/.workbuddy/skills/ai-team-workflow/templates/research-report.md`
> 输入材料：`C:/Users/admin/Lotmi/待读.md`（其数字与结论一律视为待核实声明，不直接采信）
> 背景报告：`research-report-LOTMI-AUTO-001.md`（architect-v2，2026-12-11）

---

## 元信息

- **report_id**: `RESEARCH-20261212-002`
- **task_id**: LOTMI-AUTO-001
- **researcher_agent**: `researcher-github-skill`（team `_auto_929bc986-3255-466b-ad5c-d9b4b300887c` 独立调研子代理）
- **dispatched_by**: team-lead（门禁 C 编码/实现类专项调研）
- **researched_at**: 2026-12-12 GMT+8（各 URL 访问日期均为 2026-12-12，见 §2）
- **status**: COMPLETED（含 5 项未核实、4 项与输入材料冲突；冲突并列保留；结论不阻塞架构选型）
- **objective**（task 摘要）:
  1. 逐项核实 4 个 GitHub 仓库与 1 个 Skill 仓库的存在性/Stars/更新时间/License/语言/工具数/MCP 属性/活跃度；
  2. 核实本地 `~/.workbuddy/skills/` 与 Skill/Plugin 市场是否有 Ozon/Lotmi/电商可复用能力；
  3. 给出 API 接入层 / MCP Server / Web 只读看板三组件的 reuse-vs-build 结论；
  4. 列出 Ozon MCP 用于 Lotmi 的兼容性验证点与许可证风险；
  5. 评估 Playwright MCP / Browser Use 作为补足路线的可行性及一期是否引入。
- **约束遵守**：未写任何业务代码；未跑真实 API 探针；未读取或输出任何密钥明文；GitHub 元数据全部经只读 API / 公开 README 获取；URL 抓取失败最多重试一次。

## 1. 调研范围与方法

- **检索源类型**：GitHub REST API（`api.github.com/repos/...`，用于 Stars/Forks/License/语言/pushed_at/archived 等硬指标，可信度高）、GitHub 原始 README / SKILL.md（`raw.githubusercontent.com`，用于核对工具数、鉴权头、base_url 可配置性、限流、许可证声明）、GitHub 仓库 contents API（文件结构核对，如 Skill 的 `SKILL.md`/`swagger.json`/`scripts/`）、本地 skill 目录枚举、WorkBuddy Skill 市场（`search_and_install_skills`）与 Plugin/Connector 市场（`search_plugins`）只读检索、WebSearch 兜底检索 Lotmi 专用项目。
- **检索词**：GitHub 仓库全名 5 个（DeviceIngineering/ozon-mcp-server、mrsxs/ozon-seller-mcp、PCDCK/ozon-mcp、woyaxnini/mcp-ozon-seller、miilv/ozon-seller-api-skill）；浏览器路线 3 个（microsoft/playwright-mcp、browser-use/browser-use、ChromeDevTools/chrome-devtools-mcp）；Skill 市场关键词 `["Ozon Seller API","Ozon marketplace","Lotmi 店铺管理","跨境电商 卖家 API","ecommerce seller API"]` 与 `["Lotmi","Ozon MCP server","seller dashboard","店铺数据看板"]`；Plugin 市场意图「Ozon/Lotmi Seller API 店铺自动化」+关键词 `Ozon/Lotmi/跨境电商/seller API/电商店铺`；WebSearch `Lotmi seller API MCP server github open source 2026`。
- **方法**：先取 GitHub API 硬指标（不被 README 自我宣传影响的客观数值），再读 README 逐条核对输入材料中的「工具数/端点数/许可证/可配置性」，凡 README 与 API 数值冲突或 README 内部不一致均记入 §6；Skill 市场只做只读检索，未安装任何 Skill/Plugin。
- **未执行**：未克隆任何仓库、未执行任何脚本、未发起真实 Ozon/Lotmi API 请求；base_url 可配置性结论仅基于公开 README 的环境变量清单与文字声明，**未做源码级穷尽验证**（列为 §5 未核实）。

## 2. 来源清单（sources）

| 索引 | 来源 URL / 文档名 | 来源类型 | 访问日期 | 可信度 |
|------|------------------|---------|---------|--------|
| S1 | `https://api.github.com/repos/DeviceIngineering/ozon-mcp-server` | GitHub 开源实现 | 2026-12-12 | 高 |
| S2 | `https://raw.githubusercontent.com/DeviceIngineering/ozon-mcp-server/main/README.md` | GitHub 开源实现 | 2026-12-12 | 中（自述，已与 S1 交叉） |
| S3 | `https://api.github.com/repos/mrsxs/ozon-seller-mcp` | GitHub 开源实现 | 2026-12-12 | 高 |
| S4 | `https://raw.githubusercontent.com/mrsxs/ozon-seller-mcp/main/README.md` | GitHub 开源实现 | 2026-12-12 | 中（自述） |
| S5 | `https://api.github.com/repos/mrsxs/ozon-seller-mcp/contents/` | GitHub 开源实现 | 2026-12-12 | 高 |
| S6 | `https://api.github.com/repos/PCDCK/ozon-mcp` | GitHub 开源实现 | 2026-12-12 | 高 |
| S7 | `https://raw.githubusercontent.com/PCDCK/ozon-mcp/main/README.md` | GitHub 开源实现 | 2026-12-12 | 中（自述） |
| S8 | `https://api.github.com/repos/woyaxnini/mcp-ozon-seller` | GitHub 开源实现 | 2026-12-12 | 高 |
| S9 | `https://raw.githubusercontent.com/woyaxnini/mcp-ozon-seller/main/README.md` | GitHub 开源实现 | 2026-12-12 | 中（自述） |
| S10 | `https://api.github.com/repos/miilv/ozon-seller-api-skill` | GitHub 开源实现 | 2026-12-12 | 高 |
| S11 | `https://api.github.com/repos/miilv/ozon-seller-api-skill/contents/` + `/contents/scripts` | GitHub 开源实现 | 2026-12-12 | 高 |
| S12 | `https://raw.githubusercontent.com/miilv/ozon-seller-api-skill/main/SKILL.md` | GitHub 开源实现 | 2026-12-12 | 高 |
| S13 | `https://api.github.com/repos/microsoft/playwright-mcp` | GitHub 开源实现 | 2026-12-12 | 高 |
| S14 | `https://api.github.com/repos/browser-use/browser-use` | GitHub 开源实现 | 2026-12-12 | 高 |
| S15 | `https://api.github.com/repos/ChromeDevTools/chrome-devtools-mcp` | GitHub 开源实现 | 2026-12-12 | 高 |
| S16 | 本地目录 `C:/Users/admin/.workbuddy/skills/` | Skill 市场能力（本地） | 2026-12-12 | 高 |
| S17 | `search_and_install_skills`（action=search，2 组关键词） | Skill 市场能力 | 2026-12-12 | 高 |
| S18 | `search_plugins`（type=connector） | Skill 市场能力 | 2026-12-12 | 高 |
| S19 | `https://help.lotmi.cn/zh/api/intro` | 官方文档 | 2026-12-12 | 低（重定向循环，未取到正文，记 unverified） |
| S20 | `https://help.lotmi.cn/` | 官方文档 | 2026-12-12 | 中（仅取到平台介绍，无 API 细节） |
| S21 | WebSearch `Lotmi seller API MCP server github open source 2026` | 社区实践/搜索 | 2026-12-12 | 低（无 Lotmi 专用项目命中） |

## 3. 可核验事实（facts）

> 每条可追溯到 §2 来源索引；数值以 GitHub API 为准，README 自述标注为「自述」。

| 编号 | 事实陈述 | 来源 | 备注 |
|------|---------|------|------|
| F1 | 5 个候选仓库**全部真实存在且 public、未 archived**。 | S1,S3,S6,S8,S10 | API 均返回 200 + full_name 精确匹配 |
| F2 | DeviceIngineering/ozon-mcp-server：17 stars、11 forks、Python、MIT、`created_at=2026-06-14`、`pushed_at=2026-09-05`、0 open issues。 | S1 | 输入材料「17 stars / 11 forks / Python / MIT」**核实为真** |
| F3 | 该项目 README 自述 156 tools、Docker+SSE、Web dashboard、self-diagnostics、multi-store（`shop_id`）；Seller API 用 `Client-Id`/`Api-Key` 头，Performance API 用 OAuth `client_credentials`。 | S2 | 自述；README 内部另有「151 narrow tools」表述（见 C1） |
| F4 | 该项目环境变量清单为 `MCP_AUTH_TOKEN`/`HEALTH_CHECK_INTERVAL_MIN`/`PORT`/`OZON_TOOLSETS`/`OZON_MAX_RESPONSE_CHARS`/`DATA_DIR`/`OZON_CLIENT_ID`/`OZON_API_KEY`/`OZON_PERF_CLIENT_ID`/`OZON_PERF_CLIENT_SECRET`，**无 base_url/host 可配置项**；README 以固定表列出 `api-seller.ozon.ru` 与 `api-performance.ozon.ru`。 | S2 | 关键兼容性事实（见 §10） |
| F5 | mrsxs/ozon-seller-mcp：0 stars、0 forks、**JavaScript**、**license=null（无许可证）**、`created_at=2026-10-26`、`pushed_at=2026-11-14`。 | S3 | 输入材料「0 stars」为真；「Node.js」实为 JavaScript（实现语言），Node≥20.18 为运行环境要求（S4） |
| F6 | 该项目 README 自述：基于俄文官方 OpenAPI（2026-10-26 快照）**482 个接口**、6 组合工具、默认只暴露 25 工具、默认只读且写操作发送前拦截、`npx ozon-seller-mcp@latest`、`@modelcontextprotocol/server` 2.4.0、52 个单元/契约测试。 | S4 | 与输入材料一致（自述层面） |
| F7 | mrsxs 仓库根目录存在 `ozon-seller-assistant.skill`（文件，6990B）与 `skills/ozon-seller-assistant/`（目录），以及 `spec/`/`src/`/`tests/`/`bin/`。 | S5 | 输入材料「附带 ozon-seller-assistant Skill」**核实为真** |
| F8 | mrsxs README 环境变量含 `OZON_CLIENT_ID`/`OZON_API_KEY`/`OZON_READ_ONLY`/`OZON_TOOLSET`/`OZON_COMPACT`/`OZON_MAX_RESULT_KB`/`OZON_OUTPUT_DIR`/`OZON_ACCESS_TOKEN`/`OZON_PERF_*`/`OZON_PROXY`/`HTTPS_PROXY`，**无 base_url 配置项**；并声明「只请求官方规范中登记的接口路径」。 | S4 | 关键兼容性事实 |
| F9 | mrsxs README 自述限流/重试：官方限额接口本地窗口保护 + 5 分钟只读缓存；429/502/503/504 且 Retry-After ≤5s 只读重试一次，写请求从不自动重试。 | S4 | 功能成熟度证据 |
| F10 | PCDCK/ozon-mcp：**27 stars**、11 forks、Python、MIT、`created_at=2026-04-17`、`pushed_at=2026-04-17`（创建后再无 push）、4 open issues。 | S6 | 输入材料未给 stars；真实为 27（高于 DeviceIngineering）；**活跃度风险**：最后 push 距访问日约 8 个月 |
| F11 | PCDCK README 自述 466 方法（420 Seller + 46 Performance）、15 高层工具、4 种游标自动分页、`ozon_fetch_all`、429 指数退避 + Retry-After、统一错误信封、13 个工作流、read/write/destructive 安全分级、订阅层级门禁、274 个测试 FastMCP stdio。 | S7 | 「466 方法 / 15 工具 / 自动分页限流」核实为真（自述层面） |
| F12 | PCDCK 环境变量仅 `OZON_CLIENT_ID`/`OZON_API_KEY`/`OZON_PERFORMANCE_CLIENT_ID`/`OZON_PERFORMANCE_CLIENT_SECRET`，**无 base_url 配置项**。 | S7 | 关键兼容性事实 |
| F13 | woyaxnini/mcp-ozon-seller：**8 stars**、2 forks、**TypeScript**、license=`NOASSERTION`（Other）、`created_at=2026-04-17`、`pushed_at=2026-04-17`。 | S8 | 输入材料未给 stars/license/语言，此处补实 |
| F14 | woyaxnini README 自述 26 tools / 7 groups / stdio + HTTP 双模式、429 指数退避（1s→2s→4s）；许可证写为 **MIT + Commons Clause**，原文「Selling as a hosted service requires author's permission」。 | S9 | **商业托管受限**，与 MIT 徽章/API 的 NOASSERTION 需区分（见 C4） |
| F15 | woyaxnini 环境变量仅 `OZON_CLIENT_ID`/`OZON_API_KEY`/`MCP_TRANSPORT`/`MCP_PORT`，**无 base_url 配置项**。 | S9 | 关键兼容性事实 |
| F16 | miilv/ozon-seller-api-skill：**4 stars**、2 forks、JavaScript、**license=null**、`created_at=2026-03-31`、`pushed_at=2026-04-30`、1 open issue。 | S10 | 输入材料未给 stars/license，此处补实 |
| F17 | 该 Skill 仓库结构为 `README.md`、`SKILL.md`(3362B)、`swagger.json`(2,705,616B)、`scripts/lookup-operation.js`(21,735B)；`scripts/` 下仅此一个脚本。 | S11 | 输入材料「SKILL.md + swagger.json + 查询脚本」**核实为真** |
| F18 | SKILL.md 自述：把 `swagger.json` 作为**唯一 API 文档真源**，通过 `scripts/lookup-operation.js` 做只读查询/`--details`/`--validate`；明确「It is not a user-facing Ozon API client」；鉴权头与 base host 均从 Swagger 的 `Auth`/`Environment` doc-tag 派生；含占位符但无真实密钥。 | S12 | 这是**文档/查询辅助 Skill，不是可执行 API 客户端**（关键定位事实） |
| F19 | 本地 `~/.workbuddy/skills/` 共 30 个目录，无任何 Ozon/Lotmi/电商 Seller API 专用 skill；含 `ai-team-workflow`/`github`/`trade-site-seo-geo`/`joinfclaw-crm` 等，与本任务无关。 | S16 | 仅列目录名，未读任何配置或密钥 |
| F20 | Skill 市场检索命中 3 个相关能力：`marketplace-ru`（俄电商平台管家，Ozon/WB/YM Seller API，含鉴权向导与 FBS/FBO）、`cross-border-listing-ops`（跨境上品助手，Ozon/Yandex 上品推送）、`marketplace-tools`（俄电商开源工具库，含 MCP 服务器选型地图）；Lotmi 专用关键词检索返回空。 | S17 | 均为**未安装**的市场条目；未安装、未验证其实际实现 |
| F21 | Plugin/Connector 市场命中多个 Ozon 相关连接器：`maozierp`（Ozon 店铺/选品/上品）、`ozonwbhelper-seller-tools`（含 **lotmi 定价计算器**）、`qianmu-ozon-store-checkup`（Ozon 店铺只读巡检，附处理方法）、`menglar-ozon`、`sellerstar`、`nwi-ecommerce` 等。 | S18 | 均为第三方托管连接器，需单独授权；非可复用源码 |
| F22 | 浏览器路线 3 项目均真实活跃：`microsoft/playwright-mcp` 40,905 stars / TypeScript / Apache-2.0 / pushed 2026-12-10；`browser-use/browser-use` 123,243 stars / Python / MIT / pushed 2026-12-11；`ChromeDevTools/chrome-devtools-mcp` 63,365 stars / TypeScript / Apache-2.0 / pushed 2026-12-11。均非 archived。 | S13,S14,S15 | 通用技术，非 Lotmi 专用插件 |
| F23 | `https://help.lotmi.cn/zh/api/intro` 抓取返回 >10 次重定向失败；`https://help.lotmi.cn/` 可加载，仅显示平台介绍（新国际电商平台、覆盖欧亚 10 国、7400 万客户），无 Seller API 契约细节。 | S19,S20 | 输入材料「官方文档入口」存在但 API intro 页本次未能取到正文 |
| F24 | WebSearch 未命中任何 Lotmi 专用 MCP/Skill 开源项目；命中项均为 Amazon/其他平台 seller agent 或无关项目。 | S21 | 与输入材料「未找到 Lotmi 专用项目」一致，但不能证明绝对不存在 |

## 4. 推断（inferences）

| 编号 | 推断 | 依据事实 | 置信度 |
|------|------|---------|--------|
| I1 | 输入材料「Ozon MCP 做基础 + Lotmi 兼容改造」思路的**技术底座存在**，但四项目均无 base_url 可配置项、且 mrsxs 明确「只请求官方规范登记路径」，因此**不能零改造直接指向 Lotmi 网关**；至少需 fork 后改 host 常量/白名单。 | F4,F8,F12,F15 | **高** |
| I2 | 一期只读 MVP 若选 MCP Server，**mrsxs/ozon-seller-mcp 的功能契合度最高**：默认只读 + 写拦截 + 官方 Schema 严格校验 + 组合只读工具 + 本地限流缓存，直接对应「只读看板 + API 接入层」诉求；但其**无许可证**是硬阻断（不可商用分发/衍生需授权），且 0 stars、约 1 个月历史，维护风险高。 | F5,F6,F8,F9,F22 | 中高 |
| I3 | DeviceIngineering 与 PCDCK 是更「可许可使用」的 MIT 参考（156 工具完整能力 / 466 方法 15 工具 + 工作流），但 pushed_at 分别停在 2026-09-05 与 2026-04-17，**活跃度弱于浏览器路线项目**；作为「代码参考」而非「直接依赖」更稳妥。 | F2,F3,F10,F11,F22 | 中高 |
| I4 | miilv Skill 的价值**仅在 API 文档查询/参数理解**（Swagger 驱动），不能充当 API 调用客户端；一期若要「让 AI 理解 Lotmi 接口」，应复用其 `swagger.json` 结构思路换成 Lotmi schema 自建，而非直接装原 Skill（无 license 且源为 Ozon）。 | F16,F17,F18 | 高 |
| I5 | 三组件的合理分工应为：API 接入层**自研**（双 Header/限流/退避/错误归一化强绑定 Lotmi 契约且需适配关停切换）；MCP Server **参考 mrsxs/PCDCK 设计后自研只读子集**（许可证与 base_url 双重约束）；Web 只读看板**自研轻量页**（现有项目 dashboard 均为 Ozon 业务语义，且 DeviceIngineering 的 dashboard 依赖其 Python/FastAPI 全栈，移植成本高）。 | F4,F8,F9,F11,F12,F15,F18,F22；背景报告 F1–F7 | 中高 |
| I6 | 浏览器路线**技术成熟度高但一期不引入**：三项目均高星活跃；但只读 MVP 的数据应来自结构化 API，浏览器路线引入登录态/反爬/页面变更维护成本，且写操作不在一期范围；作为二期「API 覆盖不到的后台写操作」预留接口更合理。 | F22；背景报告 F16–F19 | 高 |
| I7 | Skill/Plugin 市场里 `marketplace-ru` 等虽覆盖 Ozon Seller API，但均为**第三方封装、需授权、非源码复用**，且不含 Lotmi；仅可作为「竞品能力边界」参考，不构成一期可复用实现。 | F20,F21,F24 | 中高 |

## 5. 未核实 / 开放问题（unverified）

1. **base_url 是否可通过源码层面配置**：四个 MCP 项目 README 均未列 base_url 环境变量，但本次**未克隆源码做穷尽验证**（如 mrsxs `src/` 是否读取额外 env），不能 100% 排除硬编码可改；需在采用前做源码级确认。
2. **mrsxs「8 次提交」**：输入材料声称，本次仅核到 0 stars 与 pushed_at，**未核 commits 总数**，记为 unverified。
3. **License 细节**：mrsxs `license=null`、miilv `license=null` 仅表示 GitHub 未识别到标准 LICENSE 文件；是否仓库内含非标准授权文本、作者是否口头授权，未核实；woyaxnini 的 `NOASSERTION` 对应 README 的 MIT+Commons Clause，具体条款未逐字审阅。
4. **`help.lotmi.cn/zh/api/intro` 正文**：重定向循环，未取到 Seller API 契约；Lotmi base_url / 鉴权头 / 版本是否完全一致仍依赖 ERP 厂商口径（见背景报告 F16/F17），需人工从卖家后台 API 文档页复核。
5. **Skill/Plugin 市场条目的真实实现与授权条件**：仅读市场描述，未安装、未查看源码、未确认「lotmi 定价计算器」是否真连 Lotmi API。
6. **WorkBuddy 运行时对 MCP 协议版本的实际支持**：背景报告 C/§5-11 未解；影响选 2025-11-25 还是 2026-07-28 规范的 MCP Server 实现。
7. **DeviceIngineering「156 vs 151」工具数**：README 内部两处不一致，以何为准未定（见 C1）。

## 6. 冲突信息（conflicts）

> 输入材料声明与核实结果并列，不静默取舍。

| 编号 | 议题 | 说法 A（输入材料/自述） | 说法 B（核实结果） | 建议消歧方式 |
|------|------|--------------|--------------|-------------|
| C1 | DeviceIngineering 工具数 | 156 工具（材料 & README 主标题/徽章/架构段） | README 设计决策段与环境变量表写「151 narrow tools / empty means all 156」 | 以 `docs/tools.md` 或运行时 `tools/list` 为准；采用时实测计数 |
| C2 | mrsxs 语言与许可证 | 材料称 Node.js/npx、未提 license | API 语言为 JavaScript（Node 是运行环境）、**license=null 无许可证** | 以 API 为准；无 license 视为不可商用复用，除非获作者授权 |
| C3 | PCDCK / woyaxnini 的 stars/活跃度 | 材料未给 stars、暗示可参考 | PCDCK 27 stars 但 pushed_at 停在 2026-04-17；woyaxnini 8 stars、TypeScript、MIT+Commons Clause | 采用前按 pushed_at 判断维护风险；商业托管需避开 Commons Clause 项 |
| C4 | woyaxnini 许可证 | 徽章/README 写 MIT | GitHub API 为 `NOASSERTION`，README 正文为 MIT + Commons Clause（托管销售需授权） | 以 LICENSE 文件原文为准；商业部署默认视为受限 |
| C5 | 「未找到 Lotmi 专用 MCP/Skill」 | 材料结论 | 本次核实：GitHub/WebSearch 未命中，但 Skill/Plugin 市场存在 Ozon 相关能力与 lotmi 定价计算器连接器 | 「无 Lotmi 专用开源 MCP/Skill」成立；但「市场无任何 Lotmi 相关能力」不成立，需区分口径 |

## 7. GitHub 项目核实表（github_projects）

> 数值列为 GitHub API 实测（2026-12-12）；工具/端点数为 README 自述；活跃度按 pushed_at 距访问日判断。

| 项目 | URL | 存在 | Stars | Forks | 语言 | License (SPDX) | 最后 push | 工具/端点数 | 含 MCP server | 活跃度判断 | 与材料一致性 |
|------|-----|------|-------|-------|------|----------------|-----------|-------------|--------------|------------|-------------|
| DeviceIngineering/ozon-mcp-server | `https://github.com/DeviceIngineering/ozon-mcp-server` | 是 | 17 | 11 | Python | MIT | 2026-09-05 | 156（自述，另有 151 说法） | 是（stdio+SSE，Python mcp<2） | 约 3 个月未更新，中低 | 材料数值核实为真 |
| mrsxs/ozon-seller-mcp | `https://github.com/mrsxs/ozon-seller-mcp` | 是 | 0 | 0 | JavaScript | **无（null）** | 2026-11-14 | 482 端点（自述，默认 25 工具） | 是（Node，npx，`@modelcontextprotocol/server` 2.4.0） | 约 1 个月，较新但 0 stars/无 license | 0 stars 为真；「Node.js」实为 JS；许可证材料未提 |
| PCDCK/ozon-mcp | `https://github.com/PCDCK/ozon-mcp` | 是 | 27 | 11 | Python | MIT | 2026-04-17 | 466 方法 / 15 工具（自述） | 是（FastMCP stdio） | 约 8 个月未更新，低 | 材料未给 stars；方法/工具数核实为真 |
| woyaxnini/mcp-ozon-seller | `https://github.com/woyaxnini/mcp-ozon-seller` | 是 | 8 | 2 | TypeScript | **NOASSERTION**（README: MIT+Commons Clause） | 2026-04-17 | 26 工具（自述） | 是（stdio+HTTP 双模式） | 约 8 个月未更新，低 | 26 工具为真；其余材料未提 |
| miilv/ozon-seller-api-skill（Skill） | `https://github.com/miilv/ozon-seller-api-skill` | 是 | 4 | 2 | JavaScript | **无（null）** | 2026-04-30 | — | 否（文档查询 Skill，非 MCP server） | 约 7.5 个月未更新，低 | 文件结构核实为真；许可证材料未提 |

## 8. Skill 市场检索表（skill_market）

| 渠道 | 检索关键词 | 命中 | 结论 | 来源 |
|------|-----------|------|------|------|
| 本地 `~/.workbuddy/skills/` | 目录枚举 | 30 个目录，无 Ozon/Lotmi/电商 Seller 专用 | 无可复用本地 Skill；仅列目录名，未读配置/密钥 | S16 |
| Skill 市场 `search_and_install_skills` | `Ozon Seller API`/`Ozon marketplace`/`Lotmi 店铺管理`/`跨境电商 卖家 API`/`ecommerce seller API` | `marketplace-ru`、`cross-border-listing-ops`、`marketplace-tools` | 覆盖 Ozon/WB/YM 但**非 Lotmi、非源码**，仅作能力边界参考；未安装 | S17 |
| Skill 市场 `search_and_install_skills` | `Lotmi`/`Ozon MCP server`/`seller dashboard`/`店铺数据看板` | 无命中 | 无 Lotmi 专用可安装 Skill | S17 |
| Plugin/Connector 市场 `search_plugins` | Ozon/Lotmi/跨境电商/seller API/电商店铺 | `maozierp`、`ozonwbhelper-seller-tools`（含 lotmi 定价计算器）、`qianmu-ozon-store-checkup`、`menglar-ozon`、`sellerstar`、`nwi-ecommerce` 等 | 均为第三方托管连接器，需单独授权，非可复用源码；一期不引入 | S18 |
| WebSearch | `Lotmi seller API MCP server github open source 2026` | 无 Lotmi 专用项目 | 与材料「未找到」一致 | S21 |

## 9. reuse-vs-build 结论表

| 组件 | 结论 | 复用对象 / 理由 | 关键依据 |
|------|------|----------------|---------|
| (a) API 接入层（双 Header 鉴权 / 限流 / 退避 / 错误归一化） | **必须自研** | 四个 Ozon MCP 的鉴权/限流均硬编码 Ozon 语义（仅 Client-Id/Api-Key 或 Performance OAuth），无 base_url 配置；且 Lotmi 关停时间表要求适配器可替换、错误码需按背景报告 `E_ADAPTER_PATH`/`E_AUTH` 等归一化，无法直接复用 | F4,F8,F12,F15；背景报告 §7 错误判别表 |
| (b) MCP Server 工具集 | **参考后自研只读子集**（不直接复用任何上游） | 设计上最值得参考 `mrsxs`（默认只读 + 写拦截 + Schema 校验 + 组合只读工具 + 限流缓存）与 `PCDCK`（15 工具/工作流/统一错误信封/安全分级）；但 mrsxs 无 license 硬阻断、PCDCK 停更 8 个月、均无 base_url；故只读子集自研，把上游当模式参考 | F5–F9,F11,F12；§10 |
| (c) Web 只读看板 | **必须自研轻量页** | 现有 dashboard 均绑定 Ozon 业务语义与 Python/FastAPI 全栈（DeviceIngineering）；移植成本高于自建一个读 API 接入层的小页面；一期只需仓库/商品/货件/卖家信息只读视图 | F3,F11；背景报告 §7 端点契约 |

## 10. 兼容性风险与许可证风险

**兼容性验证点（Ozon MCP 能否用于 Lotmi，均需实测/源码确认）：**

1. **base_url 可配置性**：四项目 README 均无 base_url 环境变量（F4/F8/F12/F15），需 fork 改 host 常量；mrsxs 还限制「只请求官方规范登记路径」（F8），路径白名单需同步替换。
2. **鉴权头**：Seller API 双 Header `Client-Id`+`Api-Key` 与 Lotmi 口径一致（F3），但 Performance API 的 OAuth 与 Delivery 的 `OZON_ACCESS_TOKEN` 在 Lotmi 是否存在未核实。
3. **接口版本**：上游用 v2/v3（商品/货件）与 v1（仓库/价格/库存），与背景报告 C6 的版本冲突需对齐；Lotmi 是否保留全部版本未核实。
4. **端点差异 / 关停**：背景报告 F17 的 2026-12 限流、2027-02末~03初关停要求适配器可替换；上游无 LotmiNative 切换位，需自研层承担。
5. **参数/限额差异**：限流数值（100/min 等）各来源冲突（背景报告 C2/C3），上游的本地限流窗口是 Ozon 口径，不适配 Lotmi 前不可信。

**许可证风险：**

| 项目 | License | 商业部署影响 |
|------|---------|-------------|
| DeviceIngineering/ozon-mcp-server | MIT | 低风险，可商用/修改，保留版权声明即可 |
| PCDCK/ozon-mcp | MIT | 低风险（同上），但停更需自行维护 fork |
| mrsxs/ozon-seller-mcp | **无 LICENSE（null）** | **高风险**：默认「保留所有权利」，无授权即复用/分发/衍生存在侵权风险；需作者书面授权 |
| miilv/ozon-seller-api-skill | **无 LICENSE（null）** | 同上，且源为 Ozon Swagger；只可借鉴思路，不建议直接商用分发 |
| woyaxnini/mcp-ozon-seller | MIT + Commons Clause（API NOASSERTION） | **中高风险**：无法作为「托管服务出售」；若仅内部自用需逐字核对 Commons Clause 范围 |
| 浏览器三项目 | Apache-2.0 / MIT / Apache-2.0 | 低风险 |

> 结论：**不存在 GPL/AGPL 许可的候选项目**，主要风险是「无许可证」与 Commons Clause，而非 copyleft。

## 11. 浏览器路线评估

- **可行性**：三项目均真实、高星、近期活跃（F22），作为「API 覆盖不到的后台操作」补充在技术上完全可行；Playwright MCP 提供点击/输入/读取，Browser Use 提供自主任务，Chrome DevTools MCP 提供页面状态读取。
- **一期是否引入**：**建议不引入**。理由：(1) 一期 MVP 为只读数据看板，数据应来自结构化 Seller API，浏览器抓取无法提供稳定契约且与自研 API 接入层重复；(2) 需维护登录态/Cookie、验证码、页面改版，运维成本高；(3) 写操作不在一期范围，浏览器路线的核心价值（后台写操作）用不上。
- **二期预留**：在架构中保留「补充操作适配器」接口位，届时按 `microsoft/playwright-mcp`（Apache-2.0，通用）评估引入；一期仅做技术预研，不落地代码。

## 12. implications_for_architecture（对架构 v2 的影响）

**（1）设计假设证实/推翻。** 输入材料「未找到 Lotmi 专用 MCP/Skill」在 GitHub/WebSearch 口径下成立（F24），但 Skill/Plugin 市场存在 Ozon 相关能力与 lotmi 定价连接器（F21），架构不应写成「生态完全空白」。材料推荐的「Ozon MCP 做基础 + 兼容改造 + Playwright 补后台」需修正：四个候选 MCP **均无 base_url 可配置**（F4/F8/F12/F15）且许可证/活跃度各有硬伤（§10），**不能作为一期生产依赖**，只能当设计参考。

**（2）必须抽象/可替换的组件。** API 接入层（双 Header、限流/退避、gRPC-status 错误归一化）必须自研并抽象 `base_url` + 端点路径 + 版本，保留 `OzonCompatAdapter` / `LotmiNativeAdapter` / Mock 三态切换（呼应背景报告 F-02）；MCP Server 只读工具集建议按 `mrsxs` 的「默认只读 + 写拦截 + 组合工具」模式自研，许可证上避开无 LICENSE 与 Commons Clause 代码；Web 看板自研轻量页，不移植上游 dashboard。

**（3）必须升级为人类决策/验证的事项。** ① 是否向 mrsxs/miilv 作者申请授权（若想复用），否则仅借鉴思路；② `help.lotmi.cn/zh/api/intro` 正文经人工从卖家后台复核（本次重定向失败）；③ WorkBuddy 运行时 MCP 协议版本（影响自研 MCP Server 选型）；④ base_url 可配置性做源码级确认；⑤ 二期浏览器路线是否引入由产品决策。以上均不得由本调研自动「-verified」升级。

## 13. 返工 / 补充调研记录

| 日期 | 原因 | 补充的调研问题 | 结论变化 |
|------|------|--------------|---------|
| 2026-12-12 | 门禁 C 独立调研子代理派发（架构 v2 §10 曾因未派子代理降级） | 逐项核实 4 MCP + 1 Skill 仓库硬指标、文件结构、/README 可配置性；本地与线上 Skill/Plugin 市场检索；浏览器三项目核实 | 确认材料主要数值为真，但发现 mrsxs/miilv 无 license、PCDCK/woyaxnini 停更、四项目均无 base_url 配置、市场存在 Ozon 相关能力；三组件结论统一为「自研为主、上游仅参考」 |
