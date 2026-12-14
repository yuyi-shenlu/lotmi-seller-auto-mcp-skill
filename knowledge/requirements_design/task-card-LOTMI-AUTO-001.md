# 任务卡 LOTMI-AUTO-001

- **task_id**: LOTMI-AUTO-001
- **title**: Lotmi 店铺自动化系统（一期：最小闭环 MVP）
- **objective**: 以最小闭环跑通 Lotmi Seller API 自动化，并交付一个可扩展到「Web 工作台 + AI Agent 自动决策 + Skill + MCP + WorkBuddy 直接下令」的架构基线。
- **current_state**: STAGE_4_LIVE_READONLY（阶段1-3实现 + API事实校准 + 响应归一化 + F-SIGN惰性化全部完成；62测试全绿、多轮独立审查PASS；真实只读模式已切 API_PROVIDER=ozon_compat 并本地跑通，看板展示真实店铺数据 Wild path / 41 SKU / OGL物流 / 真实订单；写操作仍全禁写，阶段4.5 LotmiNativeAdapter 与阶段5 写能力需单独立项批准）
- **retry_count**: 0
- **owner**: pm（产品经理总控）
- **priority**: P0
- **created_at**: 2026-12-11 18:00 GMT+8
- **updated_at**: 2026-12-12 08:33 GMT+8
- **approval**: 用户于 2026-12-12 口头批准「开工」，授权按架构 v2.1 实施阶段 1-3（本地 Windows 先跑通，Mock 骨架零写操作）
- **env_status**: api-key.env 已由用户补充为两行 CLIENT_ID + API_KEY（仅字段名，禁止读取明文入任何输出）

## 背景
用户是 Lotmi 卖家。Lotmi 于 2026-12-02 在中国发布，由 Ozon 跨境业务升级而来，覆盖欧亚 10 国。用户希望「通过调用 API 实现店铺全自动化」，四大环节全选：商品刊登与管理、订单与履约发货、数据监控与选品、客服评价与售后。交付形态期望：部署到服务器的 Web 端、AI Agent 自动决策、Skill、MCP，以及可通过 WorkBuddy 直接下达店铺指令。起步方式：先做最小闭环 MVP。

## scope_in（范围内）
- 一期 MVP：选定一个最高价值、可真实联调的自动化闭环（由架构师基于基线诊断推荐，需人工批准）
- 统一 API 客户端层：Header 鉴权（Client-Id + Api-Key）、限流、重试、错误归一化、接口版本切换抽象层
- 可扩展架构骨架：预留商品/订单/数据/客服四大域的模块边界
- WorkBuddy 接入契约：Skill 与 MCP 的工具定义草案（一期可实现只读工具）
- 密钥安全：从 env 读取，禁止明文入日志/文档/对话

## scope_out（范围外）
- 四大域的完整功能实现（一期只覆盖 MVP 闭环）
- 生产环境部署与真实写操作（需人工审批后另行立项）
- AI 全自动决策上线（一期仅做决策建议 + 人工确认）
- 第三方 ERP 替代/迁移

## constraints（约束）
- 老 Ozon 接口据 ERP 合作伙伴披露：2026-12 末开始限流、2027-02 末～03 初关停 → 架构必须为接口切换留抽象层
- 密钥只有 UUID 格式的 Api-Key，缺 Client-Id；且沙箱探针返回 404（需用户确认网络/代理与凭证）
- 不得在对话、日志、文档中输出密钥明文
- 写操作（改价、发货、回复）必须支持 dry-run 与人工确认
- 遵守 ai-team-workflow 门禁 A/B、独立审查、最多 2 轮返工、重大变更人工审批

## baseline_diagnosis_refs（门禁 A 强制，非空）
1. **平台与技术调研报告（2026-12-11）**：Lotmi = Ozon 跨境升级，官方后台 seller.lotmi.cn；Seller API 兼容 Ozon，主机 api-seller.ozon.ru；鉴权需 Client-Id（正整数）+ Api-Key（UUID）双 Header；老接口 2026-12 末限流、2027-02 末～03 初关停；履约模式 GRS/FBS/FBP。来源：百度百科、亿邦动力、店小秘帮助中心、夸夸跨境、apis.io 安全探针档案、trading-erp 迁移指南。
2. **连通性探针（2026-12-11，最小验证）**：对 api-seller.ozon.ru 的 `/v1/seller/api/getSellerInfo` 与 `/v1/warehouse/list` 发送 POST（Client-Id=1 占位 + env 中的 Api-Key），均返回 HTTP 404「404 page not found」纯文本（非 API JSON 错误）。结论：主机可达但路径/代理状态异常，需用户确认。
3. **凭证盘点（2026-12-11）**：`C:/Users/admin/Lotmi/api-key.env` 为 36 字节单值、UUID 格式（8-4-4-4-12）、无 `=`、无换行；判定为 Api-Key，缺 Client-Id。

## core_hypotheses（门禁 B）
- **H1**: Lotmi Seller API 与 Ozon Seller API 兼容，可用 api-seller.ozon.ru + 双 Header 调用 → `unverified_high_risk`（探针返回 404，未验证）
  - 最小探针：用户提供 Client-Id 后，对 `/v1/warehouse/list` 发一次只读请求；成功=200 JSON，失败=按错误码判定
  - 成本：<15 分钟
- **H2**: env 中的 UUID 是有效且未过期的 Api-Key → `unverified_high_risk`
  - 最小探针：同 H1，错误码 5「Invalid Api-Key」即判失败
- **H3**: 沙箱/服务器出口可直连 Lotmi API（无需代理白名单）→ `unverified_minimal_probe`
  - 最小探针：curl -I 主机根路径检查响应头
- **H4**: 一期 MVP 闭环可只用只读 + 人工确认写操作完成，无需全自动写权限 → `verified_in_literature`（主流 ERP 与工作流安全实践均支持先只读后写入）

## acceptance_criteria（验收标准）
- 架构文档含门禁 A 基线诊断依据章节、门禁 B 核心假设与最小验证章节
- 每个未验证假设附最小探针计划（描述/成本/成功失败标准）
- 架构明确四大域模块边界、接口契约、密钥管理、dry-run 机制、接口切换抽象层
- 明确一期 MVP 范围与后续扩展路径，且 MVP 范围需人工批准
- 执行审查 Agent 独立审查通过（verdict = PASS）

## open_questions
1. Client-Id 在哪里？（env 中缺失，真实联调必需）
2. 沙箱/部署服务器出口是否需要代理白名单才能访问 api-seller.ozon.ru？
3. 一期 MVP 选哪个闭环？（架构师推荐后人工批准）
4. 部署服务器环境（OS、Python/Node 版本、是否已有 Web 服务）？

## relevant_files
- C:/Users/admin/Lotmi/api-key.env（密钥，禁止明文读取入文档）
- C:/Users/admin/Lotmi/knowledge/**（知识库）
