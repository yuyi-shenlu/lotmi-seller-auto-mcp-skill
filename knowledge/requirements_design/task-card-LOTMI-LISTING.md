# 任务卡 LOTMI-LISTING-001

- **task_id**: LOTMI-LISTING-001
- **title**: Lotmi 快速上品 ERP（一期：AI 辅助批量上品）
- **objective**: 在已跑通的 Lotmi 只读系统基础上，实现"图片→俄语标题/描述→属性草稿→批量确认提交→状态追踪"的快速上品闭环，人工把控类目/实物数据/价格与批量确认。
- **current_state**: STAGE_1_4_DONE_DRYRUN（主体+v1.2 增补实现并验收 PASS，145 测试全绿；**首单真实试跑 dry-run 成功**：trial-listing-first-dryrun-20261212.md，零真实写，历史标题语料命中同款；工程遗留：/v3/product/info/list 进契约+export_title_corpus 两跳化；阶段 5 真实写须按架构 §10 六条件单独批准 + H1 探针成功）
- **pm_rulings（2026-12-12）**: ① H2/H3 最小探针由架构师在架构 §8 补齐——**接受**（门禁闭合的合理行为，无需 PM 回填任务卡）；② 门禁 C 架构师未派独立子代理、自调研替代——**形式偏差**，补派独立 researcher 复核 research-report-LOTMI-LISTING-001.md（COS/OSS 选型事实、跨境可达性判断、license hard constraint），复核通过视为门禁 C 满足，不整份返工；③ 架构审查 PASS 后用户补充标题生成策略（历史标题优先 + 图片识别补新词 + 手动兜底）——**并入 v1.1**，属用户指示的需求细化 + 文档级 LOW 修正，不改变模块边界/闸门/验收标准，不触发重新审查；④ 用户 10:55 增补：**一图流交互**（给图→候选→选择，表格只留实物列、offer_id 自动生成）+ **历史标题分词**（长标题拆词块+词频+n-gram）——属 ③ AI 草稿层边界内增补，并入 v1.2，随增补实现聚焦复核，不整份重审；⑤ 用户 14:09 形态升级：**交互主界面改为 WorkBuddy 在线工作台草稿箱**（方案 B；调研证实 Lotmi 无商品草稿箱 API，见需求单 14:09 行）——审核环节从聊天确认改为工作台在线编辑（候选标题选择/实物数据/类目确认），提交仍走既有闸门，表格导入降级为批量通道；同款实物数据改由**历史真实值复用**（只读 attributes/prices 接口，非 AI 猜，价格标待复核）；属交付形态细化，生成/闸门/提交模块复用不变，随实现聚焦复核
- **retry_count**: 0
- **owner**: pm（产品经理总控）
- **priority**: P0
- **created_at**: 2026-12-12 10:22 GMT+8
- **updated_at**: 2026-12-12 14:15 GMT+8
- **approval**: 用户于 2026-12-12 10:22 确认需求对接单并批准正式立项进入架构设计；2026-12-12 10:36 批准架构 v1.1 进入编码（阶段 1–4 dry-run）
- **depends_on**: LOTMI-AUTO-001（已跑通的真实只读系统，复用其确认闸门/审计/env/限流/三态适配器）

## 需求来源
- 需求对接确认单：`knowledge/requirements_design/requirement-confirm-LOTMI-LISTING.md`（用户逐项确认）
- 平台事实基线：`knowledge/requirements_design/lotmi-listing-platform-knowledge.md`（门禁C调研，285接口Swagger+44万字符文档）
- API 事实基线：`knowledge/requirements_design/lotmi-api-console-facts.md`（基址/鉴权/白名单/错误码）
- 用户截图诉求：快速上品 Ozon/Lotmi ERP + AI 生成俄语标题 + 根据产品图片提示词填参数

## scope_in（一期范围内）
1. **表格导入**：表格只保留 AI 不可推导的必填列（重量/尺寸/价格/VAT/单位）；offer_id 可自动生成，类目/属性由候选选择替代填表（一图流）
2. **图片托管**：云对象存储适配器（COS/OSS），本地图自动上传拿公网 URL；可插拔接口
3. **AI 生成草稿**：WorkBuddy 读图 + 表格 + 历史标题语料，生成俄语标题/描述/属性草稿清单（≤255字符）；标题**优先复用以往标题数据**（店铺现有商品只读导出 + 用户补充语料），图片识别补新词（按需），手动添加兜底；草稿记录 `title_source`；历史标题先**分词**（词块+词频+n-gram），AI 组合词块出多个候选标题供选择
4. **批量提交闸门**：dry-run 预览 → 用户批量确认 → prepare/commit → `/v3/product/import` 提交（≤100件/批）
5. **状态追踪**：task_id 轮询 `/v1/product/import/info`，逐项结果/失败原因汇总
6. **安全复用**：确认闸门/审计/env 凭证/限流退避（复用 lotmi-auto，不重造）

## scope_out（一期范围外）
- 库存设置开卖自动化（发布后用户自行处理或二期）
- 改价/发货/客服等其他域（属 LOTMI-AUTO 后续阶段）
- 大规模流水线（一期仅 1-10 件试水）
- LotmiNativeAdapter（阶段4.5，本任务不依赖）
- 全自动提交（必须人工批量确认）

## constraints（约束）
- 底层基址 `api-seller.lotmi.cn`（禁用旧域名 api-seller.ozon.ru）
- 图片必须公网 URL（JPG/PNG ≤30张），对象存储凭证存 env 不落库不落日志
- 14 个必填字段不可缺；尺寸/重量/类目/价格/VAT 由用户填表，不由 AI 猜
- 标题按 ≤255 字符保守生成（schema 500 与错误文案 255 冲突）
- 写操作必须 dry-run + 人工批量确认 + 审计；一期写操作需用户批准后方可真实执行
- 遵守 ai-team-workflow v2.1：门禁 A/B/C、独立审查、最多2轮返工、重大变更人工审批
- 跨境图片可达性（国内对象存储 vs 境外 Lotmi 服务器）列为必测假设

## baseline_diagnosis_refs（门禁 A 强制，非空）
1. 需求对接确认单 requirement-confirm-LOTMI-LISTING.md：用户逐项确认的决策
2. 上品平台调研 lotmi-listing-platform-knowledge.md：285接口Swagger事实基线，每条带来源
3. lotmi-auto 真实联调：新基址已跑通、四类真实数据解析成功、62测试全绿、确认闸门/审计已验证

## core_hypotheses（门禁 B）
- **H1**: 国内云对象存储的图片 URL 能被 Lotmi 境外服务器成功下载 → `unverified_high_risk`（错误码 all_image_failed 存在；需最小探针：传一张测试图到 COS/OSS，用 /v3/product/import 提交一件测试商品，看导入状态与错误）
  - 成本：<30分钟（需用户提供云存储凭证）
  - 成功=imported 且前台可见图；失败=all_image_failed → 需境外节点/CDN方案
- **H2**: 用户填表提供的类目ID/type_id/属性字典值能被 /v3/product/import 接受 → `unverified_minimal_probe`
- **H3**: 标题长度实际生效上限（255 vs 500）→ `unverified_minimal_probe`
- **H4**: 批量提交闸门可复用 lotmi-auto 的 prepare/commit 机制 → `verified_in_code`（已实现并测试）

## acceptance_criteria（验收标准）
- 架构文档含门禁 A 基线引用、门禁 B 假设与最小探针（描述/成本/成功失败判定）
- 明确图床选型（COS/OSS 二选一）与理由、境外可达性测试方案
- 明确表格模板字段、AI 生成草稿流程、批量提交闸门与审计
- 明确真实写操作的批准门槛（一期默认 dry-run 或需人工批准）
- 独立审查 Agent 独立审查通过（verdict=PASS）

## open_questions
1. 云对象存储选腾讯云 COS 还是阿里云 OSS？用户是否已有账号？凭证何时提供？
2. 表格模板字段最终形态（是否含类目 ID、属性字典值，还是由系统查表填充）
3. 是否有 Lotmi 沙箱环境可测写操作，避免拿真实店铺试错？
4. 标题 255/500 上限、图片像素/大小限制需实测
5. 描述属性 id:4191 等语义需按目标类目复核

## relevant_files
- knowledge/requirements_design/requirement-confirm-LOTMI-LISTING.md
- knowledge/requirements_design/lotmi-listing-platform-knowledge.md
- knowledge/requirements_design/lotmi-api-console-facts.md
- lotmi-auto/（可复用代码基线）
