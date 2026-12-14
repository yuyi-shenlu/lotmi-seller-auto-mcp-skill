# 架构审查报告 LOTMI-AUTO-001

- **review_report_id**: REVIEW-LOTMI-AUTO-001-ARCH-v1
- **task_id**: LOTMI-AUTO-001
- **review_stage**: ARCHITECTURE_REVIEW
- **reviewed_artifact**: `C:/Users/admin/Lotmi/knowledge/requirements_design/architecture-LOTMI-AUTO-001-v1.md`（v1.0, 2026-12-11）
- **verdict**: **REJECT**
- **审查日期**: 2026-12-11 GMT+8
- **审查 Agent 标识**: reviewer（执行审查 Agent / 独立验收者，ai-team-workflow v2.0）
- **审查依据**: 任务卡 `task-card-LOTMI-AUTO-001.md`、`review-checklist-LOTMI-AUTO-001.md` 阶段一

## 核验结论摘要

独立逐项核验 11 个审查要点后，确认门禁 A 通过、13 章节齐全、四大域边界与工具契约表结构完整、密钥表述无明文泄露、AI 一期严格限定「建议+人工确认」。但发现 **3 项 HIGH、2 项 MEDIUM、1 项 LOW**，其中门禁 B 探针判定逻辑与错误码语义自相矛盾、回滚目标未实现、确认闸门缺人工身份与状态保证，均属实质缺陷，阻塞通过。

## findings

### F-01 [HIGH] 门禁 B 探针判定与 §3/§6.4 错误语义冲突；H2 不可独立验证，H3 探针无法证伪

- **responsible_agent**: architect
- **evidence**:
  - §8 H1 失败标准（L162）：「404 纯文本/401/其他非 JSON 错误 → 按错误码判定，保留 unverified，改走 `LotmiNativeAdapter` 调研」。
  - §3 基线依据 2 的驱动决策（L36）：明确要求「把『404 纯文本』识别为 `E_ADAPTER_PATH` 而非业务 404，避免误判」；§6.4（L134）定义 `E_ADAPTER_PATH` 为「404 纯文本，判为路径/代理异常而非业务 404」。
  - §8 H2（L163）：「同 H1 请求，观察鉴权结果」——无独立端点/独立判定。
  - §8 H3（L164）：`curl -I https://api-seller.ozon.ru/`，「任意状态码即证明 TCP/HTTPS 可达」；而任务卡 L38 已证明主机可达但 POST 返回 404 纯文本。
- **impact**: 同一个「404 纯文本」在 §3 被定义为环境/路径异常，在 §8 却被当作 H1 兼容性失败并触发切换到未实现的 `LotmiNativeAdapter`，属内部自相矛盾；H1 端点路径未确认前，H2 永远无法独立判断密钥是否有效，门禁 B「每个未验证假设附完整最小探针」实质落空；代理拦截同样会返回 404 响应头，H3 会被误判为「无需代理白名单」，导致阶段 4 真实联调误放行。若 H1 失败，当前设计只能退回无真实数据的 Mock，无法给出正确归因与修复路径。
- **retest_criteria**: §8 逐假设重写为独立可证伪探针：① 先确定真实 endpoint + HTTP 动词 + 最小只读端点清单；② 404 纯文本统一记为 `E_ADAPTER_PATH`／「探针无效·环境异常」，不得直接判 H1=false；③ H2 在已确认有效端点上单独探测，仅 `E_AUTH`／`Invalid Api-Key` 判失败；④ H3 用 `curl -v --noproxy '*'` 与走代理结果对比，以连接/TLS 建立及响应来源判定，而非任意状态码。复验时逐条核对 §8 与 §3/§6.4 无语义冲突，且 H2 探针不依赖 H1 先通过。

### F-02 [HIGH] 接口切换回滚方案不可操作：唯一回滚目标尚未实现

- **responsible_agent**: architect
- **evidence**: §4.1（L63）「`LotmiNativeAdapter`：预留骨架（未实现）」；§11（L219）回滚措施「切换 `API_PROVIDER` 到稳定适配器／保留上一版本适配器可回切」；§10 阶段 4（L211）「失败则按 §8 判定并留 Mock」。
- **impact**: 面对 2026-12 限流与 2027-02/03 老接口关停，文档声称的回滚目标 `LotmiNativeAdapter` 不存在，实际只能退回 Mock（无真实数据），不构成生产可用回滚；配置切换缺少前置条件、验证用例与演练要求。
- **retest_criteria**: §11 补充可执行 runbook：明确 last-known-good 适配器版本/配置产物、切换触发条件、切换后验证用例、回滚演练频率、Mock 降级的数据可用性声明；将 `LotmiNativeAdapter` 列为关停前必须完成的受阶段约束交付项，或显式声明其为阻塞风险并纳入阶段 0 人工决策。

### F-03 [HIGH] 确认闸门退化为 bearer token，「人工确认」缺身份、原子状态与摘要范围定义

- **responsible_agent**: architect
- **evidence**: §6.2（L117-119）`prepare` 生成 `confirm_token`（绑定 payload 摘要、TTL 5 分钟、一次性），`commit(confirm_token)` 仅校验 token 后「经人工确认后执行」；§6.3（L129）`lotmi.commit_change` 入参仅 `{confirm_token}`；§4.4（L77）宣称各入口「统一经同一确认闸门，避免权限旁路」；§12（L235）仅测试「confirm_token 生成/校验/防篡改」。
- **impact**: 未定义确认人身份/二次授权、摘要是否覆盖 `op`/`target`/`actor` 全量规范请求、一次性状态的存储与跨进程/重启原子消费、签名密钥来源。token 泄露即可绕过「人工确认」执行写操作，与任务卡 L33「写操作必须支持 dry-run 与人工确认」存在实质差距；空口「杜绝旁路」无法验证。
- **retest_criteria**: 补充：摘要覆盖 canonical(op, target, payload, actor, expires_at)；服务端状态持久化并原子消费（prepared→consumed/revoked）；`commit` 必须携带确认人身份或二次确认凭据并再次鉴权；审计记录 `who` 与 token 关联；单测覆盖重放、跨进程消费、过期、payload/op 篡改四类场景。

### F-04 [MEDIUM] MVP 推荐关键论据与基线事实不符，候选对比前提不一致

- **responsible_agent**: architect
- **evidence**: §5.3 候选①（L103）「✅ 全 GET，直接验证 H1/H2/H3」；任务卡 L38 探针为 POST `/v1/seller/api/getSellerInfo` 与 `/v1/warehouse/list`；§6.1（L112）仅列方法名，未定义 HTTP 动词与真实 endpoint。
- **impact**: Ozon 兼容 Seller API 多为 POST，「全 GET」论据可能误导实现导致真实联调失败；候选①在 H1/H2 未验证时仍标 ✅「直接验证」，而②/③因 H1 未验证被判 ❌，评估标准不一致。「最高价值」判断也未提供用户优先级证据（任务卡仅说明四大域全选）。
- **retest_criteria**: 将论据改为「只读语义，具体动词按 endpoint 契约」，补 endpoint/动词映射；候选矩阵对①/②/③使用同一风险前提，并明确①在 H1 失败时仍可交付的理由（Mock 骨架+可演示），补充价值判断依据或标注为待人工确认。

### F-05 [MEDIUM] §8.1 全自动升级前提不可完全度量

- **responsible_agent**: architect
- **evidence**: §8.1（L169-173）「稳定运行 ≥30 天」「建议准确率 ≥ 约定阈值（建议 ≥99%）且无误写事故」「接口版本切换完成或 ≥2027-03 后确认」。
- **impact**: 缺准确率定义（样本量、分母、回溯窗口、确认人）、稳定性指标、事故统计口径；「≥2027-03 后确认」为被动时间条件，不构成可验收证据。一期零写操作使「无误写事故」成为空条件。
- **retest_criteria**: 给出可计算指标与证据来源（审计日志回溯、样本下限、阈值、责任人），把接口风险解除改为具体验收证据（新适配器上线并运行 N 天且错误率低于阈值）。

### F-06 [LOW] §7 缺 Skill/MCP/WorkBuddy 集成层技术选型

- **responsible_agent**: architect
- **evidence**: §7 选型表（L144-154）覆盖语言/Web/HTTP/配置/存储/调度/日志/测试/前端，但无 MCP 协议版本或 SDK、Skill 封装方式、WorkBuddy 指令入口与统一鉴权；§6.3 仅给工具契约。
- **impact**: 交付形态明确包含 Skill/MCP/WorkBuddy，缺实现选型使集成层边界与权限实现不确定。
- **retest_criteria**: §7 增补上述选型与理由，或列为阶段 0 待决项并说明对一期交付的影响。

### F-07 [INFO] 门禁 A 通过（正面核验记录，非缺陷）

- **responsible_agent**: architect
- **evidence**: §3（L31-37）逐条引用任务卡 3 项 `baseline_diagnosis_refs`，并映射到适配器抽象、fail-fast、`E_ADAPTER_PATH`、Mock、限流/退避等具体设计决策，非装饰性引用；文档与对话仅出现字段名/格式/路径，未见密钥明文。
- **impact**: 无。
- **retest_criteria**: 无需复验，但修订 §8 时须保持与 §3 依据 2 的语义一致（见 F-01）。

## 逐项核验记录（审查要点 1-11）

1. **门禁 A**：PASS。依据非空且 §3 逐项驱动设计（F-07）。
2. **门禁 B**：FAIL。状态值合法（H1/H2 `unverified_high_risk`，H3 `unverified_minimal_probe`，H4 `verified_in_literature`），但探针判定不可独立证伪且与错误语义冲突（F-01）；未发现把 H1 兼容性当既定事实落地为写实现——`OzonCompatAdapter` 已标注依赖 H1（§4.1 L62），此点合格。
3. **章节完整性**：PASS。§1-§13 齐全、顺序正确、无空章节；§9/§13 为规划与变更日志，内容充实。
4. **MVP 推荐合理性**：FAIL（MEDIUM）。零写风险+Mock 骨架的核心论证成立，与「先做最小闭环」一致，且 §5.3/L27 明确标注需人工批准；但关键论据与对比前提不一致（F-04）。
5. **接口切换抽象层**：FAIL（HIGH）。§4.1 抽象协议与 `API_PROVIDER` 切换设计合理，业务域只依赖抽象；但回滚目标未实现（F-02）。
6. **安全基线**：FAIL（HIGH）。env 读取+fail-fast+日志脱敏+不落文档（§6.5/§3）、dry-run+两阶段+TTL/一次性（§6.2）、审计字段（§6.2）、`E_ADAPTER_PATH` 区分 404 纯文本（§6.4）均有设计；confirm_token 身份/状态/摘要范围缺失（F-03）。
7. **AI 决策边界**：条件 PASS。一期建议+人工确认严格限定（§2 L25、§4.3、§8）；升级前提不可完全度量（F-05）。
8. **工具契约**：PASS（附观察）。§6.3 表含输入/输出/权限级别/一期状态，写工具默认禁写，统一经确认闸门；但闸门实现缺口见 F-03。
9. **技术选型**：CONDITIONAL PASS。§7 有选择、理由与替代方案，FastAPI 同进程 serve 静态页适合单服务器交付；集成层选型缺失（F-06）。
10. **测试策略与验收**：CONDITIONAL PASS。§12 逐条对应任务卡 5 条 acceptance_criteria，含覆盖率≥80%、端到端与无密钥明文门槛；但确认闸门测试场景不足（F-03）。
11. **一致性检查**：FAIL。H1 判定与 `E_ADAPTER_PATH` 语义冲突（F-01）；四大域/交付形态/最多 2 轮返工/人工审批无冲突；MVP 需人工批准已在 §2/§5.3/§10 标注。

## required_changes

阻塞项（返工后复审）：
1. 修复 F-01：重写 §8 H1/H2/H3 探针为独立、可证伪、与 §3/§6.4 语义一致的计划，禁止以 404 纯文本直接判 H1 失败，H2 独立探测鉴权，H3 区分代理拦截。
2. 修复 F-02：给出可执行的接口切换回滚 runbook，明确 last-known-good 适配器与演练要求。
3. 修复 F-03：补全 confirm_token 摘要范围、服务端原子状态、确认人身份/二次授权与审计绑定。

非阻塞改进项：
4. 修复 F-04：修正 MVP 候选矩阵论据与前提一致性，补 endpoint/动词映射。
5. 修复 F-05：把 §8.1 升级前提改为可计算、可审计的指标。
6. 修复 F-06：补 §7 集成层技术选型或列为阶段 0 待决项。

## 人工决策说明

任务卡 `open_questions`（Client-Id、代理/网络、部署环境、MVP 范围）仍需人工提供/批准；架构文档状态为 draft 且已标注 MVP 需人工批准，此点合规。但 **不建议在当前版本提交人工审批**：应先由 architect 完成 F-01~F-03 返工并通过复审，再将「MVP=①只读数据看板」连同探针结果与回滚 runbook 一并提交人工批准。返工轮次计数：本次为第 1 轮返工建议（任务卡通上限 2 轮）。
