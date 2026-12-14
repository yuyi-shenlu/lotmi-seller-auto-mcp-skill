# 架构审查报告 LOTMI-AUTO-001（v2.1 · ARCHITECTURE_REVIEW）

- **review_report_id**: REVIEW-LOTMI-AUTO-001-ARCH-v21
- **task_id**: LOTMI-AUTO-001
- **review_stage**: ARCHITECTURE_REVIEW
- **reviewed_artifact**: `C:/Users/admin/Lotmi/knowledge/requirements_design/architecture-LOTMI-AUTO-001-v2.1.md`（v2.1，380 行，2026-12-12）
- **verdict**: **PASS**（架构层面通过；仍存在必须人工补充/决策的事项，见 F-06）
- **审查日期**: 2026-12-12 GMT+8
- **审查 Agent 标识**: reviewer-v21（执行审查 Agent / 独立验收者，ai-team-workflow v2.1）
- **responsible_agent**（被审文档责任 Agent）: architect-v21
- **审查依据**: 任务卡 `task-card-LOTMI-AUTO-001.md`、`review-checklist-LOTMI-AUTO-001.md` 阶段一；v1 审查报告 `REVIEW-LOTMI-AUTO-001-ARCH-v1`；v2 基线；门禁 C 两份调研报告。
- **核验方法**: 逐一全文阅读 7 份必读文件；对 v2 与 v2.1 执行 `git diff --no-index --unified=2` 做逐行比对；独立核对 §7.1 数值与 GitHub/Skill 调研报告 §7/F22；未修改被审文档、未写代码、未跑探针。

## 核验结论摘要

v2.1 在 v2 基线之上做了**纯增量整合**：diff 结果为 41 insertions / 7 deletions，全部落在元信息、§4.1 论证段、§7.1 新节、§10 两段说明、§13 变更日志；**§8 探针判据、§6.2 confirm_token 机制、§11 回滚 runbook、§12 四类测试、§5.3 MVP 论据、§7 集成层选型逐字未改**，F-01~F-06 无回退。门禁 A/B/C 合规；§7.1 五个项目及浏览器三项目的 stars/license/push 数字与独立调研报告一致，许可证规避与 reuse-vs-build 结论完整；无上游项目被写成运行时依赖，无 Ozon 兼容性越级为事实，无密钥明文。仅发现 1 项 LOW（§10 的 307 细节未在引用报告中留痕）与 2 项 INFO 改进项，以及一组 HUMAN_DECISION_REQUIRED 人工待决事项；均不阻塞架构通过，可提交人工审批。

## 逐项核验记录

### A. 修复未回退（对比 v2 与 v2.1）

1. **A-1 §8 探针判据：PASS（未回退）**。v2.1 L248-L250 与 v2 L219-L221 逐字一致：H1 明确「404 纯文本 / 任何非 JSON 信封 → 记 `E_ADAPTER_PATH`／探针无效·环境异常，H1 保持 `unverified_high_risk`，不得判 H1=false，不得触发切 LotmiNativeAdapter」；H2 为独立探针且「H2 不依赖 H1 先通过」，失败仅 `E_AUTH`（含 `404 + JSON code=5 + Invalid Api-Key`），明确不判失败项为 404 纯文本；H3 用 `--noproxy '*'` 与代理两次对比，以 TCP/TLS + `405 空体`或 JSON 信封判「抵达 Ozon 网关」，404 纯文本判 `E_ADAPTER_PATH` 且不得据状态码判「可达」。§6.4 L183/L185 与 §3 L42 语义同源。
2. **A-2 §6.2 confirm_token：PASS（未回退）**。v2.1 L147-L163 与 v2 L142-L159 一致：摘要覆盖 `canonical(op, target, payload, actor, expires_at)` 五字段且 HMAC 密钥独立于 Api-Key；`confirmation_records` 持久化 + 单条 SQL 原子消费（影响行数=1 唯一成功判据，禁内存态）；commit 强制确认人身份与二次凭据、禁止自批、重算摘要逐字节比对；审计 `who` 同记 actor 与 confirm_actor 并经 token_hash 关联。§6.3 L174 工具入参同步保留。
3. **A-3 §11 runbook：PASS（未回退）**。v2.1 L325-L356 与 v2 L292-L323 一致：LKG 产物定义与保管（L327-L330）、4 条可判定触发条件（L332-L336）、6 步切换流程（L338）、§11.2 Mock 数据可用性声明（L340-L342）、7 条验证用例（L344-L351）、季度演练与关停前追加（L353-L356）。`LotmiNativeAdapter` 在 §4.1 L70、§10 L307、§11 L330 均仍为阶段交付项/无 LKG 产物，未写成现有回滚目标。
4. **A-4 §12/§8.1/§5.3/§7：PASS（未回退）**。四类闸门专项测试（重放/跨进程/过期/篡改）见 L369；可计算指标（≥99.5% 成功率、90 天/≥200 样本/≥99% 准确率、误写事故=0、新适配器 30 天错误率<0.5%）见 L257-L264；§5.3 同风险前提与「价值待人工确认/推荐待人工批准」见 L110-L118；§7 选型表与阶段 0 待决项见 L195-L210。diff 未触及上述区间。

### B. 门禁 A/B/C 合规

5. **门禁 C：PASS**。`research-report-LOTMI-AUTO-001-github-skill.md` 已真实落盘，元信息载明 report_id `RESEARCH-20261212-002`、researcher_agent `researcher-github-skill`（独立调研子代理）、dispatched_by team-lead、status COMPLETED（L9-L16）；v2.1 §1 based_on 明确引用该报告（L11），§4.1 L75 与 §7.1 L214 均以其为据；§7.1 数字取自该报告 §7/L129-L133，未采用 `待读.md` 未核实数据（如 mrsxs「8 次提交」、Node.js 语言、未提 license）。背景契约报告 RESEARCH-20261211-001 的「子代理派发降级」已在其 §10/L179 留痕，v2.1 未掩盖也未新增偏差。
6. **门禁 A/B：PASS**。§3 L37-L44 逐条引用任务卡 3 项 `baseline_diagnosis_refs` 并映射到双 Header、配置化端点、Mock、`E_ADAPTER_PATH`、限流等具体设计；§8 L239 假设状态与报告 I6 一致（H1/H2 `unverified_high_risk`、H3 `unverified_minimal_probe`、H4 `verified_in_literature`）。「404 纯文本=探针无效」在 §3/§6.4/§8/§11 语义统一，未出现同一现象两种判定。

### C. §7.1 调研整合真实性（重点核验）

7. **数值一致性：PASS**。逐项对照 v2.1 L218-L222 与调研报告 §7 L129-L133 / F2/F5/F10/F13/F16/F22：`DeviceIngineering` 17★/11 fork/Python/MIT/2026-09-05；`mrsxs` 0★/0 fork/JavaScript/无 LICENSE/2026-11-14；`PCDCK` 27★/11 fork/Python/MIT/2026-04-17 停更约 8 个月；`woyaxnini` 8★/2 fork/TypeScript/NOASSERTION（README MIT+Commons Clause）/2026-04-17；`miilv` 4★/2 fork/JavaScript/无 LICENSE/2026-04-30；浏览器三项目 40,905/123,243/63,365★ 与许可证、push 日期均一致。无与报告矛盾处，也未混入 `待读.md` 的未核实数字。
8. **总原则与 reuse-vs-build：PASS**。L225 明写「所有上游项目仅作设计参考，不得列为生产依赖」；L227-L231 三项结论完整：(a) API 接入层必须自研、(b) MCP 参考 mrsxs/PCDCK 后自研只读子集、(c) Web 看板自研轻量页。
9. **许可证规避：PASS**。L233 明确避开无 LICENSE（mrsxs、miilv）与 MIT+Commons Clause（woyaxnini）；无 LICENSE 两项均标注「硬阻断/不建议直接商用分发」，未列为可直接复用；MIT 两项仅作设计参考并要求保留版权声明。
10. **浏览器与待决项：PASS（附 LOW 见 F-01）**。一期不引入浏览器的说明位于 §10 L311 且明确「非新增实施阶段」，阶段仍为 0~6 + 4.5；补充待决项四项齐全于 L313（mrsxs/miilv 授权、help.lotmi.cn 正文、WorkBuddy MCP 协议版本、base_url 源码级确认）。

### D. 整体一致性与新引入问题

11. **元信息/变更日志：PASS**。§1 L7-L14 状态 draft、based_on 三份文档、版本 v2.1、retry_count 1/2 与 v2 承接关系清楚；§13 L378-L380 变更日志连续，无版本混乱。
12. **依赖与事实边界：PASS**。上游 MCP 均为参考位；`mcp` SDK 是协议 SDK 而非 Ozon MCP 项目；H1 仍 `unverified_high_risk`，`OzonCompatAdapter` 在 §4.1 L69 标注「基于未验证假设 H1」；正则扫描仅命中 L244 的 `<正整数>`/`<UUID>` 占位符，无密钥明文。
13. **AI 边界：PASS**。§2 L31/L33、§5.3 L108、§8.1 L255、§10 L302/L308-L309 均保持「一期建议+人工确认、真实写需单独立项与人工批准、MVP 需人工批准」。

## findings

### F-01 [LOW] §10 补充待决项②引入了引用报告未记载的实测细节

- **responsible_agent**: architect-v21
- **evidence**: v2.1 L313 写「本次抓取失败（team-lead 实测确认为 **307 循环重定向，`?__rr=N` 递增**…）」；但被引用报告 `research-report-LOTMI-AUTO-001-github-skill.md` L54 S19 仅记「重定向循环，未取到正文，记 unverified」、L86 F23 仅记「>10 次重定向失败」，全文无 `307` 或 `?__rr`；`待读.md` L190 亦仅列文档入口 URL。
- **impact**: 不改变架构结论（仍为人工待决、未升级 verified），但把未在报告留痕的实测细节以既定事实写入架构，削弱证据可追溯性；后续审计若仅以两份报告为依据，无法复核「307/参数递增」。
- **retest_criteria**: 二选一即可：① 由 team-lead 在调研报告或执行记录补一条可追溯来源/访问记录（含 307 与重定向参数样本）；② 将 L313 措辞改为「抓取失败/重定向循环，未取到正文」并继续列为人工待决。无需重开架构返工，不影响 verdict。
- **补充说明（2026-12-12，审查后收到 architect-v21 反馈）**: architect-v21 说明该细节来源为 team-lead 派发本轮任务时的指令原话「注意 help.lotmi.cn 的反爬循环重定向（307 → ?__rr=N 递增）已由 team-lead 实测确认，可写入」。因此 F-01 不质疑事实真实性，仅指出该证据未落入可归档的调研报告/执行记录，仍为 LOW、不阻塞；若 team-lead 采纳微调，补注「来源：team-lead 任务派发指令」即可消除本项。

### F-02 [INFO] 「补充操作适配器接口位」目前仅见 §10 文字声明

- **responsible_agent**: architect-v21（后续阶段）
- **evidence**: v2.1 L311 称「架构保留该接口位」；但 §4.1 L68-L75 的 `API_PROVIDER` 枚举为 `ozon_compat|lotmi_native|mock`，§9 L277-L288 文件树未列浏览器/补充操作适配器占位。
- **impact**: 不影响「一期不引入浏览器路线」的合规判断；仅二期若决定引入时，需显式补接口定义，否则「预留位」不可落地核验。
- **retest_criteria**: 二期立项决定是否引入浏览器适配器时，在 §4.1 与 §9 补接口位与边界定义；本期不作返工要求。

### F-03 [INFO] 正面核验：v2.1 为纯增量整合，F-01~F-06 无回退

- **responsible_agent**: architect-v21（无返工责任）
- **evidence**: `git diff --no-index` 统计 41 insertions / 7 deletions；变更仅在 L1-L20 元信息与说明、L75 §4.1 论证段、L212-L235 §7.1、L311-L313 §10、L380 §13。§8 L237-L264、§6.2 L142-L163、§11 L315-L356、§12 L358-L372、§5.3 L108-L118、§7 L193-L210 无 diff。
- **impact**: 无负面影响；确认 v2 已修复项未被整合动作破坏。
- **retest_criteria**: 无需复验；后续若再次改版，须重新执行同一 diff 门禁。

### F-04 [INFO] 正面核验：§7.1 调研数据与许可证结论可信

- **responsible_agent**: architect-v21（无返工责任）
- **evidence**: v2.1 L218-L223 对照调研报告 L129-L133、F2/F5/F10/F13/F16/F22、§9 L147-L151、§10 L163-L174，全部一致；L225/L229-L233 完整覆盖总原则、三项 reuse-vs-build 与许可证规避。
- **impact**: 无。
- **retest_criteria**: 无需复验。

### F-05 [INFO] 门禁 C 独立调研产物真实落盘

- **responsible_agent**: researcher-github-skill（已完成），architect-v21（已正确引用）
- **evidence**: `research-report-LOTMI-AUTO-001-github-skill.md` L9-L16 report_id/researcher_agent/dispatched_by/status；v2.1 L11/L75/L214 引用。
- **impact**: 门禁 C 形式与内容均满足。
- **retest_criteria**: 无需复验。

### F-06 [INFO · HUMAN_DECISION_REQUIRED] 人工决策与凭证事项未闭环（架构层面不阻塞）

- **responsible_agent**: team-lead / 用户（非 architect-v21）
- **evidence**: v2.1 L9（draft）、L108/L114（MVP 待人工批准）、L210（MCP 版本与 confirm_actor 身份待决）、L302-L313（阶段 0 阻塞项与补充待决项）；调研报告 §5 L101-L108、§12(3) L186-L188。
- **impact**: 真实联调、写能力启用与生产转 baseline 不能自动放行；架构已用 Mock + 阶段门禁 + H1/H2/H3 判据隔离风险。待决清单：Client-Id；代理/网络（H3）；部署环境；MVP 范围批准；mrsxs/miilv 是否申请书面授权；`help.lotmi.cn/zh/api/intro` 正文人工复核；WorkBuddy MCP 协议版本；四候选 MCP 的 base_url 源码级确认；`confirm_actor` 身份体系；阶段 4.5 `LotmiNativeAdapter` 交付风险。
- **retest_criteria**: 人工补齐后按 §8 探针、§11 runbook 与任务卡验收标准进入实现/执行审查；补齐前保持 draft，不得启用真实写或生产部署。

## required_changes

**阻塞返工项：无。** verdict = PASS，可提交人工审批（附 F-06 待决清单）。

非阻塞改进项（不要求本轮返工）：
1. F-01：补 `307 / ?__rr=N` 的可追溯来源，或弱化为「重定向循环未取到正文」。
2. F-02：二期若引入浏览器路线，在 §4.1/§9 显式落接口位定义。
3. F-06：人工决策事项在阶段 0 逐项闭环并留记录。

## 人工决策说明

架构层面合规，未发现 HIGH/CRITICAL，未发现把 H1 兼容性当既定事实的落地实现，未发现上游 MCP 被列为运行时依赖或密钥明文。建议在人工审批时明确：批准 MVP=①只读数据看板仍为待决；Client-Id/网络/部署环境/授权合法性/MCP 协议版本须由人工补充；上述事项未闭环前不得进入真实写或生产阶段。本次审查未修改任何被审文档。
