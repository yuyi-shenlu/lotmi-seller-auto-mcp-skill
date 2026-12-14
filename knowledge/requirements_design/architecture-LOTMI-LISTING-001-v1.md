# 架构设计 LOTMI-LISTING-001 v1（快速上品 ERP）

## 1. 文档元信息

- **doc_id**: `ARCH-LOTMI-LISTING-001-v1`
- **版本**: v1.2
- **状态**: approved（v1.1 基线经用户 2026-12-12 10:36 批准进入编码；v1.2 为用户增补细化，PM 裁定属 ③ 层边界内，随增补实现聚焦复核）
- **任务 ID**: LOTMI-LISTING-001
- **责任 Agent**: architect-listing（设计/基线维护；不编写业务代码）；v1.1 增补与审查 LOW 修正由 team-lead 执行
- **更新时间**: 2026-12-12 10:56 GMT+8
- **based_on**:
  - `knowledge/requirements_design/task-card-LOTMI-LISTING.md`
  - `knowledge/requirements_design/requirement-confirm-LOTMI-LISTING.md`
  - `knowledge/requirements_design/lotmi-listing-platform-knowledge.md`
  - `knowledge/requirements_design/lotmi-api-console-facts.md`
  - `knowledge/requirements_design/research-report-LOTMI-LISTING-001.md`（本次门禁 C）
  - `knowledge/requirements_design/research-report-LOTMI-AUTO-001-github-skill.md`（复用，不重复核实）
  - `C:/Users/admin/Lotmi/lotmi-auto/`（真实只读基线：62 测试全绿、真实 API 联调成功）

## 2. 需求摘要

在已跑通的 Lotmi 只读系统 `lotmi-auto/` 上扩展「图片 → 俄语标题/描述/属性草稿 → 批量确认 → 一次提交 → 结果追踪」闭环。一期仅 1–10 件试水：用户批量填表提供类目/尺寸/重量/价格/VAT；WorkBuddy 识别图片生成俄语草稿；用户批量确认后经 `POST /v3/product/import`（≤100 件/批）提交，以 `task_id` 轮询 `/v1/product/import/info` 汇总逐项结果。默认 dry-run；任何真实写必须有独立人工批准门槛。图床用户已拍板云对象存储，架构定 COS 为默认、OSS 为备选、Mock 用于测试。标题生成策略（用户 2026-12-12 10:33 补充）：**优先复用以往标题数据**（自身店铺现有商品经只读 API 导出 + 用户补充语料），图片识别补齐品类/品牌/材质等新词（按需），手动添加兜底。明确排除（scope_out）：库存设置开卖自动化、改价/发货/客服等其他域、大规模流水线、LotmiNativeAdapter 依赖、全自动提交（详见任务卡 scope_out）。交互形态（用户 2026-12-12 10:55 补充）：**一图流**——给图片 → 系统出候选（标题/类目/属性）→ 用户选择确认；表格只保留 AI 不可推导的实物列（重量/尺寸/价格/VAT/单位），offer_id 可自动生成。历史标题须**分词处理**（长标题拆词块 + 词频统计），AI 按图片特征选词块组合候选标题，语料外新词标 `image_new`。

## 3. 基线诊断依据（门禁 A）

任务卡 `baseline_diagnosis_refs` 三项均非空，逐条引用并说明设计驱动：

1. **`requirement-confirm-LOTMI-LISTING.md`：用户逐项确认的决策**（任务卡 §45 第 1 项）
   - 驱动：一期锁定 1–10 件、实物数据由用户填表、AI 只生成草稿、批量确认一次提交、图片托管做成可插拔模块且凭证存 env、WorkBuddy 自身看图不接外部多模态 API。→ 第 4/5/6/7 章分层与图床协议据此设计；第 10 章分阶段实施据此限定范围。
2. **`lotmi-listing-platform-knowledge.md`：285 接口 Swagger 事实基线，每条带来源**（任务卡 §45 第 2 项）
   - 驱动：图片只收公网 URL（JPG/PNG ≤30）且无二进制上传端点 → 必须有 `ImageHostAdapter`（第 5/6 章）；14 必填字段 + 类目叶子 + `is_required` 属性 + 密度 0.001–13.55 → 表格 schema 与校验层（第 6 章）；标题 255/500 冲突 → 保守 ≤255（第 6/8 章）；50 QPS + 429 `Item-Retry-After` + 100 件/批 + `task_id` 异步 → 批量编排与状态追踪（第 4/5 章）。
3. **lotmi-auto 真实联调：新基址跑通、四类真实数据解析、62 测试全绿、确认闸门/审计已验证**（任务卡 §45 第 3 项）
   - 驱动：`ConfirmationGate`（`app/governance/confirmation.py:137-303`）、`AuditLogger`（`app/governance/audit.py:16-54`）、`SellerApiClient`（`app/api/client.py:15-53`）、`EndpointContract`（`app/api/endpoint_contract.py:33-140`）、`Settings`（`app/config.py:34-192`）、50 QPS 令牌桶与退避配置（`app/config.py:68-77`）全部复用，不设计平行实现（第 4/5/7 章）。

## 4. 架构总览

在 `lotmi-auto` 基础上「扩展五层 + 复用一层」：

```
┌────────────────────────────── 人工决策面 ──────────────────────────────┐
│ 用户填表 / 类目人工确认 / 草稿审核 / 批量确认（独立二次凭据）           │
└───────────┬──────────────┬──────────────┬──────────────┬───────────────┘
            │              │              │              │
   ┌────────▼───────┐ ┌────▼────────┐ ┌───▼──────────┐ ┌─▼───────────────┐
   │ ① 表格导入层   │ │ ② 图床适配层│ │ ③ AI 草稿层  │ │ ④ 批量提交编排层│
   │ template/      │ │ ImageHost   │ │ WorkBuddy    │ │ prepare/commit  │
   │ parse/validate │ │ COS/OSS/Mock│ │ 多模态→JSON  │ │ ≤100 切片/429退避│
   └────────┬───────┘ └────┬────────┘ └───┬──────────┘ └────┬────────────┘
            │              │              │                 │
            └──────────────┴──────────────┴─────────────────┘
                                    │
                          ┌─────────▼──────────┐
                          │ ⑤ 状态追踪层        │
                          │ task_id 轮询/逐项   │
                          │ 结果/失败原因汇总   │
                          └─────────┬──────────┘
                                    │
   ┌────────────────────────────────▼───────────────────────────────────┐
   │ ⑥ 复用层（lotmi-auto，不重造）                                    │
   │ SellerApiClient + EndpointContract + 三态适配器(mock/ozon_compat/  │
   │ lotmi_native) + ConfirmationGate + AuditLogger + dryrun 标记 +    │
   │ Settings/env(SecretStr) + 令牌桶限流/退避/熔断 + ErrorCode        │
   └────────────────────────────────┬───────────────────────────────────┘
                                    │
                    https://api-seller.lotmi.cn
```

**关键约束**：④ 的 commit 与真实提交是两道独立动作；commit 只消费确认令牌，真实 HTTP 写由独立批准开关 `ALLOW_REAL_WRITE=true` + 用户书面批准证据控制（第 10/11 章）。一期默认 `ALLOW_REAL_WRITE=false`，`commit` 返回 `dry_run=true`。

## 5. 模块职责

| 层 | 职责（范围内） | 明确不做 | 与既有系统接口 |
|---|---|---|---|
| ① 表格导入层 | 解析 CSV/Excel 模板；14 必填字段预校验；密度/枚举/单位/图片扩展名校验；产出规范化 `TableRow` | 不猜尺寸/重量/价格/VAT；不改类目决策 | 只读调用 `EndpointContract` 的类目树/属性端点（新增契约项）拉取可选值 |
| ② 图床适配层 | 按 env 选择 COS/OSS/Mock；`upload(local_path)->public_url`；公网 URL 格式与 JPG/PNG 校验；失败归 `E_IMAGE_UPLOAD` | 不生成签名私有 URL；不落凭证到日志/库 | 复用 `Settings` 的 SecretStr/env 读取模式；不新增平行配置体系 |
| ③ AI 草稿生成层 | WorkBuddy 多模态读图 + 表格 + 历史标题语料 → 俄语标题（≤255，优先复用历史语料，图片识别补新词，人工可改）/描述/属性草稿；输出草稿清单 JSON（含 `title_source`）；标 `NEEDS_REVIEW`；历史标题先**分词**（词块/词频/n-gram），候选标题由词块匹配组合 | 不生成实物数据；不自动提交；不接外部多模态 API；有历史语料时不从零臆造标题；代码只做分词统计与词块匹配，不做最终组题决策（由 WorkBuddy AI/人工） | 草稿不写入 SellerApiClient；仅经审核后进入 ④ |
| ④ 批量提交编排层 | 草稿拼装 14 字段；≤100 件切片；`prepare` 生成令牌与 canonical 摘要；`commit` 校验后提交；429 按 `Item-Retry-After` 退避 | 不做第二套确认闸门 | **直接调用** `ConfirmationGate.prepare/commit`（`confirmation.py:137/209`）、`AuditLogger.log`、`SellerApiClient.create_product`（`client.py:49` 写占位，需批准解锁） |
| ⑤ 状态追踪层 | `task_id` 轮询 `/v1/product/import/info`；`pending/imported/failed/skipped` 分级；`errors[].field/attribute_id` 定位；结果汇总持久化 | 不自动修正后重提（需人工审核） | 复用 `EndpointContract`/限流/退避；写审计记录 |
| ⑥ 复用层 | 鉴权双 Header、基址、路径配置、令牌桶、熔断、错误码、审计、确认闸门、三态适配器 | 不修改现有行为逻辑 | 仅新增配置字段与端点契约项，保持 62 测试兼容 |

## 6. 接口与数据契约

### 6.1 表格模板 schema（CSV/Excel，UTF-8）

| 列名 | 类型 | 必填 | 校验规则 |
|---|---|---|---|
| `offer_id` | string | 是 | ≤50 字符；全批唯一；建议稳定 SKU |
| `description_category_id` | int64 | 是 | 必须为类目树**叶子**节点；人工确认后填入 |
| `type_id` | int64 | 是 | 与类目匹配；来自 `/v1/description-category/tree` |
| `depth` / `width` / `height` | int32 | 是 | >0，单位由 `dimension_unit` 解释；不得为 0 |
| `dimension_unit` | enum | 是 | `mm`/`cm`/`in` |
| `weight` | int32 | 是 | >0；单位 `weight_unit` |
| `weight_unit` | enum | 是 | `g`/`kg`/`lb` |
| `price` | string | 是 | 正数字符串；>0；币种与店铺合同一致 |
| `currency_code` | enum | 否 | 默认 `RUB`；允许 `RUB/BYN/KZT/EUR/USD/CNY` |
| `vat` | enum | 是 | `0`/`0.05`/`0.07`/`0.1`/`0.2`/`0.22` |
| `image_paths` | string | 是 | 本地路径，`;` 分隔；1–30 个；扩展名 .jpg/.jpeg/.png |
| `primary_image_index` | int | 否 | 0-based；缺省 0；存在主图时 `images`≤29 |
| `brand` / `barcode` | string | 否 | 有值需映射字典值，不手写 ID |
| `attributes_extra` | JSON string | 否 | 额外 `attributes` 数组，需经字典值校验 |
| `old_price` | string | 否 | 若填必须 > `price` |

**跨字段校验**：密度计算前先将重量/尺寸按 `weight_unit`/`dimension_unit` 统一归一化为 g/mm（审查 L3），再按 `weight(g) × 1000 / (height×width×depth, mm³)` 计算，落在 0.001–13.55；`vat` 与经营主体合规由人工负责；标题不由表格提供。

### 6.2 草稿清单 schema（AI 输出，JSON）

```json
{
  "batch_id": "string",
  "source_template": "文件名 + 行号",
  "items": [{
    "offer_id": "string",
    "name_ru": "≤255 字符",
    "title_source": "history_reuse|image_new|manual",
    "title_candidates": ["词块组合的备选标题（可选，每条≤255）"],
    "description_attribute": {"id": 4191, "complex_id": 0,
      "values": [{"dictionary_value_id": 0, "value": "俄语描述"}]},
    "attributes": [{"id": 0, "complex_id": 0,
      "values": [{"dictionary_value_id": 0, "value": "string"}]}],
    "images": [{"local_path": "string", "public_url": "string|null",
                "upload_status": "ok|failed"}],
    "review_status": "DRAFT|PENDING_CONFIRM|CONFIRMED|REJECTED",
    "needs_review": ["title_compliance|category_commission|attribute_semantics"],
    "issues": ["string"]
  }]
}
```

**人工审核点**：类目/type_id（佣金）、标题合规终审、描述属性 ID 语义（按目标类目 `/v1/description-category/attribute` 复核）、字典值、实物数据、价格/VAT。标题语料策略：**历史标题优先**（自身店铺商品经只读 API 导出 + 用户补充语料），未命中再由图片识别生成新词组合，人工审核可改；`title_source` 记录来源供审核判断可信度。`review_status != CONFIRMED` 的 item 不得进入批次。

### 6.3 图床适配器协议

```
interface ImageHostAdapter:
    provider: "cos" | "oss" | "mock"
    upload(local_path: str) -> str          # 返回公网可读、无需授权的 URL
    validate_url(url: str) -> bool          # JPG/PNG + https + 非签名私有 URL
    # 可选：delete(public_url)；不得在日志/异常中输出凭证
```

- 选择：`IMAGE_HOST_PROVIDER=cos|oss|mock`，由 `app/listing/image_host/factory.py` 按 env 构造；SDK **惰性 import**（仅选中实现时加载）。
- COS 实现：桶 ACL 公有读私有写，URL `https://<bucket>.cos.<region>.myqcloud.com/<key>`；可选 `<bucket>.cos.accelerate.myqcloud.com` 由 `COS_USE_ACCELERATE` 切换（H1 失败时启用）。
- OSS 实现：桶 public-read，固定 URL `https://<bucket>.<endpoint>/<key>`；**注意**部分地域默认域名对图片强制下载，需自定义域名/传输加速域名（调研 F7），作为备选实现的前置条件。
- Mock：`https://mock.invalid/<sha256>.jpg`，确定性、零网络，用于测试与 dry-run。

### 6.4 批量提交 API（内部 + 外部）

| 内部接口 | 语义 |
|---|---|
| `prepare_batch(drafts, actor) -> {plan, confirm_token, canonical_digest, expires_at, dry_run:true}` | 调 `ConfirmationGate.prepare(op="listing.batch_import", target=batch_id, payload=items)` |
| `commit_batch(token, confirmer, credential, *, approval_ref) -> {task_ids|dry_run, audit_ref}` | 先验 `approval_ref` 存在且 `ALLOW_REAL_WRITE=true`；再调 `ConfirmationGate.commit`；未解锁则返回 `E_DRY_RUN` |
| `track(task_ids) -> items[{offer_id,status,errors}]` | 轮询 `/v1/product/import/info` |

**实现备注（审查 L1）**：真实写升级时，批准证据校验（`approval_ref` + `ALLOW_REAL_WRITE` + 二次凭据）必须在编排层构造时**显式注入**（如 `ApprovalVerifier` 依赖注入并声明），禁止依赖隐式全局状态或 HTTP 中间层旁路实现。

| 外部端点 | 契约 |
|---|---|
| `POST /v3/product/import` | `{"items":[...]}`，≤100 件/批，响应 `result.task_id`；仅 commit 解锁后调用 |
| `POST /v1/product/import/info` | `{"task_id": ...}`，逐项 `status` + `errors` |
| `POST /v1/description-category/tree` / `attribute` / `attribute/values` | 只读，供类目与属性清单生成 |
| `POST /v4/product/info/limit` | 只读，提交前查配额 |

### 6.5 统一错误码与 dry-run 约定

- 复用既有 `ErrorCode`：`E_DRY_RUN`、`E_CONFIRM_REQUIRED`、`E_CONFIRM_CONSUMED`、`E_AUTH`、`E_VALIDATION`。
- 新增：`E_IMAGE_UPLOAD`（图床失败）、`E_IMAGE_UNREACHABLE`（映射 `all_image_failed`/`all_image_unprocessed`）、`E_CATEGORY_INVALID`（映射类目/类型错误）、`E_QUOTA_EXCEEDED`（映射 429，携带 `Item-Retry-After`）、`E_IMPORT_FAILED`（逐项 failed）。
- **dry-run 约定**：所有 prepare / preview / 状态查询响应含 `dry_run: true`；commit 在未解锁时也返回 `mark_dry_run`；只有 `ALLOW_REAL_WRITE=true` + 批准证据 + 令牌消费成功才返回 `dry_run:false` 并记录 `task_id`。错误信息禁止含凭证与公网 URL 之外的敏感数据。

### 6.6 MCP / Skill 工具契约草案（一期仅契约，不落地 MCP Server）

| 工具 | 读/写 | 参数 | 返回 |
|---|---|---|---|
| `listing.import_table` | read | `template_path` | 规范化行 + 校验问题 |
| `listing.generate_drafts` | read | `batch_id`, `image_paths` | 草稿清单 JSON（含 `needs_review`） |
| `listing.preview_batch` | read | `batch_id` | 14 字段预览 + canonical 摘要 |
| `listing.confirm_batch` | **write** | `confirm_token`, `confirmer`, `credential`, `approval_ref` | 令牌消费 + 审计（真实写需批准） |
| `listing.check_status` | read | `task_ids` | 逐项状态汇总 |

所有工具不接收/不返回密钥明文；写工具强制二次凭据与批准证据。

## 7. 技术选型与理由

### 7.1 COS vs OSS 对比与明确选择

| 维度 | 腾讯云 COS | 阿里云 OSS |
|---|---|---|
| 官方 Python SDK | `cos-python-sdk-v5`（MIT，217★/132 fork，pushed 2026-12-11，活跃） | V1 `oss2`（MIT，994★/355 fork，pushed 2025-01-03，近 11 月无 push）；V2 `alibabacloud-oss-v2`（Apache-2.0，53★，pushed 2026-12-01） |
| 公有读公网 URL | `https://<bucket>.cos.<region>.myqcloud.com/<key>`，可直接内联 | `https://<bucket>.<endpoint>/<key>`；**部分地域默认域名对图片强制下载**（2025-12-22 起，需自定义域名） |
| 跨境加速 | 全球加速域名 `<bucket>.cos.accelerate.myqcloud.com`；EdgeOne/CDN/GAAP 可选 | 传输加速 `oss-accelerate.aliyuncs.com`；GA/CDN/DCDN 可选 |
| 换代风险 | 无 | V1→V2 破坏性变更 |
| 授权风险 | MIT | V1 MIT / V2 Apache-2.0 |

**选择：默认 COS（`cos-python-sdk-v5` + 公有读私有写桶）；OSS 作为 `ImageHostAdapter` 备选实现。** 理由：SDK 活跃且 MIT；公有读默认域名可直接产出内联图片 URL，H1 探针变量最少；OSS 默认域名强制下载规则会额外增加一条失败路径与自定义域名/备案成本。若用户已有阿里云账号/凭证，仅切 `IMAGE_HOST_PROVIDER=oss` + OSS env，不改业务代码。

### 7.2 其他选型

- **SDK 接入**：惰性 import；COS 用 `CosConfig`/`CosS3Client`；凭证（SecretId/SecretKey/bucket/region）存 env，用 `SecretStr` 防 repr 泄漏，遵循 `app/config.py` 既有模式。
- **表格解析**：CSV 用标准库 `csv`；Excel 复用本地 `workbuddy-sheetagent` 能力（或 `openpyxl` 作为库级回退），不引入重型数据框架。
- **限流与退避**：复用 `lotmi-auto` 的 `request_qps=50` 令牌桶、`max_retries`/指数退避/熔断（`config.py:68-77`）；新增 429 `Item-Retry-After` 与 `/v4/product/info/limit` 预检，不新建平行限流器。
- **AI 生成集成**：WorkBuddy 自身多模态读图（需求确认单已拍板），输出草稿清单 JSON；参考 `ozon-product-uploader`（MIT）的 `NEEDS_REVIEW` 与字典匹配**设计思路**，不复用其代码；前次门禁 C 的无 LICENSE / Commons Clause / 停更项目一律不作为依赖。
- **GitHub/Skill 调研结论**：详见 `research-report-LOTMI-LISTING-001.md` §2–§4；市场 `ozon-product-publisher`、`image-metadata-batch` 等仅作能力边界参考，未安装、未验证、不列入依赖。

## 8. 核心假设与最小验证（门禁 B）

> 任务卡中 H1 已给完整探针；H2/H3 仅标注 `unverified_minimal_probe` 而未给描述/成本/成功失败判定。架构师在本章补齐最小探针计划，使门禁 B 可闭合；**未验证假设一律不得当既定事实**。

| 假设 | 状态 | 最小探针（描述 / 成本 / 成功失败判定） |
|---|---|---|
| **H1** 国内云对象存储图片 URL 能被 Lotmi 境外服务器下载 | `unverified_high_risk` | 描述：上传 1 张测试 JPG 到 COS 公有读桶 → 用 1 件测试商品的最小 14 字段提交 `/v3/product/import`（默认域名 URL）→ 轮询 `/v1/product/import/info`；若 `all_image_failed` 则切 `<bucket>.cos.accelerate.myqcloud.com` 重试。成本：<30 分钟 + 用户提供云凭证 + 1 次真实写批准。成功=`imported` 且前台可见图；失败=`all_image_failed`/`all_image_unprocessed` → 启用全球加速，仍失败则升级 CDN/境外节点方案。 |
| **H2** 用户填表的类目 ID/type_id/属性字典值能被 `/v3/product/import` 接受 | `unverified_minimal_probe`（任务卡未给细节，架构补齐） | 描述：只读拉取 `/v1/description-category/tree`/`attribute`/`attribute/values`，构造 1 件含用户类目与字典值的草稿，先 dry-run 校验 14 字段，再在 H1 同批中 1 件真实提交并 `/v3/product/info/list` 回查属性。成本：<20 分钟（可与 H1 合并）。成功=`imported` 且回查属性一致；失败=`description_category_invalid`/`description_category_has_no_description_type`/`error_attribute_values_empty` → 修正类目/字典值后重试。 |
| **H3** 标题长度实际生效上限（255 vs 500） | `unverified_minimal_probe`（任务卡未给细节，架构补齐） | 描述：同一批构造 2 件其他字段相同的商品，标题分别 240 与 260 字符，一次批准后提交。成本：<20 分钟（与 H1/H2 合批）。成功判定：240 字符 `imported` 且 260 字符报 `name_too_long` → 确认 255；若 260 也 `imported` → 上限≥260，但一期仍按 255 保守；若两者均因其他原因失败 → 本探针 inconclusive，需沙箱。 |
| **H4** 批量提交闸门可复用 lotmi-auto 的 prepare/commit | `verified_in_code` | 无需真实探针；依据是 `app/governance/confirmation.py:137-303` 已实现 canonical 摘要、二次凭据、禁自批、TTL、原子消费与审计，且 62 测试全绿。架构仅补一条集成测试验证编排层确实调用既有闸门（不新造）。 |

**执行约束**：H1–H3 的真实写探针须单独取得用户书面批准并记入审计（`approval_ref`）；架构阶段不跑任何探针。H1 失败前不得进入 1–10 件试水阶段。

## 9. 影响文件范围（仅规划，不创建代码文件）

```
lotmi-auto/
├── app/
│   ├── config.py                       # 扩展 IMAGE_HOST_PROVIDER / COS_* / OSS_* / ALLOW_REAL_WRITE
│   ├── api/
│   │   ├── endpoint_contract.py        # 新增 import_info / category_tree / attributes / values / quota
│   │   └── client.py                   # create_product 写入口受批准开关控制（保持默认 E_DRY_RUN）
│   ├── governance/                     # 完全复用，不改
│   └── listing/                        # 新增（规划）
│       ├── __init__.py
│       ├── table_import/{schema.py,parser.py,validator.py}
│       ├── image_host/{adapter.py,cos.py,oss.py,mock.py,factory.py}
│       ├── drafting/{draft_schema.py,workbuddy_bridge.py,review.py}
│       └── orchestration/{batch_builder.py,batch_gate.py,submitter.py,status_tracker.py}
├── tests/listing/
│   ├── test_table_import.py
│   ├── test_image_host_mock.py
│   ├── test_draft_schema.py
│   ├── test_batch_gate.py
│   └── test_dryrun_e2e.py
└── data/templates/listing_template.csv   # 模板样例（字段占位，无真实数据）
```

## 10. 实施步骤（dry-run 优先，真实写需人工批准）

| 阶段 | 内容 | 出口条件 |
|---|---|---|
| 0 门禁与探针准备 | 用户提供 COS 账号/bucket/region 凭证（env）；裁定 H1 是否在沙箱执行；用户书面批准探针 | 凭证仅存 env 且脱敏；探针批准记录入审计 |
| 1 表格导入 | 模板、解析、14 字段 + 密度/枚举校验；Mock 图床 | 单测与 mock 集成测试全绿；无网络写 |
| 2 图床适配器 | Adapter 协议 + Mock/COS/OSS 三实现 + env 切换；**先 Mock 后 COS 只读连通性** | `upload()` 返回合规公网 URL；日志无凭证 |
| 3 AI 草稿生成 | WorkBuddy 读图 + 表格 → 草稿 JSON；人工审核点 | 标题≤255 俄语；`needs_review` 完整；未审核项被拦截 |
| 4 批量编排 dry-run 端到端 | 拼装 14 字段 → prepare → commit（未解锁，返回 dry-run）→ 状态查询（mock） | 全链路 `dry_run=true`；确认令牌防篡改/防重放/禁自批测试通过；既有 62 测试不回归 |
| 5 真实写升级（**需单独批准**） | 满足升级条件后执行 H1/H2/H3 探针，再 1–10 件试水 | 升级条件见下 |
| 6 结果追踪与收尾 | `task_id` 轮询、失败归因汇总、审计闭环；库存开卖属 scope_out | 逐项结果可查；失败项有 `field/attribute_id` 定位 |

**从 dry-run 到真实提交的升级条件（全部满足才可执行）**：① 用户书面批准（含时间、批准人、批次 `batch_id`、批准范围 1–10 件）；② `ALLOW_REAL_WRITE=true` 由用户在 env 显式设置；③ H1 探针成功（或已切换加速/CDN 并成功）；④ `ConfirmationGate.prepare` 的 canonical 摘要与用户批准清单逐字段一致；⑤ `commit` 由独立确认人提供二次凭据（禁自批），令牌未过期且 `status=prepared`；⑥ `AuditLogger` 记录 `who`（提议人+确认人）/`when`/`what`(op+摘要)/`target`/`before`/`after`/`result`。任一不满足 → `E_DRY_RUN` 或 `E_CONFIRM_*`，不发出真实 HTTP 写。

## 11. 风险与回滚

| 风险 | 缓解 | 回滚/止损 |
|---|---|---|
| 图片下载失败（`all_image_failed`） | 公有读 URL 校验 + H1 探针；失败切 COS 全球加速域名，再失败上 CDN/境外节点 | 不 commit；已提交则按 `errors` 定位并用 `/v2/product/pictures/import` 全量替换 |
| 类目错误导致佣金损失 | 类目只能叶子 + 人工确认 `description_category_id`/`type_id` + 审计留痕 | 未提交则拦下；已提交用 `new_description_category_id` 经审批更正，或下架处理 |
| 真实写误操作 | 默认 dry-run；独立批准证据；确认闸门禁自批/TTL/原子消费；审计 who/when/what | 未解锁时零真实写；若已写，用 `/v3/product/list` 定位商品，人工在后台停售/修正 |
| 限流与配额（50 QPS、429） | 复用令牌桶/退避/熔断；提交前查 `/v4/product/info/limit`；429 按 `Item-Retry-After` | 暂停批次，待重置后续提；不并发多批 |
| 密钥泄露 | env + `SecretStr`；异常/日志/报告只含字段名与 HTTP 状态/task_id；专用子账号最小权限 | 立即轮换云凭证与 API Key，检查桶访问日志与流量告警 |
| AI 草稿错误/禁用词 | `needs_review` 标记 + 人工终审；标题≤255 保守 | 草稿阶段修改，不入批次 |
| 图床公网暴露/盗刷 | 专用桶、公有读最小范围、Referer 防盗链、流量告警、上限 30 张 | 关闭公网读或删除对象，切私有 + 自建 CDN 签名 |
| OSS 默认域名强制下载 | 仅作备选；启用需自定义域名 | 切回 COS 或绑自定义域名 |

## 12. 测试策略与验收标准

**测试分层**：
- 单元测试：表格 schema/密度/枚举；Adapter 协议与 Mock URL；草稿 JSON 结构与标题≤255；canonical 摘要一致性。
- 集成测试：Mock 图床 + Mock SellerApiClient 全链路；类目/属性只读契约；429 退避（模拟 `Item-Retry-After`）。
- 闸门安全测试：禁自批、二次凭据失败、摘要篡改、令牌过期、重放消费、批准证据缺失 → 全部拒绝且无真实写。
- dry-run 端到端：表格 → 草稿 → prepare → commit（未解锁）→ 状态查询，断言真实 HTTP 写调用次数=0。
- 图床 mock：三实现按 env 切换；COS/OSS 构造不触网；URL 格式校验；凭证不出现在日志/异常。
- 回归：既有 62 测试保持全绿。

**对应任务卡 `acceptance_criteria`**：
1. 架构含门禁 A 基线引用（第 3 章）、门禁 B 假设与探针（第 8 章）✅
2. 图床选型 COS/OSS 与理由、境外可达性测试方案（第 7/8 章）✅
3. 表格字段、AI 草稿流程、批量闸门与审计（第 6 章）✅
4. 真实写批准门槛（第 10 章升级条件）✅
5. 独立审查 Agent verdict=PASS —— `execution_records/review-report-LOTMI-LISTING-arch.md`（11 项强制项全过，无 CRITICAL/HIGH/MEDIUM；4 项 LOW 文档级修正已在 v1.1 落实）✅

## 13. 变更日志

| 版本 | 日期 | 变更 | 作者 |
|---|---|---|---|
| v1 | 2026-12-12 | 初稿：门禁 A 三项基线引用；门禁 C 专项调研落盘；门禁 B H1–H4 假设与最小探针（H2/H3 由架构补齐）；图床选型 COS 默认/OSS 备选/Mock 测试；五层 + 复用层架构、契约、实施阶段、风险回滚、测试验收 | architect-listing |
| v1.1 | 2026-12-12 | 并入用户补充的标题生成策略（历史标题语料优先复用 + 图片识别补新词 + 手动兜底，草稿增加 `title_source`）；落实架构审查 4 项 LOW 文档级修正（L1 verifier 显式注入声明 / L2 scope_out 显式列出 / L3 密度单位归一化 / L4 审批前禁编码声明）。PM 裁定：属用户指示的需求细化 + 文档级修正，不改变模块边界/闸门/验收标准，不触发重新审查，v1 审查 PASS 结论延续 | team-lead |
| v1.2 | 2026-12-12 | 并入用户 10:55 增补：①一图流交互（给图→候选→选择；表格只留实物列，offer_id 可自动生成，解析层宽松模式+提交前强制补齐校验）；②历史标题分词（词块/词频/n-gram 统计 + 关键词匹配辅助，代码不做最终组题决策）；草稿增加可选 `title_candidates`。PM 裁定：属 ③ AI 草稿层边界内增补，不改变分层/闸门/验收框架，随增补实现聚焦复核 | team-lead |
