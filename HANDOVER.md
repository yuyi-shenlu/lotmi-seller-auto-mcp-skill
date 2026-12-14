# Lotmi 上品自动化项目 · Agent 交接文档

> 交接时间：2026-12-12 15:11 GMT+8 ｜ 交接人：WorkBuddy agent（本会话）
> 阅读对象：下一个接管本项目的 agent。目标：10 分钟内掌握全貌、能独立重启链路、清楚真实发布前的待办。

---

## 1. 项目是什么

在已跑通的 Lotmi（Ozon 同源平台）**只读系统** `lotmi-auto/` 上，扩展「图片 → 俄语标题/描述/属性草稿 → 用户在线确认 → 一次提交 → 结果追踪」的上品闭环。

- 一期范围：1–10 件试水；默认 **dry-run**，任何真实写必须走批准门槛
- 用户拍板的交互形态：**WorkBuddy 在线工作台草稿箱**（客户在工作台编辑确认，点「发布」触发提交链路），表格导入降级为批量通道
- 标题策略：**历史标题语料优先复用**（分词+词块匹配），图片只提可确认属性补新词，手动兜底
- scope_out：库存开卖、改价/发货/客服、大规模流水线、全自动提交

**任务卡状态**：`STAGE_1_4_DONE_DRYRUN`（主体 + v1.2 增补，145 测试全绿，两轮独立验收 PASS；首单真实试跑 dry-run 成功，零真实写）。

## 2. 项目根目录速览

```
C:/Users/admin/Lotmi/
├── lotmi-auto/                  # 主程序（Python）
│   ├── app/                     # 应用代码：api/listing/governance/infra/integrations...
│   ├── deploy/                  # 试跑与运维脚本（见 §5）
│   ├── data/                    # trial/ publish/ corpus/ templates/ lotmi.db
│   ├── tests/                   # 145 个测试（全绿基线）
│   ├── .venv/                   # 虚拟环境，依赖已装好
│   └── pyproject.toml
├── workbench/listing-draft-box/ # 草稿箱页面源码（frontend/index.html，当前线上 v8）
├── skills/lotmi-title-generator/  # 标题生成 skill 的归档副本（生效原件在 ~/.workbuddy/skills/）
├── knowledge/                   # 需求/架构/评审/执行记录（**做任何事前先读对应文档**）
│   ├── requirements_design/     # 任务卡、需求确认单、架构 v1、平台知识库
│   └── execution_records/       # 试跑记录、评审报告、探针诊断
├── api-key.env                  # Lotmi API 凭据（CLIENT_ID/API_KEY）
└── .workbuddy/memory/           # 会话记忆日志（按日期，最完整的决策史）
```

## 3. 关键 ID 与资源（必须记住）

| 资源 | 值 |
|---|---|
| WorkBuddy 工作台页面 | `https://www.workbuddy.cn/space/d/OtF140aiTBZIBpbhEqcIEL`（node `OtF140aiTBZIBpbhEqcIEL`） |
| 草稿数据表（云端） | database_id `jtshVF4CP3e9wodUdO8b5P`，实体 listing_drafts，**20+ 字段** |
| 种子记录（首单夹克草稿） | record `HJSkzsEeQCy9xYFKF16Bo8`，offer_id `AI-TRIAL-001`，状态 CONFIRMED |
| 类目/类型占位值 | 17036735 / 97672（**演示值，真实提交前必须人工核验类目树**） |
| 发布请求/发布结果字段 | field_id `nmbXcv0m` / `N3cNDvML`（中文翻译 3 字段：3LDeT3z5 / MUm6hov0 / VgROWbGH） |
| WorkBuddy 数据库脚本目录 | `C:/Program Files/WorkBuddy/versions/5.13.1/resources/app.asar.unpacked/resources/plugins/workbuddy-builtin/skills/workbuddy-html/scripts/database/`（query_database_record.py / batch_update_database_records.py 等，**必须传 `--stdin`**） |

## 4. 草稿箱前端（线上 v8）——用户交互面

功能与布局（用户反复调过的，**别随意改动语义**）：

- **选项卡：待审核 / 已确认 / 已提交 / 已发布**（「全部」已按用户要求移除，默认进「待审核」）
- 生命周期：DRAFT → CONFIRMED → SUBMITTED → PUBLISHED（PUBLISHED 目前只是 UI 就位，写入方待真实发布后回写）
- 「已确认」选项卡内：标题 → 译：注释 → **字段区直接展开**（不点编辑）→ 候选标题；其他选项卡保持候选标题在前、字段区折叠在「编辑」里（**仅已确认选项卡特殊，这是用户明确要求**）
- 「标记已确认」：校验读**记录值**（非隐藏输入框），缺项弹红提示+自动展开编辑区；通过则落库（连未保存修改一起存）
- 「发布」按钮（已确认卡片）：写「发布请求」字段 → watcher 拾取 → 结果回写「发布结果」→ 页面 20 秒后自动刷新

改前端流程：编辑 `workbench/listing-draft-box/frontend/index.html` → `workbench_edit.py prepare --node-id OtF140aiTBZIBpbhEqcIEL --target frontend` → 覆盖临时目录里的 `Lotmi上品草稿箱.html` → `check` → `finalize`（详见 memory 日志 14:09 段的踩坑记录）。

## 5. 发布监听进程（watcher）——当前运行方式

`lotmi-auto/deploy/listing_publish_watcher.py`：

```
# 单轮测试
cd C:/Users/admin/Lotmi/lotmi-auto && ./.venv/Scripts/python.exe deploy/listing_publish_watcher.py --once
# 常驻轮询
./.venv/Scripts/python.exe deploy/listing_publish_watcher.py --interval 15
```

- 链路：轮询草稿表 → 发现「发布请求」非空且非 DONE 前缀 → 表格校验 → 草稿确认 → Mock 图床 → 闸门 prepare → commit（未解锁拒绝）→ 提交器 dry-run → 回写「发布结果」+ 请求加 DONE 前缀
- 日志：`lotmi-auto/data/publish/watcher.log`
- **生命周期注意**：watcher 是在 agent 会话里以后台任务启动的，**会话结束就停**。新会话接管后若用户要点发布，需先重启常驻监听（上面的命令），或考虑 MCP 化/系统服务化（见 §8）

已修过的坑（别再踩）：
1. 调 WorkBuddy 脚本**漏传 `--stdin`** → 更新静默失败、重复处理同一条（已修，wb_script 有输出校验）
2. 数字从表读出是 `300.0`（float）→ 校验要求整数（已修 `_num` 格式化）
3. 草稿 schema 要求 `images[].local_path` 且 `upload_status ∈ {ok, failed}`（已按此构造）
4. 失败结果也要标 DONE，否则无限重试（已修）

## 6. 安全闸门（本项目的灵魂，绝对不能绕）

`governance` 里的 ConfirmationGate + 编排层纵深防御：commit 顺序 approval_ref → ApprovalVerifier（fail-closed，默认 NoApprovalVerifier）→ ALLOW_REAL_WRITE → 闸门。任一不满足 → `E_DRY_RUN` / `E_CONFIRM_*` / `E_AUTH`，零真实 HTTP 写（write_calls 计数断言）。

**dry-run → 真实提交的六条件**（架构 §10，全部满足才可执行）：
1. 用户书面批准（时间/批准人/batch_id/范围 1–10 件）
2. `ALLOW_REAL_WRITE=true` 由用户在 env 显式设置
3. **H1 探针成功**（Lotmi 能真实下载 COS 图片；失败先切加速域名）
4. prepare 的 canonical 摘要与用户批准清单逐字段一致
5. commit 由**独立确认人**提供二次凭据（禁自批），令牌未过期且 status=prepared
6. AuditLogger 完整记录 who/when/what/target/before/after/result

**当前状态：真实写锁死**，点击发布执行 dry-run（结果里 `commit=rejected:E_AUTH` 即二次凭据先触发的拒绝，语义待核对——已知工程遗留）。阶段 5 解锁需要：用户批准 + COS 凭证（SecretId/SecretKey/bucket/region 存 env）+ H1 探针 + 二次凭据。

## 7. 标题生成 skill

- 生效原件：`C:/Users/admin/.workbuddy/skills/lotmi-title-generator/`（SKILL.md + references + scripts）
- 项目内归档副本：`Lotmi/skills/lotmi-title-generator/`（skill 升级后需同步）
- 能力：图片/文字/表格 → 俄语标题候选（历史语料复用优先，title_source 标记 history_reuse / image_new / manual）→ 校验（≤255、西里尔占比≥50%、违禁词、重复词根）→ 输出对齐 DraftItem schema
- `scripts/corpus_export.py`：导出店铺历史标题（列表接口拿货号→**回退详情接口拿真实俄语标题**，已缓存 `data/corpus/titles.txt`，现仅 3 条真实标题）
- 每条俄语标题**必须带中文翻译注释**（用户硬性要求，已固化进 SKILL/draft-schema）

## 8. 已知工程遗留 / 风险（下一个 agent 的待办清单）

| # | 事项 | 优先级 |
|---|---|---|
| 1 | **阶段 5 真实写解锁**：等用户批准 → 收 COS 凭证 → 跑 H1 探针 → 配 env → 1–10 件试水 | P0（等用户指令） |
| 2 | `/v3/product/list` 返回的 name 是货号、真实标题在 `/v3/product/info/list` 详情——**详情接口进契约 + export 两跳化**（skill 脚本已实现该逻辑，可反向固化进 lotmi-auto） | P1 |
| 3 | `E_AUTH` 拒绝码语义核对（commit 未解锁时先触发二次凭据而非 E_DRY_RUN，报错是否符合预期） | P1 |
| 4 | watcher 生命周期：会话级进程，考虑 MCP 化（stdio server 暴露 query_drafts/trigger_publish/validate_title/gate_status 等工具，还能顺带去掉 15s 轮询）或系统级常驻 | P1（用户已表达对 MCP 的兴趣，**尚未拍板做**） |
| 5 | WorkBuddy 版本路径硬编码：watcher 的 `WB_DB_SCRIPTS` 写死 `versions/5.13.1`，平台升级会失效 | P2 |
| 6 | 真实发布成功后把草稿状态回写 PUBLISHED（前端已支持） | 随阶段 5 |
| 7 | 历史标题语料仅 3 条，建议引导用户扩充语料 | P2 |

## 9. 踩坑备忘（WorkBuddy 平台侧，血泪换来的）

1. **swagger.json 是双层 JSON**：`json.load` 之后还要再 `json.loads`
2. **batch_add/batch_update 的 records 直接是属性 map**（无 properties 包装），值用 `{text:}`/`{number:}` 单键格式；一律走 `--stdin` 传 JSON 避免命令行编码问题；调用脚本**必须传 `--stdin`**
3. 数据页前端：元素须 `data-sp-bindable` + `data-sp-database-id`；动态文本一律 `textContent`（防注入）
4. 平台写入到读取视图有秒级延迟，写后立即回读可能拿到旧值
5. 数据库脚本返回 error JSON **不会抛异常**，必须检查返回值
6. 平台工作台脚本流程：`workbench_edit.py prepare → 覆盖临时目录文件 → check → finalize`，work-root 是 prepare 输出的临时目录

## 10. 新会话快速上手清单

1. 读本文件 + `knowledge/requirements_design/task-card-LOTMI-LISTING.md` + `.workbuddy/memory/` 最新日期日志
2. `cd lotmi-auto && ./.venv/Scripts/python.exe -m pytest -q` 确认 145 测试仍全绿
3. 问用户：是否重启发布监听？是否开始阶段 5（批准/COS 凭证/H1 探针）？
4. 改任何代码 → 跑测试 → 涉及闸门/提交的改动走独立验收留痕（项目惯例：评审报告进 `knowledge/execution_records/`）
5. 用户说「提交草稿箱」= 走闸门提交流程（默认 dry-run）；用户在卡片点「发布」= watcher 自动处理

## 11. 用户偏好（交互层面，务必遵守）

- 中文交流；UI 文案、卡片布局、选项卡名称按用户已确认的版本，**改动前先问**
- 用户不喜欢「AI 猜数据」：实物数据（尺寸/重量/价格）必须人工填或从历史真实值只读复用，AI 缺失项标待复核
- 每条俄语内容带中文翻译注释
- 按钮点了必须有可见反馈（弹窗/toast），错误别藏在折叠面板里（历史上两次 bug 都是反馈不可见导致的返工）
