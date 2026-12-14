# 调研报告 LOTMI-AUTO-001（架构返工·门禁 C）

> 模板来源：`C:/Users/admin/.workbuddy/skills/ai-team-workflow/templates/research-report.md`

---

## 元信息

- **report_id**: `RESEARCH-20261211-001`
- **task_id**: LOTMI-AUTO-001
- **researcher_agent**: `architect-v2`（**降级执行说明见文末 §10**：本会话未暴露 Agent 子代理派发工具，按 SKILL.md §13「不支持派发子代理的平台须人工执行调研并落盘报告后手工放行」执行；已使用自包含检索目标，逐条保留来源与访问日期，未静默取舍冲突）
- **dispatched_by**: team-lead（经 architect-v2 返工任务承接）
- **researched_at**: 2026-12-11 GMT+8（检索执行日期；各来源生成日期单列于下表）
- **status**: COMPLETED（含 6 项未解冲突与 8 项开放问题，未解冲突均并列保留，状态非 CONFLICTED 因为冲突不阻塞架构返工、仅需人工消歧）
- **objective**（架构师 prompt 问题清单，原文摘录）:
  1. Ozon/Lotmi Seller API 官方文档里 getSellerInfo / warehouse/list / product/list / posting(list) 等接口的真实 endpoint 路径与 HTTP 动词（重点确认 POST 还是 GET）；
  2. 鉴权头（Client-Id 正整数 + Api-Key UUID）、错误码语义、限流规则；
  3. 404 纯文本的可能来源（代理拦截 vs 路径错误 vs 网关），如何在探针中区分；
  4. 官方迁移/关停时间线（2026-12 限流、2027-02末~03初关停、新旧域名）；
  5. 同类 ERP/SDK 的实现方式与常见坑；
  6. 明确列出「无法从公开信息确认」的开放问题。
  - 输出契约：facts（带来源 URL + 访问日期）/ inferences / unverified / conflicts 分离；冲突并列不得静默取舍；报告落盘本路径。

## 1. 调研范围与方法

- **检索源类型**：官方 API 契约镜像与文档（apis.io artifacts、dev.ozon.ru 角色-方法映射表）、官方公告/行业媒体转述、ERP 厂商帮助中心、竞品 SDK/MCP 包文档、开源实现、社区排障文章、MCP 标准规范。
- **检索词**：`Ozon Seller API endpoint POST GET`、`Client-Id Api-Key headers`、`grpc-status code 5 Invalid Api-Key`、`/v1/warehouse/list`、`/v3/product/list`、`/v3/posting/fbs/list`、`getSellerInfo /v1/seller/info`、`404 page not found Go net/http`、`nginx proxy_pass 404 路径`、`Ozon Lotmi 迁移 关停 限流`、`ozon-mcp`、`MCP 2026-07-28 specification`。
- **方法**：先取官方契约类 artifact（最高优先级），再用竞品实现交叉验证路径与动词；对 SEO 类内容仅作为「冲突说法」收录、不作为事实来源；官方文档站 `docs.ozon.ru/api/seller/` 本次抓取失败，故以 apis.io 镜像的 artifacts（标注 generated 2026-07-20）与 dev.ozon.ru 映射表替代，并在 conflicts 中显式标注该限制。
- **未执行**：未运行任何真实 API 探针，未读取或输出密钥明文（遵守任务约束）。

## 2. 来源清单（sources）

| 索引 | 来源 URL / 文档名 | 来源类型 | 访问日期 | 生成/发布 | 可信度 |
|------|------------------|---------|---------|----------|--------|
| S1 | `https://apis.io/apis/ozonru/ozon-seller-api` | 官方文档（镜像目录） | 2026-12-11 | — | 高 |
| S2 | `https://artifacts.apis.io/ozonru/conventions/ozonru-conventions.yml` | 标准规范 | 2026-12-11 | generated 2026-07-20 | 高 |
| S3 | `https://artifacts.apis.io/ozonru/authentication/ozonru-authentication.yml` | 标准规范 | 2026-12-11 | generated 2026-07-20 | 高 |
| S4 | `https://artifacts.apis.io/ozonru/errors/ozonru-problem-types.yml` | 标准规范 | 2026-12-11 | generated 2026-07-20 | 高 |
| S5 | `https://dev.ozon.ru/start/300-Mapping-rolei-i-metodov-Seller-API/`（Seller API 角色-方法映射表） | 官方文档 | 2026-12-11 | 2024-08-15 | 高 |
| S6 | `https://www.sohu.com/a/1113478976_122889146`（Lotmi 团队访马帮纪要转述） | 官方公告转述/行业媒体 | 2026-12-11 | — | 中 |
| S7 | `https://www.trading-erp.com/guides/ozon-to-lotmi-guide` | 竞品实现（ERP 指南） | 2026-12-11 | — | 中 |
| S8 | `https://blaber.ai/zh/zhinan/lotmi-shi-shenme` | 社区实践 | 2026-12-11 | — | 中 |
| S9 | `https://npmjs.com/package/ozon-mcp` | 竞品实现（MCP Server） | 2026-12-11 | published 约 5 个月前 | 中 |
| S10 | `https://www.npmjs.com/package/generated-ozon-seller-api-client/v/1.0.0` | 竞品实现（生成的 SDK） | 2026-12-11 | — | 中 |
| S11 | `https://www.jizhangerp.com/help/orders/ozon-api-rate-limit` | 竞品实现（ERP 帮助） | 2026-12-11 | — | 中 |
| S12 | `https://developer.aliyun.com/article/1760790` | 社区实践（ERP 接入经验） | 2026-12-11 | — | 中 |
| S13 | `https://github.com/elonwoo/auto-ozon/blob/main/采集上架.md` | 竞品实现（开源） | 2026-12-11 | — | 中 |
| S14 | `https://m.cifnews.com/guide/ozon/do4mtf96` | 社区实践 | 2026-12-11 | — | 中 |
| S15 | `https://wrong.wang/blog/20181001-golang-http库路由机制` | 社区实践（Go net/http 行为） | 2026-12-11 | 2018-10-01 | 中 |
| S16 | `http://youthcamp.bytedance.com/post/7548733290011967497` | 社区实践（Go `http.NotFound` 源码） | 2026-12-11 | — | 中 |
| S17 | `https://blog.bt.cn/baota-proxy-pass-trailing-slash` | 社区实践（代理 404 排查） | 2026-12-11 | — | 中 |
| S18 | `https://modelcontextprotocol.info/specification/` | 标准规范（MCP） | 2026-12-11 | current 2026-07-28 | 高 |
| S19 | `https://blog.modelcontextprotocol.io/posts/2026-07-28/` | 官方公告（MCP） | 2026-12-11 | 2026-07-28 | 高 |
| S20 | `https://microsoft.github.io/mcp-azure-security-guide/whats-new` | 竞品实现/安全指南 | 2026-12-11 | 2026-11-26 更新 | 中 |
| S21 | `https://www.10100.com/encyclopedia/6/53896469`（及同源 SEO 页） | 其他（SEO 内容，仅作冲突来源） | 2026-12-11 | 自称 2024 | 低 |

## 3. 可核验事实（facts）

| 编号 | 事实陈述 | 来源 | 备注 |
|------|---------|------|------|
| F1 | Seller API 基址为 `https://api-seller.ozon.ru`，风格为 RPC-over-HTTP + JSON（非 RESTful）。 | S1, S2 | apis.io 明确 "POST-only endpoints under a per-operation version path" |
| F2 | **所有业务端点仅接受 POST；对 RPC 端点发 GET 返回 HTTP 405 且无响应体（artifact 标注 verified live）。** | S2, S4 | 直接推翻 v1「全 GET」论据；也是识别「是否抵达 Ozon 网关」的关键判别信号 |
| F3 | 版本号写在 URL 路径中（`/v1/...`、`/v2/...`、`/v3/...`、`/v4/...`），新版本以新路径发布，旧版本保留至弃用。 | S2 | — |
| F4 | 鉴权为双 Header：`Client-Id`（positive integer）+ `Api-Key`（UUID/secret string），HTTPS/TLS 1.3；**无 OAuth 流程、无 Bearer Token、无 scope 模型**。 | S3 | 网络流传的 `X-Client-Id`/HMAC/OAuth 说法与官方契约不符 |
| F5 | `Client-Id` 非正整数 → HTTP 400，JSON `{"code":3,"message":"Client-Id header value should be positive integer"}`。 | S3, S4 | code 3 = INVALID_ARGUMENT |
| F6 | **Api-Key 无效 → HTTP 404，但响应是 JSON `{"code":5,"message":"Invalid Api-Key, please check the key and try again"}`**。 | S3, S4 | code 5 = NOT_FOUND；**404+JSON code5 属鉴权失败，绝不可与 404 纯文本混为一谈** |
| F7 | 错误信封为 gRPC-status JSON `{code, message, details}`（非 RFC 9457 problem+json）；code 7/403 权限不足、code 16/401 缺鉴权、code 8/429 限流。 | S2, S4 | 商品级错误另见 `item_errors[].code`（S12） |
| F8 | `/v1/warehouse/list` 确实存在（官方 Warehouse 角色映射），且 conventions artifact 标注该路径 verified live 可解析。 | S2, S5 | FBS 仓库；FBO 仓库说法见 conflicts C4 |
| F9 | `/v2/product/list` 与 `/v3/product/list` 均在官方 Product 角色映射中；`/v3/product/list` 被 conventions 标注可解析，主流 SDK/MCP 使用 v3。 | S2, S5, S9, S10 | 版本选择冲突见 C6 |
| F10 | `/v2/posting/fbs/list` 与 `/v3/posting/fbs/list` 均在官方 Posting FBS 角色映射中；FBO 为 `/v2/posting/fbo/list`。 | S5, S9 | — |
| F11 | 卖家信息端点在官方角色-方法映射表中**未单列**；生成的 SDK 暴露方法 `sellerApiSellerInfo()`（暗示 `/v1/seller/api/getSellerInfo`），低可信 SEO 页声称 `GET /v1/seller/info`。 | S5, S10, S21 | **未解冲突 C1**，禁止静默取舍 |
| F12 | 限流按 Client-Id + 方法维度，超限为 code 8 / HTTP 429，需退避；多个第三方 SDK 采用 100 req/min/方法作为保守默认。 | S2, S4, S9 | 具体配额与响应头存在冲突 C2/C3 |
| F13 | 同一 SKU + 同一 warehouse_id 的库存更新限「每 2 分钟 1 次」，否则 `TOO_MANY_REQUESTS / Stock is updated too frequently`；账号级 429 需停用共用 Key 的其他工具或轮换 Key。 | S11 | 一期零写不涉及，但需在设计留位 |
| F14 | 响应体恰为 `404 page not found`、`Content-Type: text/plain; charset=utf-8` 是 Go `net/http` 默认 `http.NotFound`/`NotFoundHandler` 的标准输出（源码 `http.Error(w, "404 page not found", StatusNotFound)`）。 | S15, S16 | **说明响应来自某个 Go 服务的默认路由，而非 Ozon 的 gRPC-status JSON 网关** |
| F15 | 反向代理 `proxy_pass` 尾斜杠/路径拼接错误会让上游收到错误路径并返回 404，且该 404 不出现在后端应用日志、只表现为中间层响应。 | S17 | 代理拦截是 404 纯文本的合理来源之一 |
| F16 | **2026-12-02** Lotmi 作为面向中国卖家的独立国际电商平台发布；**2026-12-03** 原 Ozon 跨境卖家后台切换至 `seller.lotmi.cn`，老账号/店铺/商品/订单沿用；俄罗斯本土店仍在 Ozon Seller。 | S7, S8 | — |
| F17 | 新旧域名并行；**老接口自 2026-12 末开始限流、2027-02 末～03 初彻底关停**；卖家自建 API Key 交 ERP 的老授权方式仍有效，应用市场一键授权将并行上线。 | S6 | **仅见于 Lotmi 团队与 ERP 伙伴马帮交流的媒体转述，未找到官方带日期的下线公告**，可信度中 |
| F18 | 跨境物流改名：原 OGL → GLS、原 OGR → GRS；另有 2027-01-01 起进口增值税 22% 的平台口径。 | S7, S8 | 与履约模式抽象相关，一期只读不处理 |
| F19 | 同类实现共识：**全部 POST + `Content-Type: application/json`**；商品完整信息分散在多个端点需合并；查询类接口单次 ID 上限多为 20；分页用 `last_id`/`cursor`/`limit+offset`。 | S10, S12, S13, S14 | 与 F2/F3 一致 |
| F20 | `ozon-mcp`（npm 0.2.0）暴露 12 个工具，product/posting 用 v3、stocks/prices 用 v1、categories 用 v2，内置 100 req/min/方法节流。 | S9 | 可作为 MCP 工具拆分与限流的参考实现 |
| F21 | MCP 最新规范为 **2026-07-28**（无状态核心、每请求携带版本/能力元数据、移除协议级会话与初始化握手、新增 `server/discover`、Streamable HTTP 单 POST 端点、`Mcp-Method`/`Mcp-Name` 头路由、强制 Origin 校验）；上一稳定版 2025-11-25；Python/TS 等 Tier-1 SDK 已同步。 | S18, S19, S20 | 下一版目标 2027-03-30 |
| F22 | 官方文档站 `docs.ozon.ru/api/seller/` 本次抓取超时/500，未能直接读取；契约事实取自 apis.io 的 artifacts（generated 2026-07-20）与 dev.ozon.ru 映射表。 | 本次检索记录 | 时效性边界，需上线前复核 |

## 4. 推断（inferences）

| 编号 | 推断 | 依据事实 | 置信度 |
|------|------|---------|--------|
| I1 | v1 把 Seller API 写成「全 GET」是错误的；按 GET 调用真实端点会得到 405 空响应，而非 200。 | F2, F19 | **高** |
| I2 | 任务卡中 `POST /v1/warehouse/list`、`POST /v1/seller/api/getSellerInfo` 返回「404 page not found」纯文本，**最可能是请求没有抵达 Ozon 的 RPC 网关**，而是被某个 Go 服务（本地/出口代理、错误网关或错误主机路由）用默认 NotFound 处理；三种候选（代理拦截 / 路径错误 / 网关无路由）目前无法凭该现象单独区分。 | F2, F7, F14, F15 | **中高** |
| I3 | 因此「404 纯文本」不能判为 H1=false，也不能判为业务 404；它是**探针无效·环境异常**（`E_ADAPTER_PATH`），必须先做来源判别。 | F6, F7, F14, F2 | **高** |
| I4 | 判别「是否抵达 Ozon 网关」的最轻信号：对已知存在的端点发 **GET**，若得到 **405 空体** → 抵达 Ozon RPC 网关（动词错误）；若得到 **404 纯文本** → 未抵达（中间层/路径错误）。再对比 `--noproxy '*'` 与走代理的同一次请求差异，可定位代理因素。 | F2, F8, F14, F15 | 中高 |
| I5 | H2 可独立判定：只要收到 **JSON 信封**，且不是 code 5「Invalid Api-Key」（或 401/403），即说明 Key 被接受；`404 纯文本`对 H2 同样是「探针无效」而非「Key 无效」。 | F6, F7, F14 | 高 |
| I6 | Lotmi 品牌切换主要发生在卖家后台与店铺体系；API 层「兼容 Ozon Seller API」目前只有 ERP 厂商口径（S7）与「Key 生成/使用方式继续有效」（S6）支撑，**缺少官方 API 文档或新网关域名公告**，故 H1 仍应保持 `unverified_high_risk`，不能被本调研升级为 verified。 | F16, F17, F22 | 中高 |
| I7 | 2026-12 限流与 2027-02末~03初关停的时间表应作为**风险规划输入**而非硬编码停机日期；架构必须保留 base_url/endpoint 配置化与适配器可替换性。 | F17, F22 | 高 |
| I8 | 一期只读 MVP 可安全仅用四个只读端点（仓库/商品/货件/卖家信息，卖家信息含路径冲突需双候选探测），无需任何写端点；MCP 工具拆分可参考 `ozon-mcp` 的 12 工具模式但一期只暴露只读子集。 | F8–F11, F19, F20 | 中高 |

## 5. 未核实 / 开放问题（unverified）

1. **Client-Id 的具体值**：任务卡 open_question 1，env 中缺失；无公开途径可确认，需人工提供。
2. **卖家信息端点的真实路径与动词**：`/v1/seller/info` 还是 `/v1/seller/api/getSellerInfo`？GET 还是 POST？（冲突 C1）
3. **Lotmi 新 API 网关的域名/base_url**：公开信息只有买家站 `lotmi-market.com` 与卖家后台 `seller.lotmi.cn`，**未找到新 Seller API 网关域名**。
4. **404 纯文本的确切来源**：代理拦截 / 路径错误 / 网关无路由三者当前未区分；须用 H3 探针判别。
5. **是否返回 `X-RateLimit-*` 响应头**：artifact 未列出，深度检索声称存在（冲突 C2）。
6. **每个方法的具体配额数值**：100/min、1000/min、60/120/5000/5RPS 等说法互相矛盾（冲突 C3）。
7. **Api-Key 的角色与状态**：是 Admin 还是只读角色、是否已激活/过期；需探针或后台确认。
8. **FBO 仓库是否用 `/v1/cluster/list`**：仅见于第三方转述，官方映射表节选未含该角色（冲突 C4）。
9. **官方关停公告原文与日期**：未找到，现为 ERP 伙伴会议纪要转述。
10. **部署环境**（OS / Python 版本 / 是否已有 Web 服务）与出口是否需要代理白名单：任务卡 open_question 2、4。
11. **WorkBuddy 侧 MCP 支持的协议版本与身份传递方式**：决定了 §7 选 2026-07-28 还是 2025-11-25，以及确认人身份来源。
12. **`docs.ozon.ru/api/seller/` 直接读取失败**：本次契约结论依赖镜像，上线前需以卖家后台「API 文档」页复核。

## 6. 冲突信息（conflicts）

> 不同来源相互矛盾时并列呈现，不静默取舍。

| 编号 | 议题 | 说法 A（来源） | 说法 B（来源） | 建议消歧方式 |
|------|------|--------------|--------------|-------------|
| C1 | 卖家信息端点路径与动词 | A1：`POST /v1/seller/info`（S1 深度检索）；A2：`GET /v1/seller/info`（S21 SEO 页，低可信） | B1：生成 SDK 方法 `sellerApiSellerInfo()` 暗示 `/v1/seller/api/getSellerInfo`（S10，与任务卡 v1 探针路径一致）；B2：官方角色-方法映射表两者均未列（S5） | 以**官方契约为准**：S2/S4 已证「真实端点 POST-only、GET→405」，故 GET 说法先排除；H1 探针把两个 POST 候选做配置化双候选探测，记录哪一个返回 JSON 信封；未消歧前不得硬编码单一路径 |
| C2 | 限流响应头 | 声称返回 `X-RateLimit-Limit/Remaining/Reset`（S1 深度检索） | conventions artifact 未列任何 rate-limit 头，只说超限为 429（S2） | 实现为「可选自适应」：默认保守 QPS + 退避；若实测有头则读取，无头不影响正确性 |
| C3 | 限流具体数值 | 100 req/min/方法（S9 及多篇社区）；另有 1000 req/min | 60 / 120 / 5000 次每分钟、5 RPS 等（低可信 SEO，无官方出处） | 以卖家后台各方法 "Лимиты" 标注为最终依据；默认从 100 req/min 起配，按 429 自适应降速 |
| C4 | FBO 仓库端点 | 第三方称 FBO 用 `POST /v1/cluster/list`（S1 深度检索，未在映射表节选中出现） | 官方映射表只列 `Warehouse` 角色含 `/v1/warehouse/list`（S5） | 一期只读仅用 `/v1/warehouse/list`；FBO 端点列为 unverified，不做设计前提 |
| C5 | 关停时间线的权威性 | 任务卡 baseline 与行业媒体：2026-12 末限流、2027-02末~03初关停（S6，中可信） | 未找到 Ozon/Lotmi 官方带日期的下线公告；docs 站抓取失败（S22/本次检索记录） | 作为风险规划输入，不硬编码日期；以站内信/帮助中心公告为准；架构保留切换能力 |
| C6 | 商品列表版本 | v2/product/list 在官方映射表（S5） | v3/product/list 被 S2 标注 verified live 且被主流 SDK/MCP 使用（S9, S10） | 两者可解析，优先 v3；配置化 `endpoints.product_list` 以便回退 v2 |

## 7. 接口契约（endpoint_contract）

> **动词均为显式标注，禁止「全 GET」「大致 POST」等模糊表述。**

| 端点 | HTTP 动词 | 用途 | 鉴权 | 关键参数 | 返回要点 | 来源 |
|------|----------|------|------|---------|---------|------|
| `https://api-seller.ozon.ru`（基址） | — | 统一入口，配置化可替换 | HTTPS/TLS1.3 | — | RPC-over-HTTP JSON | S1, S2 |
| `/v1/warehouse/list` | **POST** | 仓库列表（FBS；一期最小只读探针首选） | `Client-Id` + `Api-Key` | `{}`（可空 JSON body） | 200 + JSON `result[]`，含 `warehouse_id`/`name`/`status` 等 | S2, S5 |
| `/v3/product/list` | **POST** | 商品列表（一期只读） | 同上 | `filter` / `last_id` / `limit`（按方法核对上限） | 200 + JSON，含 `product_id`/`offer_id`/`visibility`，游标分页 | S2, S5, S9 |
| `/v3/posting/fbs/list` | **POST** | FBS 货件/订单列表（一期只读） | 同上 | `dir` / `limit` / `offset` / `since` / `to` | 200 + JSON `result[]`，含 `posting_number`/`status` | S5, S9, S14 |
| `/v1/seller/info` **或** `/v1/seller/api/getSellerInfo` | **POST**（GET 说法见 C1，已排除） | 卖家信息（一期只读，双候选探测） | 同上 | `{}` | 200 + JSON 卖家基础资料 | S1, S5, S10；**未消歧，见 C1** |
| `/v3/product/import` | **POST** | 商品创建/更新（**写，一期不调用**） | 同上 | `items[]`，异步返回 `task_id` | `{"result":[{"task_id":...}]}` | S13 |
| `/v4/posting/fbs/ship` | **POST** | 发货回传（**写，一期不调用**） | 同上 | 货件/装箱参数 | — | S5 |
| **任意上述端点** | **GET** | 仅作诊断探针 | 可不带 Key | — | **405 空体 = 抵达 Ozon RPC 网关；404 纯文本 = 未抵达**（F2, I4） | S2, S4 |

**错误响应判别表（供 §6.4/§8 直接引用）**：

| 现象 | 语义 | 归一化错误码 | 可否判 H1/H2 |
|------|------|-------------|-------------|
| HTTP 404 + JSON `code=5` + `message` 含 `Invalid Api-Key` | **鉴权失败**（Key 无效/过期/与 Client-Id 不匹配） | `E_AUTH` | 可判 **H2=false**；H1 仍不可判 |
| HTTP 401 / JSON `code=16`；403 / `code=7` | 缺鉴权 / 权限不足 | `E_AUTH` | 可判 **H2=false**（权限不足需区分角色） |
| HTTP 404 + **纯文本** `404 page not found`、`text/plain` | **探针无效·环境异常**（代理/路径/网关无路由） | `E_ADAPTER_PATH` | **H1/H2 均不可判**，禁止判 H1=false |
| HTTP 405 + 空体 | 抵达 Ozon 网关但动词错误（诊断信号） | 内部 `E_METHOD_PROBE` | 仅用于 H3 来源判别 |
| HTTP 429 / `code=8` | 限流 | `E_RATE_LIMIT` | 退避重试后再判 |
| HTTP 200 + JSON | 成功 | — | 可判 H1=true、H2=true |
| 连接超时/拒绝/DNS 失败 | 网络或出口不通 | `E_NETWORK` | H3 判需代理白名单 |

## 8. 生命周期与版本（lifecycle）

| 事项 | 时间 / 状态 | 来源 |
|------|------------|------|
| Lotmi 平台发布 | 2026-12-02，深圳 COM.E ON 2026 峰会 | S7, S8 |
| 卖家后台切换 | 2026-12-03 起 `seller.ozonru.cn` → `seller.lotmi.cn`；老账号/店铺/数据沿用 | S7, S8 |
| 新旧域名/接口并行 | 当前状态；卖家自建 Key 授权保留，应用市场一键授权并行上线 | S6, S7 |
| 老接口开始限流 | 2026-12 末（行业渠道口径，非官方公告） | S6 |
| 老接口彻底关停 | 2027-02 末 ～ 2027-03 初（同上，**待官方确认**） | S6 |
| 进口增值税 22% | 2027-01-01 起，平台代扣代缴 | S8 |
| 物流品牌 | OGL → GLS；OGR → GRS | S7, S8 |
| Seller API 版本演进 | v1/v2/v3/v4 并存；product/posting 主流迁至 v3，旧版保留至弃用 | S2, S5, S9 |
| MCP 规范 | 上一稳定版 2025-11-25；当前 2026-07-28；下一版目标 2027-03-30 | S18, S19 |

## 9. 对架构的直接影响（implications_for_architecture）

**假设与事实边界。** 调研证实 v1 的核心事实错误：Seller API 是 POST-only RPC-over-HTTP，GET 返回 405；因此 §5.3「全 GET，直接验证 H1/H2/H3」的论据必须删除，端点动词必须按 §7 显式映射。同时，鉴权双 Header（Client-Id 正整数 + Api-Key UUID、无 OAuth/Bearer）与错误信封（gRPC-status JSON）得到官方契约确认，§6.4 的错误码表可据此精确化。需要强调：H1「Lotmi 兼容 Ozon Seller API」仅有 ERP 厂商口径、缺官方 API 文档与新网关域名，因此**不能**因本调研升级为 verified，仍须保留 `unverified_high_risk` 与最小探针。

**404 语义统一与探针重构。** 最关键的新事实是「Invalid Api-Key」返回 **404 + JSON code=5**，而任务卡观察到的 404 是**纯文本 Go 默认 NotFound**。二者来源完全不同：前者是 Ozon API 网关的鉴权失败，后者说明请求根本没到 Ozon RPC 网关（代理拦截/路径错误/网关无路由未定）。这直接支持审查 F-01 的 retest_criteria：404 纯文本统一记 `E_ADAPTER_PATH`／探针无效，不判 H1=false、不触发切换；H2 在任一返回 JSON 信封的已确认端点上独立判定，仅 `E_AUTH` 判失败；H3 用 `curl -v --noproxy '*'` 与走代理对比，并以「GET 已知端点是否得到 405 空体」作为抵达 Ozon 网关的判别信号，而非「任意状态码即可达」。

**必须抽象/可替换的组件与人工决策。** base_url、每个端点的路径与版本必须配置化（C1 双候选、C6 版本回退），适配器可替换性从「设计偏好」升级为「关停时间表下的阶段交付项」：`LotmiNativeAdapter` 必须作为老接口关停前完成的受阶段约束交付项，并在其完成前明确只有 LKG `OzonCompatAdapter` 与 Mock 可作回滚目标（F-02）。限流按方法维度、默认保守并自适应（C2/C3 冲突不落硬编码）。Client-Id、404 来源、代理/网络、部署环境、MCP 协议版本与 WorkBuddy 身份源均升级为人类决策或最小探针项。

## 10. 返工 / 补充调研记录

| 日期 | 原因 | 补充的调研问题 | 结论变化 |
|------|------|--------------|---------|
| 2026-12-11 | 架构 v1 审查 F-01~F-04（真实动词/端点、404 来源、关停时间线） | 首次全网调研：官方契约 artifacts、角色-方法映射、ERP/SDK/MCP 实现、Go 404 行为、代理 404、MCP 规范 | 确认 POST-only + GET→405；确认 404 JSON code5=Invalid Api-Key 与 404 纯文本来源不同；弃用「全 GET」论据；保留 6 项冲突并列 |
| 2026-12-11 | **门禁 C 执行方式偏差（须人工/审查知悉）** | 本会话未提供 Agent 子代理派发工具，无法按 team-lead 指令「派 general-purpose 子代理独占调研」执行；按 SKILL.md §13 降级路径由 architect-v2 以自包含检索目标完成，逐条留痕 | 调研内容完整、来源可追溯，但**派发形式与 v2.1 门禁 C 的理想流程不一致**；建议 team-lead 在执行审查时按 §13 降级条款放行，或补派独立 researcher 复核本报告 |
| 2026-12-11 | 本报告落盘后 | 架构 v2 §3 逐条引用本报告 F/I/C 编号驱动设计；§8 探针按 §7 判别表重写 | 见 `architecture-LOTMI-AUTO-001-v2.md` |
