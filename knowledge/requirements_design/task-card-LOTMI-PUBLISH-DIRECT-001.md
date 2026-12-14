# 任务卡 LOTMI-PUBLISH-DIRECT-001

- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **title**: 上品发布链路整体迁移到公司服务器：服务器侧草稿存储 + 在线确认前端 + 直连 Lotmi 写接口真实上架（不设项目安全闸门）
- **objective**: 本机生成的草稿上传到公司服务器；用户在服务器网页上确认/编辑；点「发布」后由服务器常驻进程直接调用 Lotmi 写接口真实创建商品（1–10 件试水），全链路不经过 ConfirmationGate / ApprovalVerifier / ALLOW_REAL_WRITE / 独立二次确认；结果与失败原因回写草稿记录。
- **background**: 现状 `deploy/listing_publish_watcher.py` 在 agent 会话内运行（会话结束即停），写路径被多重闸门锁死只跑 dry-run。用户 2026-12-12 指示：发布脱离 agent、直接走 API、关闭项目安全闸门，并进一步拍板**整条链路搬到公司服务器**。
- **requester**: 用户（2026-12-12 明确指示 + 授权真实写 + 授权只读勘察服务器）
- **priority**: P0
- **retry_count**: 2（实现返工第 1 轮：PM 核验发现 `desc_ru` 未作为 attribute 4191 提交；**第 2 轮：独立审查 `RR-LOTMI-PUBLISH-DIRECT-001-impl-01` verdict=REJECT，H1 ingest 无运行时触发 + M1–M5**。**已达自动返工上限 2 轮**，本轮返工后若仍需返工则升级人类决策）
- **created_at**: 2026-12-12 GMT+8
- **updated_at**: 2026-12-12 GMT+8（v2：整链路迁服务器 + 四项数据决策）
- **depends_on**: LOTMI-LISTING-001（阶段 1–4 dry-run 已验收，145 测试全绿）、LOTMI-AUTO-001（真实只读已跑通）
- **architecture_ref**: `knowledge/requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.md`（v1.0，本机守护进程方案，**已被用户决策推翻**；其写端点契约核对与只读实测结论继续有效）；**当前基线 = `architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`（已批准）**

## 范围

**scope_in（范围内）**：
- [ ] 服务器侧草稿存储（自建，替代 WorkBuddy 草稿表）与草稿上传接口（本机生成后推送）
- [ ] 服务器侧在线确认前端：沿用既有交互语义（选项卡 待审核/已确认/已提交/已发布；已确认选项卡字段区直接展开；候选标题；「标记已确认」校验；「发布」按钮；按钮必须有可见反馈；每条俄语内容带中文翻译注释）
- [ ] 类目/类型 + 目标类目 5 项必填属性（性别/品牌/颜色/尺码/类型）**全部改下拉**，选项来源为 Lotmi 历史商品记录 + 类目树/属性字典；**用户已批准改前端**
- [ ] 图片上传到服务器并生成公网 URL（供 Lotmi 下载）
- [ ] 服务器常驻发布进程：预检 → 直连 `POST /v3/product/import` → 轮询 `/v1/product/import/info` → 回写结果与状态
- [ ] 币种自动跟随账户币种（预检读 `/v1/seller/info` 的 `company.currency`）
- [ ] 失败可定位、不无限重试；成功回写 PUBLISHED

**scope_out（范围外）**：
- [ ] 不做全自动批量流水线（仅 1–10 件人工点发布）
- [ ] 不改库存/改价/发货/客服
- [ ] **草稿生成仍在本地**（现有 `lotmi-title-generator` skill），服务器只负责存储 + 确认 + 发布（用户 2026-12-12 拍板）
- [ ] 不在本机 `lotmi-auto` 里删闸门代码（闸门链路冻结；服务器侧新链路本就不经过它）
- [ ] 不动服务器上现有站点与服务（wantong.shop / staging / 宝塔面板 / redis / java / VNC 等）

## 约束（constraints）

- Lotmi 基址固定 `https://api-seller.lotmi.cn`，双 Header（Client-Id + Api-Key）；凭证只存服务器端，不进前端、不落日志
- 写端点契约以官方 swagger 事实为准：`POST /v3/product/import`，`v3ImportProductsRequestItem` 必填 14 项含 **`attributes`**；**无顶层 `brand`**（品牌走 attribute id=31）；`currency_code` 必须与账户币种一致
- **账户币种实测 = CNY**（`/v1/seller/info` → `company.currency="CNY"`, `country="CHN"`）
- **服务器事实（2026-12-12 只读勘察）**：Debian 12 bookworm / Python 3.11.2 / pip3 23.0.1 / nginx 运行中（80、443、8443、8444、6443）/ systemd 252 / 宝塔面板 8889 / 本地 redis 6379 / 出网正常（pypi 200，`api-seller.lotmi.cn` 主机可达 GET / 返回 404 属正常）/ 公网 IP `<SERVER_IP>` / **磁盘 99G 已用 84G，仅剩 11G** / 内存 16G 可用约 9.5G / 8080、8090、9000 端口空闲 / 80 端口默认站点是 `staging.wantong.shop <SERVER_IP>`（root `/var/www/staging-web/current`）
- 服务器是**共享生产环境**（wantong.shop B2B/B2C、staging、宝塔面板等），部署不得影响现有站点；优先独立端口 + 独立目录 + systemd 单元
- **服务器出口 IP `<SERVER_IP>` 必须加入 Lotmi API 密钥白名单**（当前只加了本机 `<LOCAL_PUBLIC_IP>/32`）——需用户在卖家后台操作
- 实物数据（尺寸/重量/价格/VAT/类目）必须来自人工填写或历史真实值，AI 不得猜
- 遵守 ai-team-workflow：门禁 A/B、独立审查、最多 2 轮自动返工、重大变更人工审批；**远程部署属影响外部系统的动作，实施前需用户单独确认**

## 相关文件与知识

**relevant_files**：
- `lotmi-auto/app/listing/orchestration/batch_builder.py`（payload 映射，需按官方 schema 修正）
- `lotmi-auto/app/listing/orchestration/status_tracker.py`
- `lotmi-auto/app/api/base.py`、`app/api/client.py`、`app/api/adapters/ozon_compat.py`、`app/api/endpoint_contract.py`、`app/api/errors.py`、`app/config.py`
- `lotmi-auto/deploy/listing_publish_watcher.py`（现役 watcher，冻结为 dry-run 演示）
- `workbench/listing-draft-box/frontend/index.html`（前端交互语义基线）
- `88676207/lotmi-swagger-parsed.json`（官方 OpenAPI 事实源，285 path）

**knowledge_refs**：
- `requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.md`
- `requirements_design/lotmi-api-console-facts.md`
- `requirements_design/lotmi-listing-platform-knowledge.md`
- `execution_records/diagnostic-h1h2h3-probe-20261212.md`
- `execution_records/trial-listing-first-dryrun-20261212.md`
- `HANDOVER.md`

## 验收标准（acceptance_criteria）

- [ ] 本机生成的草稿可上传到服务器并在网页可见、可编辑、可确认
- [ ] 类目/类型与 5 项必填属性均为下拉，选项来自 Lotmi 历史记录/属性字典，非裸填 ID
- [ ] 点「发布」后发出**真实** HTTP 写请求并创建线上商品；结果含 task_id 与逐项状态/错误码
- [ ] 发布链路不经过任何项目安全闸门组件（代码可核验）
- [ ] 图片 URL 公网可达（无认证可 GET），且 Lotmi 侧导入未报图片类错误
- [ ] 币种与账户一致（自动跟随），不出现币种类 400
- [ ] 失败可定位、不静默、不无限重试；成功记录状态回写 PUBLISHED
- [ ] 服务器现有站点与服务未受影响（部署前后对比有证据）
- [x] 独立审查 Agent 审查通过（verdict=PASS）——`execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md`（2026-12-12）

## 强制门禁字段

### baseline_diagnosis_refs（门禁 A，非空）

1. `knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md` — 真实联调探针：基址 `api-seller.lotmi.cn`、凭证有效、白名单生效；**Ozon 兼容假设证伪，应为 Lotmi 原生接口**；错误信封 `rpcStatus{code,message,details}`；鉴权失败是错误文本
2. `knowledge/execution_records/trial-listing-first-dryrun-20261212.md` — 首单 dry-run 全链路跑通，零真实写
3. `knowledge/requirements_design/lotmi-api-console-facts.md` — 285 接口事实基线（只读端点已核对）
4. `88676207/lotmi-swagger-parsed.json` — 官方 OpenAPI 原始件（PM 已复核：`/v3/product/import` 存在；item 必填含 `attributes`；**无顶层 `brand`**；`currency_code` 须与账户一致，枚举 RUB/BYN/KZT/EUR/USD/CNY）
5. `knowledge/requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.md` — v1 架构：写端点逐字段核对、6 项只读实测、14 条假设状态、145 测试全绿
6. **PM 复核实测（2026-12-12，只读）**：`/v1/seller/info` → `currency=CNY`、`country=CHN`；`/v1/description-category/tree` 827 KB，**`17036735` / `97672` 均不存在**，`200000933` / `93137` 存在
7. `HANDOVER.md` §5/§6/§8 — watcher 生命周期、已修踩坑（`--stdin`、float 数字、失败也要标 DONE）、工程遗留
8. **服务器只读勘察（2026-12-12）** — 见 constraints 中的服务器事实
9. 代码事实：写路径从未实现（`_request` 硬拦截 write、`create_product` 三处占位）；闸门与写实现是两道独立的锁

### core_hypotheses（门禁 B）

| # | 假设 | 验证状态 | 探针计划 | 风险 |
|---|------|---------|---------|------|
| H1 | `/v3/product/import` + 修正后的 payload 可被接受 | unverified_minimal_probe（契约已逐字段核对官方 swagger，**契约核对 ≠ 实测**）| 探针 P9：`real` 模式单件真实提交（不传 barcode）→ 拿 `task_id` → 轮询到 `imported`；失败不重试 | 中 |
| H2 | 服务器提供的公网图片 URL 能被 Lotmi 下载 | unverified_high_risk | 先无认证 GET 自检，再单件提交看是否 `all_image_failed` | 高 |
| H3 | Lotmi 接受 **http + 非标准端口** 的图片 URL（或需 80/443） | unverified_minimal_probe | 用 8080 与 80 各试一张，比对导入结果 | 中 |
| H4 | 服务器出口 IP `<SERVER_IP>` 加白后可调用 Lotmi API | unverified_minimal_probe | 加白后服务器上跑一次只读 `/v1/seller/info`，需用户后台操作 | 高 |
| H5 | 历史商品记录 + 类目树/属性字典能提供类目与 5 项必填属性的下拉选项 | unverified_minimal_probe | 拉 `/v3/product/list` + `/v3/product/info/list` 取现有 42 件商品的真实类目/属性值；与类目树/属性字典比对 | 中 |
| H6 | 目标类目必填属性可由历史值或人工选择补齐（草稿表需新增字段） | unverified_high_risk | 选定类目后调 `/v1/description-category/attribute` 取 `is_required` 列表逐项确认来源 | 高 |
| H7 | 账户币种 CNY 下可正常提交（草稿原写 RUB 必报错） | verified（证伪 RUB）| 预检自动跟随账户币种 | 低 |
| H8 | 服务器磁盘 11G 够支撑图片存储 | unverified_minimal_probe | 估算单件图片体积 × 预期件数 + 清理策略 | 中 |
| H9 | 本机草稿上传到服务器的通道可用（HTTP API） | unverified_minimal_probe | 服务器起最小上传接口，本机推一条草稿 + 一张图 | 中 |
| H10 | 服务器部署不影响现有站点与服务 | unverified_minimal_probe | 独立端口 + 独立目录 + systemd；部署前后 `ss -tlnp` / 站点 HTTP 200 对比 | 中 |
| H11 | 是否 FBP 决定 `barcode` 必要性 | unverified_high_risk | 用户选择「先不传 barcode 试跑一件」，看平台是否强制 | 中 |
| H12 | 写请求以 `offer_id` 为幂等键（create-or-update），失败不重复创建 | verified_in_literature（官方方法描述支持，本项目未复现）| — | 低 |

## 状态

- **current_state**: WAITING_APPROVAL（实现阶段 EXECUTION_REVIEW **verdict=PASS**——独立复审 `execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md` 已于 2026-12-12 落盘：CRITICAL/HIGH/MEDIUM/LOW 全 0，门禁 A/B/C 通过，H1+M1–M5+L4 逐条验证通过，两套测试亲测 130/145 exit 0。任务整体停在「部署前人类阻塞项」：依架构 §1，Step 0（服务器 IP 加白）未完成前不得声称可发布；生产部署需用户单独确认）
- **owner**: product_manager
- **architecture_baseline_version**: **v1.2.1**（`architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`，APPROVED；v1.2.1 为审查驱动的补丁：明确 ingest 由 publisher 循环驱动、门禁 B 枚举订正、swagger 体积订正）
- **previous_agent_summary**: PM 已核验 v1 关键结论（写端点 schema、账户币种 CNY、占位类目无效）并完成服务器只读勘察；用户拍板整链路迁服务器、属性全下拉并批准改前端、币种自动跟随、FBP 先试跑、草稿生成留在本地。架构 v1.1/v1.2 由 PM 代行架构师产出（独立架构师子代理额度耗尽 403）。工程师第 1 轮交付经 PM 核验退回 1 处缺陷（`desc_ru` 未作为 attribute 4191 提交），返工完成并经 PM 复验（server 95 passed、lotmi-auto 145 passed，`lotmi-auto/` 零改动）。**独立执行审查（用户批准重试子代理）已完成：`knowledge/execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl-01` 结论 REJECT**——门禁 A 通过、门禁 B 基本通过（枚举越界已由 PM 在 v1.2.1 订正）；写契约/预检/写不重试/dry_run 默认/暴露面/凭证隔离均与基线一致；**HIGH×1：`scan_inbox` 无任何运行时触发点（PM 已独立复核确认）**，MEDIUM×5（崩溃窗口重复提交、轮询超时卡 SUBMITTED、公网基址默认回环、前端保存清空非必填属性、报告未披露缺口），LOW×6、INFO×5。
- **process_deviation（需人类知悉）**: ① 架构师角色由 PM agent 代行（v1 由独立子代理完成，v1.1 未）；② 独立执行审查首轮曾因子代理额度 403 耗尽而延后，**现已恢复并完成两轮独立复审**——复审 01 verdict=REJECT（已返工）、复审 02 verdict=PASS（子代理 `execution_reviewer_02` 于 2026-12-12 完成，报告落盘、亲测两套测试），流程偏差已闭合；② 附带的门禁 C 流程留痕（无独立调研子代理、架构师 PM 代行）在复审 02 记 INFO，既有调研资产可追溯且事实/推断分离，未实质削弱门禁结论。
- **open_questions**:
  1. 服务器 IP 加 Lotmi API 白名单——**需用户后台操作**（阻塞 H4；填 `<SERVER_IP>/32`）
  2. 图片对外用独立端口（8080）还是挂到现有 80 端口站点路径下（会影响 staging 站点配置）——由架构师给方案并评估风险
  3. 草稿存储选型（SQLite / PostgreSQL / 复用服务器本地 redis 之外的方案）——由架构师定
  4. 服务器上是否需要 HTTPS/域名（当前无我方域名与证书，只有 bt.wantong.shop 证书）——**审查 L/H18 建议尽快上 HTTPS，待用户决定**
  5. 本机上传通道的鉴权方式（服务器公网暴露，需防未授权写入）
  6. 图片体积与清理策略（磁盘仅剩 11G）
  7. **真实写件数上限（审查提出）**：`publisher.process_pending` 会处理全部待发布草稿，代码侧无上限，而用户授权仅 1–10 件；是否加配置上限（如单次/单日 ≤10）还是纯人工把关——**需用户决定**（属安全敏感改动，不擅自加）
  8. 审查 L5（`/healthz` 每次请求都打上游）暂列已知问题、不在本轮返工范围

## 审批记录

| 时间 | 审批人 | 内容 | 结论 |
|------|--------|------|------|
| 2026-12-12 | 用户 | 关闭项目安全闸门（真实写解锁） | APPROVED |
| 2026-12-12 | 用户 | 发布形态改为独立常驻进程直连 API | APPROVED |
| 2026-12-12 | 用户 | 授权对 Lotmi 线上做真实写入（1–10 件试水） | APPROVED |
| 2026-12-12 | 用户 | 工作流门禁 A/B 保持开启 | APPROVED |
| 2026-12-12 | 用户 | **整条链路搬到公司服务器**（草稿存储 + 前端 + 发布进程） | APPROVED |
| 2026-12-12 | 用户 | 类目/类型与 5 项必填属性全部改下拉，**批准改前端** | APPROVED |
| 2026-12-12 | 用户 | 币种自动跟随账户币种 | APPROVED |
| 2026-12-12 | 用户 | FBP 不确定，先不传 barcode 试跑一件 | APPROVED |
| 2026-12-12 | 用户 | 草稿生成留在本地，服务器只负责存储 + 确认 + 发布 | APPROVED |
| 2026-12-12 | 用户 | 授权 SSH 只读勘察公司服务器 | APPROVED |
| 2026-12-12 | 用户 | **批准架构 v1.1 为基线并进入工程师实现** | APPROVED |
| 2026-12-12 | 用户 | 页面访问方式改为**公网可访问 + 口令**（覆盖 v1.1 的 SSH 隧道方案）→ 架构修订为 v1.2 | APPROVED |
| 2026-12-12 | 用户 | 独立审查在实现完成后重试子代理 | APPROVED |
| 2026-12-12 | 用户 | 旧快照任务卡归档到 `requirements_design/archive/` | APPROVED |

## 变更日志

| 时间 | 修改者 | 变更 |
|------|--------|------|
| 2026-12-12 | product_manager | 建卡；写入门禁 A 基线引用与门禁 B 假设 |
| 2026-12-12 | product_manager | v2：按用户决策改为整链路迁服务器；补入服务器勘察事实、PM 复核实测、12 条假设与 6 项未决问题 |
| 2026-12-12 | product_manager | 架构 v1.2 批准冻结；旧快照任务卡归档；批准进入实现 |
| 2026-12-12 | product_manager | PM 核验工程师交付（server 90 测试、本地 145 全绿、写不重试、仅监听 127.0.0.1、默认 dry_run、无凭据泄漏）→ 发现 `desc_ru` 未作为 attribute 4191 提交，退回返工（retry_count=1） |
| 2026-12-12 | engineer | 返工完成：`payload.py` 追加 attribute 4191（显式 attrs 优先、空白不追加）+ 3 组用例；server 95 passed、lotmi-auto 145 passed |
| 2026-12-12 | product_manager | 复验返工通过，状态转 EXECUTION_REVIEW，派发独立执行审查子代理 |
| 2026-12-12 | execution_reviewer | 出具 `review-report-LOTMI-PUBLISH-DIRECT-001-impl.md`：verdict=**REJECT**；门禁 A 通过、门禁 B 基本通过；HIGH×1（ingest 无运行时触发）、MEDIUM×5、LOW×6、INFO×5；亲自重跑 server 95 / lotmi-auto 145 均 exit 0 |
| 2026-12-12 | product_manager（代行 architect） | 架构补丁 **v1.2.1**：明确 ingest 由 `lotmi-publisher` 循环驱动 + 手动 CLI（不新增第三个 systemd 单元）；门禁 B 枚举订正（H1→`unverified_minimal_probe` + 探针 P9、H12→`verified_in_literature`）；swagger 体积订正。PM 已独立复核 H1 成立 |
| 2026-12-12 | product_manager | 退回工程师第 2 轮返工（**retry_count=2，已达上限**）：H1 + M1–M5 + L4；L3 改报告措辞不改 install.sh；L5 记为已知问题不返工；件数上限交用户决定 |
| 2026-12-12 | engineer | 第 2 轮返工交付：H1（publisher 循环每轮先 scan_inbox + `python -m server.app.ingest`，无第三个单元）、M1（submitting 写意图 + unknown 收口 + 重启不重发）、M2（requery/recover）、M3（real 阻塞回环基址）、M4（attrs 合并）、M5（报告如实 + I5 重跑演练）、L4（shlex.quote + rename 顺序）；server 130 passed、lotmi-auto 145 passed |
| 2026-12-12 | product_manager | 复验返工通过（关键改动逐项核到、两套测试亲自复跑 130/145 exit 0）；复审子代理派发被用户暂缓，转出交接文档 `execution_records/handover-LOTMI-PUBLISH-DIRECT-001.md` |
| 2026-12-12 | product_manager | 用户指示「继续做完」→ 恢复 EXECUTION_REVIEW，派独立复审子代理 `execution_reviewer_02` |
| 2026-12-12 | execution_reviewer | 复审 02 出具 `review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md`：**verdict=PASS**；CRITICAL/HIGH/MEDIUM/LOW 全 0，INFO×6；门禁 A/B/C 通过；H1+M1–M5+L4 逐条验证通过；亲测 server 130 / lotmi-auto 145 均 exit 0；状态转 WAITING_APPROVAL（部署前人类阻塞项 D1–D5） |
