# 任务卡 LOTMI-PUBLISH-DIRECT-001

- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **title**: 草稿箱「发布」直连 Lotmi 写接口真实上架 + 独立常驻守护进程（关闭项目安全闸门）
- **objective**: 用户在 WorkBuddy 草稿箱点「发布」后，由**不依赖 agent 会话的独立常驻进程**直接调用 Lotmi 写接口真实创建商品（1–10 件试水），链路不再经过 ConfirmationGate / ApprovalVerifier / ALLOW_REAL_WRITE / 独立二次确认；结果与失败原因回写草稿表。
- **background**: 现状是 `deploy/listing_publish_watcher.py` 在 agent 会话内以后台任务运行（会话结束即停），且写路径被多重闸门锁死，点「发布」只跑 dry-run。用户 2026-12-12 明确指示：发布要脱离 agent、直接走 API，并关闭项目安全闸门。
- **requester**: 用户（2026-12-12 明确指示 + 授权真实写）
- **priority**: P0
- **retry_count**: 0
- **created_at**: 2026-12-12 GMT+8
- **updated_at**: 2026-12-12 GMT+8
- **depends_on**: LOTMI-LISTING-001（阶段 1–4 dry-run 已验收，145 测试全绿）、LOTMI-AUTO-001（真实只读已跑通）

## 范围

**scope_in（范围内）**：
- [ ] 独立常驻守护进程：脱离 agent 会话存活（Windows 计划任务或等效方案），轮询草稿表「发布请求」
- [ ] 真实写路径：实现并调用 Lotmi 商品创建写接口（当前 `create_product` 为占位抛错、`ApiBase._request` 对 write 端点硬拦截）
- [ ] 关闭项目安全闸门：发布链路不再经过 BatchGate.prepare/commit、ConfirmationGate、ApprovalVerifier、ALLOW_REAL_WRITE、独立二次确认
- [ ] 图片公网托管：**用户 2026-12-12 拍板——不走 COS/OSS，改为把草稿箱网页部署到公司服务器**（连接信息见项目根目录 `公司服-root.env`），由该服务器提供公网可达的图片 URL；具体承载方式由架构师定
- [ ] 类目/类型改为**下拉选项**，选项来源为 **Lotmi 历史商品记录**（只读接口取真实类目/type_id），不再由人工裸填 ID
- [ ] 结果回写：提交结果 / task_id / 失败原因写入「发布结果」；成功记录回写草稿状态 PUBLISHED
- [ ] 提交后追踪：按 task_id 查询导入任务逐项结果

**scope_out（范围外）**：
- [ ] 不做全自动批量流水线（仅 1–10 件人工点发布）
- [ ] 不改库存/改价/发货/客服
- [ ] 不改草稿箱前端交互语义（选项卡/字段区/候选标题布局按已确认版本）
- [ ] 不重写只读链路、不动 145 测试既有断言的语义（除非架构文档明确说明并单独批准）

## 约束（constraints）

- 基址固定 `https://api-seller.lotmi.cn`，双 Header（Client-Id + Api-Key）鉴权，凭证只从 `api-key.env` 读，不落日志/不落库
- 写端点路径与请求体必须以官方文档/swagger 事实为准，不得凭 Ozon 兼容假设推断（历史踩坑：旧域名 + Ozon 路径导致 404 纯文本）
- 出口 IP 白名单：卖家后台已加白 `<LOCAL_PUBLIC_IP>/32`（动态 IP 风险见假设 H4）
- 实物数据（尺寸/重量/价格/VAT/类目）必须来自草稿表人工填写值或历史真实值，AI 不得猜
- 每条俄语内容保留中文翻译注释（既有硬性要求）
- 遵守 ai-team-workflow：门禁 A/B、独立审查、最多 2 轮自动返工、重大变更人工审批
- **用户已授权真实写入线上**（2026-12-12），但类目/图片/写端点契约三项未验证前不得声称可发布

## 相关文件与知识

**relevant_files**：
- `lotmi-auto/deploy/listing_publish_watcher.py`
- `lotmi-auto/app/listing/orchestration/batch_gate.py`
- `lotmi-auto/app/listing/orchestration/submitter.py`
- `lotmi-auto/app/listing/orchestration/batch_builder.py`
- `lotmi-auto/app/governance/confirmation.py`
- `lotmi-auto/app/api/base.py`
- `lotmi-auto/app/api/client.py`
- `lotmi-auto/app/api/adapters/ozon_compat.py`
- `lotmi-auto/app/api/endpoint_contract.py`
- `lotmi-auto/app/config.py`
- `lotmi-auto/app/listing/image_host/`

**knowledge_refs**：
- `requirements_design/lotmi-api-console-facts.md`
- `requirements_design/lotmi-listing-platform-knowledge.md`
- `requirements_design/architecture-LOTMI-LISTING-001-v1.md`
- `execution_records/diagnostic-h1h2h3-probe-20261212.md`
- `execution_records/trial-listing-first-dryrun-20261212.md`
- `HANDOVER.md`

## 验收标准（acceptance_criteria）

- [ ] 守护进程在 agent 会话结束后仍存活并能处理发布请求（提供启动/自启方式与验证证据）
- [ ] 点「发布」后发出**真实** HTTP 写请求并创建线上商品；「发布结果」字段含 task_id 与逐项结果
- [ ] 发布链路不再调用任何项目安全闸门组件（代码层面可核验）
- [ ] 图片 URL 为公网可达地址，非 Mock 本地路径
- [ ] 类目 ID / type_id 经只读接口或人工核验，非演示占位值
- [ ] 失败可定位：上游错误码/错误文本写入「发布结果」，不静默失败、不无限重试
- [ ] 既有测试基线状态明确（通过 / 明确列出受影响的失败项及原因）
- [ ] 独立审查 Agent 审查通过（verdict=PASS）

## 强制门禁字段

### baseline_diagnosis_refs（门禁 A，非空）

1. `knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md` — 真实联调探针：确认基址 `api-seller.lotmi.cn`、凭证有效、白名单生效；**H1（Ozon 兼容）证伪，应为 Lotmi 原生接口**；错误信封为 `rpcStatus{code,message,details}`，鉴权失败是错误文本而非数字码
2. `knowledge/execution_records/trial-listing-first-dryrun-20261212.md` — 首单 dry-run 试跑记录：全链路（表格校验→草稿确认→Mock 图床→闸门→提交器 dry-run→回写）跑通，零真实写
3. `knowledge/requirements_design/lotmi-api-console-facts.md` — 285 接口事实基线：只读端点请求体/必填字段已核对；**写端点（商品创建）未在此文档核对**
4. `HANDOVER.md` §5/§6/§8 — watcher 生命周期、四条已修踩坑、六条件解锁清单、七项工程遗留
5. 代码事实：`create_product` 在 `SellerApiClient`/`OzonCompatAdapter`/`LotmiNativeAdapter` 均为占位抛错；`ApiBase._request` 对 `operation == "write"` 硬拦截抛 `E_DRY_RUN`

### core_hypotheses（门禁 B）

| # | 假设 | 验证状态 | 探针计划 | 风险 |
|---|------|---------|---------|------|
| H1 | `batch_builder` 产出的 14 字段 payload 能被 Lotmi 写端点接受（端点路径与 schema 与 Ozon 兼容假设一致） | unverified_high_risk | 只读核对官方 swagger 中商品创建 path 的 requestBody schema 与必填字段；成本 ≤15 分钟；成功=字段名/类型/必填项与 payload 对齐；失败=需重写 payload 映射 | 高 |
| H2 | 公网图片 URL 能被 Lotmi 服务器成功下载 | unverified_high_risk | 需图床凭证后单件真实提交，看导入任务是否报 `all_image_failed`；成本 <30 分钟 | 高 |
| H3 | 独立进程（非 agent 会话）可调用 WorkBuddy 数据库脚本读写草稿表 | unverified_minimal_probe | 在脱离 agent 的独立进程里用绝对解释器路径跑一次 `query_database_record.py`；成功=返回记录 JSON；失败=脚本依赖 WorkBuddy 运行态/登录态，需换通道 | 高 |
| H4 | 常驻期间出口 IP 保持白名单内 | unverified_minimal_probe | 进程启动时打印出口 IP 并与白名单比对，不匹配则拒绝发布；成本 <10 分钟 | 中 |
| H5 | 草稿表中的类目 ID / type_id 为真实有效值（当前 17036735 / 97672 为演示占位） | unverified_high_risk | 只读调类目树/类目属性接口核验，或由用户人工确认；成本 ≤15 分钟 | 高 |
| H6 | 写路径需新增（`_request` 硬拦截 write 端点 + 适配器写方法占位） | verified（代码事实） | — | 低 |

## 状态

- **current_state**: ARCHITECTURE_DESIGN
- **owner**: architect
- **architecture_baseline_version**: （待架构文档审批后填写）
- **previous_agent_summary**: PM 已完成链路盘点：写接口未实现、图床为 Mock、类目为演示值、watcher 依赖 agent 会话且路径硬编码；用户已授权真实写并要求关闭项目安全闸门。
- **open_questions**:
  1. ~~图床方案~~ → **已拍板（2026-12-12）**：不用 COS/OSS，把草稿箱网页部署到公司服务器（`公司服-root.env`）提供公网图片 URL；H2 仍需实测 Lotmi 能否下载该服务器上的图片
  2. ~~类目真实值~~ → **已拍板（2026-12-12）**：类目/类型改下拉，选项取自 Lotmi 历史商品记录（只读接口）；H5 转为「历史记录里能取到可用类目」这一假设
  3. 关闭闸门后是否保留一个可回退的 dry-run 开关（PM 倾向：保留显式开关但默认真实写，由架构师定）
  4. 真实提交失败的补偿策略：是否自动重试（PM 倾向：不自动重试，失败标记 DONE 并写明原因）
  5. **新增**：若守护进程或图床跑在公司服务器，则该服务器出口 IP（`公司服-root.env` 中的 IP）必须加入 Lotmi API 密钥白名单（当前只加了本机动态 IP `<LOCAL_PUBLIC_IP>/32`）——需用户后台操作
  6. **新增**：远程服务器部署属于影响外部系统的动作，实施前需用户单独确认

## 审批记录

| 时间 | 审批人 | 内容 | 结论 |
|------|--------|------|------|
| 2026-12-12 | 用户 | 关闭项目安全闸门（真实写解锁） | APPROVED |
| 2026-12-12 | 用户 | 发布形态改为独立常驻进程直连 API | APPROVED |
| 2026-12-12 | 用户 | 授权对 Lotmi 线上做真实写入（1–10 件试水） | APPROVED |
| 2026-12-12 | 用户 | 工作流门禁 A/B 保持开启 | APPROVED |
| 2026-12-12 | 用户 | 图床不用 COS/OSS，改为把草稿箱网页部署到公司服务器提供公网图片 URL | APPROVED |
| 2026-12-12 | 用户 | 类目/类型改下拉选项，选项取自 Lotmi 历史商品记录 | APPROVED |
| 2026-12-12 | 用户 | 守护进程驻留方式由架构师给方案 | APPROVED |

## 变更日志

| 时间 | 修改者 | 变更 |
|------|--------|------|
| 2026-12-12 | product_manager | 建卡；写入门禁 A 基线引用与门禁 B 假设 |
