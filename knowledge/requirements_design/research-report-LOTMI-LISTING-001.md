# 调研报告 LOTMI-LISTING-001（门禁 C · 图床 SDK / 上品开源 / Skill 能力 / 跨境可达性专项）

> 模板来源：`C:/Users/admin/.workbuddy/skills/ai-team-workflow/templates/research-report.md`
> 复用基线：`research-report-LOTMI-AUTO-001-github-skill.md`（已核实项目不重复核实，仅引用其 hard constraint）

---

## 元信息

- **report_id**: `RESEARCH-20261212-LOTMI-LISTING-001`
- **task_id**: LOTMI-LISTING-001
- **researcher_agent**: `architect-listing`（本会话未提供 Agent 派发工具，故由架构 Agent 直接只读检索；未写业务代码、未跑真实探针、未读密钥明文。独立性边界：非实现方；是否满足门禁 C「派独立子代理」字面要求由 team-lead 裁定，见 §5 U0）
- **dispatched_by**: team-lead（门禁 C 编码/实现类专项调研）
- **researched_at**: 2026-12-12 GMT+8（所有 URL 访问日期均为 2026-12-12）
- **status**: COMPLETED（6 项 facts、5 项 inferences、9 项 unverified、4 项 conflicts；冲突并列保留）
- **objective**: ①COS/OSS Python SDK 现状、license、公网 URL、境内上传境外下载可行性；②GitHub 上 Ozon/Lotmi 刊登与 ERP 上架开源实现；③WorkBuddy Skill 市场/本地 skill 的图片→标题与表格导入能力；④图片跨境可达性方案；⑤列出无法从公开信息确认的开放问题。
- **约束遵守**：未写/改业务代码；未跑真实 API 探针；未读取或输出任何密钥；GitHub 元数据经只读 API；Skill 市场仅 `action=search`，未安装任何 Skill/Plugin。

## 1. 方法与来源清单

检索源：GitHub REST API（`api.github.com/repos/...` 取 Stars/Forks/License/pushed_at）、原始 README（`raw.githubusercontent.com`）、腾讯云/阿里云官方文档站、PyPI/conda-forge 元数据、WorkBuddy `search_and_install_skills`（只读 search）、本地 `available_skills` 列表、委派式 `domain_search` 多源调研（返回摘要 + references）。

| 索引 | 来源 URL / 文档名 | 类型 | 访问日期 |
|---|---|---|---|
| S1 | `https://api.github.com/repos/tencentyun/cos-python-sdk-v5` | GitHub API | 2026-12-12 |
| S2 | `https://github.com/conda-forge/staged-recipes/issues/35993`（cos-python-sdk-v5 1.9.46 / MIT / 活跃） | PyPI 元数据转述 | 2026-12-12 |
| S3 | `https://cloud.tencent.com.cn/document/faq/436/30740`、`https://cloud.tencent.com.cn/document/product/436/6224`、`https://developer.cloud.tencent.com/ask/234551` | 腾讯云官方文档 | 2026-12-12 |
| S4 | `https://cloud.tencent.com/document/product/845/38864`、`https://intl.cloud.tencent.com/ind/document/product/436/33406` | 腾讯云全球加速文档 | 2026-12-12 |
| S5 | `https://api.github.com/repos/aliyun/aliyun-oss-python-sdk` | GitHub API | 2026-12-12 |
| S6 | `https://api.github.com/repos/aliyun/alibabacloud-oss-python-sdk-v2` | GitHub API | 2026-12-12 |
| S7 | `https://www.alibabacloud.com/help/tc/oss/developer-reference/python-download-using-a-presigned-url`、`https://help.aliyun.com/en/oss/use-a-fixed-file-url-to-access-a-file`、`https://developer.aliyun.com/ask/9201` | 阿里云官方文档 | 2026-12-12 |
| S8 | `https://help.aliyun.com/zh/oss/user-guide/access-oss-via-bucket-domain-name` | 阿里云官方文档 | 2026-12-12 |
| S9 | `https://www.alibabacloud.com/help/tc/oss/user-guide/how-to-ensure-an-object-is-previewed-when-you-access-the-object`、`https://help.aliyun.com/en/oss/user-guide/0048-00000114` | 阿里云官方文档（强制下载规则） | 2026-12-12 |
| S10 | `https://api.github.com/repos/miaorrr8888-cloud/ozon-product-uploader` + `https://raw.githubusercontent.com/miaorrr8888-cloud/ozon-product-uploader/main/README.md` | GitHub API + README | 2026-12-12 |
| S11 | `https://api.github.com/repos/irenicaa/ozon-seller` | GitHub API | 2026-12-12 |
| S12 | `research-report-LOTMI-AUTO-001-github-skill.md`（前次门禁 C，含 5 MCP/Skill 硬指标） | 既有调研文档 | 2026-12-12 |
| S13 | `search_and_install_skills(action=search)`，两组关键词：`["图片生成商品标题","俄语 listing title","image product recognition","跨境电商 上品","excel csv 表格导入"]`、`["Excel 批量导入 解析","Ozon 俄语标题生成","商品属性提取 图片","CSV 数据校验 模板","批量上品 ERP"]` | Skill 市场只读检索 | 2026-12-12 |
| S14 | 本会话 `available_skills` 列表（本地 skill） | 本地能力清单 | 2026-12-12 |
| S15 | `domain_search`（委派式多源调研，query：COS/OSS SDK 现状、许可证、公网 URL、跨境下载可行性），references [1]–[16] | 委派调研 + 多源 | 2026-12-12 |
| S16 | `https://cloud.tencent.com.cn/developer/article/2022110`（COS 跨境访问最佳实践） | 腾讯云开发者社区 | 2026-12-12 |
| S17 | `https://www.alibabacloud.com/help/zh/oss/user-guide/accelerated-management/`、`https://intl.aliyun.com/help/zh/doc-detail/366473.htm`、`https://intl.aliyun.com/help/zh/doc-detail/311011.htm` | 阿里云加速最佳实践 | 2026-12-12 |

## 2. 可核验事实（facts）

| 编号 | 事实 | 来源 | 备注 |
|---|---|---|---|
| F1 | `tencentyun/cos-python-sdk-v5`：217 stars / 132 forks / Python / **MIT** / created 2017-07-24 / pushed **2026-12-11** / 7 open issues / 未 archived。PyPI 最新约 1.9.46。 | S1, S2, S15-[2] | 活跃维护 |
| F2 | COS 公有读私有写对象的 URL 可直接访问、无需签名：`https://<bucket>.cos.<region>.myqcloud.com/<key>`；私有读写需带签名否则 `AccessDenied`。 | S3, S15 | 直接可作为 Lotmi `images` 字段 |
| F3 | COS 全球加速域名 `<bucket>.cos.accelerate.myqcloud.com`，就近接入 + 内网专线回源，上传下载均加速；需单独计费（中国大陆↔海外上下行 1.25 元/GB，CDN 回源 0.15 元/GB）；金融云不支持。 | S4, S15-[11][12] | bucket 级操作不能用加速域名 |
| F4 | `aliyun/aliyun-oss-python-sdk`（包 `oss2`）：994 stars / 355 forks / Python / **MIT** / created 2015-12-05 / pushed **2025-01-03** / 108 open issues / 未 archived。 | S5 | V1 成熟但近 11 个月无 push |
| F5 | `aliyun/alibabacloud-oss-python-sdk-v2`（包 `alibabacloud-oss-v2`）：53 stars / 8 forks / **Apache-2.0** / created 2024-09-11 / pushed 2026-12-01 / 5 open issues；Python ≥3.8；V4 签名必须填 region；V1→V2 为破坏性变更。 | S6, S15-[3][4] | 官方主推换代方向 |
| F6 | OSS 公有读对象可用固定 URL `https://<bucket>.<endpoint>/<key>` 长期访问；私有对象须签名；预签名 V4 最长 7 天（STS 更短）。传输加速域名 `oss-accelerate.aliyuncs.com` 需开通并计费。 | S7, S8 | — |
| F7 | **OSS 默认域名/传输加速域名对图片类 MIME 强制下载**：自 2025-12-22 10:00 起，乌兰察布/河源/广州/武汉（本地地域）等新建 bucket，访问 image/jpeg、image/png 等返回 `x-oss-force-download: true` + `Content-Disposition: attachment`（错误码 0048-00000114）；解法为绑定自定义域名。 | S9, S15-[7][8] | 对「公网图片 URL」场景决定性差异 |
| F8 | GitHub `miaorrr8888-cloud/ozon-product-uploader`：1 star / 2 forks / Python / **MIT** / created 2026-08-19 / pushed 2026-08-19 / 0 issues；实现 1688/JSON→Ozon 刊登：`/v3/product/import`、`/v1/product/import/info`、类目树/属性/字典值、价格/库存、商品状态；默认 dry-run、`--live` 才真实写；`base_url` 可在 `config/settings.json` 配置；凭据 env/文件不落日志；依赖仅 `requests`+`Pillow`；俄语标题为本地词表，未命中回退英文并标 `NEEDS_REVIEW`。 | S10 | 高度贴合但有成熟度风险 |
| F9 | GitHub `irenicaa/ozon-seller`：3 stars / 1 fork / Python / **MIT** / created 2022-05-21 / pushed 2025-08-10 / 0 issues；dataclass 客户端，覆盖商品刊登/图片/价格/库存等。 | S11 | 停更约 16 个月 |
| F10 | 前次调研 hard constraint（不得作为生产依赖）：`mrsxs/ozon-seller-mcp`、`miilv/ozon-seller-api-skill` **无 LICENSE**；`woyaxnini/mcp-ozon-seller` **MIT + Commons Clause**（API `NOASSERTION`）；`PCDCK/ozon-mcp`（MIT）与 `DeviceIngineering/ozon-mcp-server`（MIT）分别停在 2026-04-17 / 2026-09-05；四项目均无 `base_url` 配置项；GitHub/WebSearch 未命中 Lotmi 专用 MCP/Skill。 | S12 | 本次不重复核实 |
| F11 | Skill 市场只读检索命中：`image-metadata-batch`（看图写标题关键词，批量识别图片→标题/关键词→Excel 素材表，标题≤20 字）、`cross-border-keywords`/`-pro`（中/英/俄三列关键词 + Listing SEO + 标题/五点初稿）、`ozon-product-publisher`/`-pro`（24 列模板、类目必填属性校验、中文标题翻俄语、按限额批量上传回查、Excel/CSV 转模板）、`winnerwoo-excel-auto`、`smart-data-fetch`、`excel-csv-import-robust`。**均未安装、未验证实现与授权。** | S13 | 仅能力边界参考 |
| F12 | 本地 skills 含 `workbuddy-sheetagent`（Excel/CSV 读写）、`agent-c-lister`（Temu 多语言刊登）、`linkpix-gpt-image-2-6-crossborder-image`（Ozon 等主图生成）、`miaoshou-erp-temu-semi-size-chart-manage`（尺码表）；无 Lotmi 专用本地 skill。 | S14 | — |
| F13 | 跨境下载：对象存储本身无地域出口封锁，境外服务器可用公网 URL GET 国内 bucket；问题是链路长导致时延/抖动/丢包。腾讯云建议：全球加速 → EdgeOne+加速 → CDN → GAAP → 跨地域复制到海外桶；阿里云建议：传输加速 → GA（终端节点可选 OSS）→ CDN/DCDN（可双源站）。 | S4, S15-[13][14][15][16], S16, S17 | 均为公开方案，非 Lotmi 实测 |

## 3. 推断（inferences）

| 编号 | 推断 | 依据 | 置信度 |
|---|---|---|---|
| I1 | **图床默认选 COS**：SDK 活跃（pushed 2026-12-11 vs OSS V1 2025-01-03）、MIT、公有读默认域名可直接内联图片；OSS 默认域名对图片强制下载需额外绑自定义域名，增加备案/CNAME 与 H1 探针失败面。OSS 作为适配器备选（若用户已有阿里云账号/凭证，切 env 不改代码）。 | F1,F2,F4,F5,F7 | 高 |
| I2 | 跨境可达性**无法由公开文档证明**；加速方案只降低失败概率，H1 最小探针仍为强制门禁，不得把「技术上可行」当「已验证」。 | F13 + task card H1 | 高 |
| I3 | `ozon-product-uploader` 是最贴近的可复用**设计参考**（端点与 Lotmi 上品链路一致、base_url 可配、dry-run 优先、NEEDS_REVIEW 模式），但 1 star、创建与最后 push 同日、俄语标题非多模态 AI；只借鉴流程与守卫，不作为生产依赖。 | F8, F10 | 中高 |
| I4 | 图片→俄语标题/描述应走 WorkBuddy 自身多模态（需求确认单已拍板「不额外接多模态 API」）；Skill 市场的 `image-metadata-batch` 标题≤20 字、`ozon-product-publisher` 为 Ozon 专用且未安装，均不能直接套用。 | F11, F12 + 需求确认单 | 高 |
| I5 | 表格导入优先复用 `workbuddy-sheetagent` 现有 Excel/CSV 能力；CSV 亦可用标准库，避免引入重依赖。 | F12 | 中 |
| I6 | 前次 4 个 Ozon MCP 的 hard constraint 在本任务继续生效：不可列为生产依赖；新发现的 `miaorrr8888-cloud/ozon-product-uploader` 虽为 MIT，但成熟度同类偏低，同样仅参考。 | F8, F10 | 高 |

## 4. 对架构的影响（implications_for_architecture）

1. 图床选型在架构第 7 章明确为 **COS 默认 / OSS 备选**，以 `ImageHostAdapter` 协议 + env 切换实现可插拔；Mock 实现用于测试。
2. 第 8 章 H1 探针必须包含「默认域名失败 → 切全球加速域名重试」的两级路径，并记录 `all_image_failed` 错误码。
3. 上品编排参考 F8 的 dry-run/mock/live 三态与 `NEEDS_REVIEW`，但不复用其代码；复用 lotmi-auto 的 ConfirmationGate/AuditLogger/SellerApiClient/限流。
4. AI 草稿层输入为图片 + 表格，输出草稿清单 JSON；标题≤255 俄语，人工审核点保留。
5. 表格模板字段与统一错误码见架构第 6 章；市场 Skill 仅作能力边界，不写入依赖清单。

## 5. 未核实 / 开放问题（unverified）

- **U0**：本会话无 Agent 派发工具，门禁 C「派独立调研子代理」字面要求未满足；本报告由 architect-listing 直接只读检索完成，需 team-lead 裁定是否接受。
- **U1**：Lotmi 境外服务器是否真能下载国内 COS/OSS 图片（H1）——公开资料只证明方案存在，未证明该站点可达。
- **U2**：Lotmi 图片校验是否对域名/Referer/防盗链有隐性要求（文档只说公网 URL、无需授权）。
- **U3**：Skill 市场条目的实际实现、许可证、是否支持俄语/255 字、base_url 可配性——仅读描述，未安装。
- **U4**：OSS V2 SDK 在图片公有读直链场景的完整行为（本次仅核到 V1 固定 URL 与 V2 签名 API）。
- **U5**：COS/OSS 账号、bucket、region 与凭证何时由用户提供（需求单 open question）。
- **U6**：是否有 Lotmi 沙箱可测写操作（前次调研未见）。
- **U7**：图片像素/体积/背景规则、标题 255 vs 500、描述属性 `id:4191` 语义、`moderate_status` 枚举（平台调研报告未核实项）。
- **U8**：`ozon-product-uploader` 的 base_url 改为 `api-seller.lotmi.cn` 后是否全部端点兼容（双 Header 一致，但版本/错误码差异未验证）。
- **U9**：腾讯云/阿里云官方价格与强制下载规则可能调整，落地前需控制台实测。

## 6. 冲突信息（conflicts）

| 编号 | 议题 | 说法 A | 说法 B | 处理 |
|---|---|---|---|---|
| C1 | 前次调研结论「四个 Ozon MCP 均无 base_url 配置」 vs 本次 `ozon-product-uploader` 有 base_url | S12 四项目均无 | S10 有 `config/settings.json.base_url` | 非同一项目集合；并列保留，不推翻前次 hard constraint |
| C2 | OSS SDK「最新 2.18.3（镜像站）」 vs GitHub pushed 2025-01-03 vs PyPI 2.19.1 | S5/S15-[16] 2.19.1 | 镜像站 2.18.3 / 2023-10-30 | 以 GitHub API + PyPI 为准；镜像滞后，记为冲突 |
| C3 | COS stars 217（API） vs 213（S15-[1] 快照） | S1 217 | S15-[1] 213 | 时间点差异，以 2026-12-12 API 实测 217 为准 |
| C4 | 公有读直链「均可内联」 vs OSS 默认域名强制下载 | S7 通用固定 URL 文档 | S9/S15-[8] 2025-12-22 起部分地域强制下载 | 以更具体的新规为准；OSS 需自定义域名，COS 无此限制 |

## 7. 约束遵守声明

未写/改任何业务代码；未跑任何真实 API 探针；未读取或输出 `api-key.env` 或任何密钥明文；GitHub 元数据仅经只读 API/README；Skill/Plugin 市场仅只读检索未安装；调研中使用的只读检索结果已落盘本报告，未修改任何既有代码或文档。
