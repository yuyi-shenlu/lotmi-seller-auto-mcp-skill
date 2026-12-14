# 审查报告：LOTMI-PUBLISH-DIRECT-001 实现阶段

> 模板来源：`.qoder-cn/skills/ai-team-workflow/templates/review-report.md`

## 元信息

- **review_report_id**: `RR-LOTMI-PUBLISH-DIRECT-001-impl-01`
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **review_stage**: EXECUTION_REVIEW（implementation）
- **author**: execution_reviewer Agent（独立执行审查）
- **created_at**: 2026-12-12T16:30:00+08:00
- **architecture_baseline_version**: v1.2（`architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`，APPROVED）
- **被审对象**: `server/`、`server/deploy/`、`client/push_draft.py`、`implementation-report-LOTMI-PUBLISH-DIRECT-001.md`
- **审查方式**: 只读代码核验 + 官方 OpenAPI 交叉核对 + 亲自重跑两套测试；未发任何 Lotmi 请求、未联网探测、未 SSH、未部署、未修改任何源码

## 结论

**verdict**: **REJECT**

**摘要**：写契约、预检、写不重试、dry_run 默认、暴露面、凭证隔离均与 v1.2 基线一致，两套测试我已亲自重跑（server 95 passed / lotmi-auto 145 passed，exit 0）。但存在 1 项 HIGH 实现缺陷：`ingest.scan_inbox` 在整个交付物中**没有任何运行时触发点**（无 API、无 worker 调用、无 systemd 单元、无 cron、无 `__main__`），草稿推送到 inbox 后永远不会入库，验收标准第 1 条与探针 P5 无法满足，且该缺口未在实现报告的 known_issues / remaining_work 中披露。属实现缺陷而非部署/人类事项，故退回工程师返工。

## 门禁 A/B 核验结论

**门禁 A：通过。** 架构 v1.2 §2「基线诊断依据」非空，9 条来源。逐个核验可读性：`knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md`、`trial-listing-first-dryrun-20261212.md`、`knowledge/requirements_design/lotmi-api-console-facts.md`、`88676207/lotmi-swagger-parsed.json`（实测 285 path）、`architecture-LOTMI-PUBLISH-DIRECT-001-v1.md`、`HANDOVER.md`（§5/§6/§8 标题均存在）全部可读。第 6/7/9 条为 PM 实测与代码事实，无独立文件可二次核验（记 INFO）。

**门禁 B：基本通过，1 处枚举越界（见 L1）。** §7 共 18 条假设（H1–H18 无缺号），每条均带状态；未验证项均挂 P1–P8 探针（含成本与判定标准）。**仍未验证且高风险的条目**（部署前后阻塞/风险，非实现缺陷）：H2 图片可被 Lotmi 下载（高）、H6 目标类目 5 项必填属性可补齐（高）、H11 不传 barcode（中高）、H18 明文 HTTP 口令（中高）；另有 H4 服务器 IP 加白（高，需人类后台操作）。

## 发现列表

### CRITICAL

无。

### HIGH

| # | 问题 | 证据 | 影响 | 重测标准 |
|---|------|------|------|---------|
| H1 | `scan_inbox` 无任何运行时触发点，草稿无法入库 | `server/app/ingest.py:175` 定义 `scan_inbox`；全仓仅 `server/tests/test_ingest.py` 调用。`server/app/main.py:109-247`（`create_app` 无 startup/lifespan 钩子）、`server/app/publisher.py:303-309`（`run_forever` 只 `process_pending`）、`server/deploy/`（仅 2 个单元，无 ingest 单元、无 cron/timer）、`ingest.py` 无 `__main__` | 链路第一公里断裂：scp 到 `/srv/lotmi/inbox` 的草稿永不进库，页面永远空白；验收标准 1、探针 P5 必然失败 | 补触发（如 publisher 循环内先 `scan_inbox`、或新增 `lotmi-ingest.service`/timer、或 API 端点）并加测试断言运行时确实被调用；部署后 P5 通过 |

### MEDIUM

| # | 问题 | 证据 | 影响 | 重测标准 |
|---|------|------|------|---------|
| M1 | 「已发写请求但未写 DONE」窗口内进程崩溃会重复提交 | `publisher.py:207-221`（置 SUBMITTED → `import_products` → 轮询最多 60×5s=300s → `_finish` 才写 DONE）；`store.py:303-315` 仅按 `publish_request NOT LIKE 'DONE%'` 取待处理；systemd `Restart=always` | 轮询期被杀/重启会再次发写请求；`offer_id` 幂等只防重复创建，不防重复写与原因不可判定（违反架构 §10「写不重试」意图） | 写前落 `submitting` 标记并让 `list_pending_requests` 跳过，或写后立即持久化 task_id、重启后只续轮询；补崩溃重启用例 |
| M2 | 轮询超时后草稿卡在 SUBMITTED，无恢复路径 | `publisher.py:132-143`（status=SUBMITTED）；`main.py:158-159`（SUBMITTED 不可编辑）、`main.py:188-189`（unconfirm 仅限 CONFIRMED）、`main.py:198-199`（publish 仅限 CONFIRMED） | 结果未知时用户既不能改也不能重发，只能改库 | 补「SUBMITTED 且已 DONE 且结果未知」的回退接口或自动回退 CONFIRMED |
| M3 | `LOTMI_PUBLIC_BASE_URL` 默认回环地址，预检自洽通过但 Lotmi 拉不到 | `config.py:80` 默认 `http://127.0.0.1:8090`；`preflight.py:53-67` 探活在本机自洽；`install.sh:17-20` 只校验 env 文件存在、不校验值 | 忘记配置时预检放行，真实提交才暴露 `all_image_failed`（P1 才兜住） | `install.sh` 断言该值为非回环公网地址，或预检拒绝 127.0.0.1/localhost 图片 URL |
| M4 | 前端保存会清空未渲染（非必填）属性 | `static/index.html:300-315`（`collectAttrs` 只收 `[data-attr-id]`）、`317-341`（只渲染 `is_required`）、`main.py:160-163`（attrs 整体覆盖） | ingest 带入的可选属性（含显式 4191）在点「保存修改」后丢失 | collect 时与原 attrs 合并，或后端 update 改为合并 |
| M5 | 实现报告未披露 H1 缺口，与代码不一致 | 报告第 34 行称 ingest 已实现、第 63 行演练为手工调用 `scan_inbox`；`known_issues`/`remaining_work` 均未提触发点缺失 | 偏差/遗留不如实，下游会误判可部署 | 返工报告补录该缺口与修复方式 |

### LOW

| # | 问题 | 证据 | 影响 | 重测标准 |
|---|------|------|------|---------|
| L1 | 门禁 B 状态枚举越界 | 架构 §7 H1（第 170 行）、H12（第 181 行）用 `verified_in_schema`，不在允许的四个值内 | 门禁校验口径不一致 | 映射为 `verified_in_literature` 或扩充枚举 |
| L2 | 事实性数字偏差 | 架构 §2 第 36 行称 swagger「2.35 MB」，实测 1,452,652 字节 | 轻微 | 订正 |
| L3 | 部署包不含测试，与 known_issue #5 不自洽 | `install.sh:31-33` 只拷 `app` 与 `requirements.txt`；`requirements.txt` 无 pytest | 「部署时在服务器 venv 重跑 pytest」需手工补 | install.sh 增加可选测试部署或报告改措辞 |
| L4 | 推送端远端路径未加引号 + rename 非原子 | `client/push_draft.py:115-116`（`f"{remote_base}:{remote_tmp}"`）、`120-123`（草稿 JSON 先于图片 rename，与注释「一次性 rename」不符） | 文件名含空格会失败；H1 修复后可能出现半套文件被 ingest | 远端路径加引号；先 rename 图片、最后 rename 草稿 JSON |
| L5 | `/healthz` 每次请求都打上游 | `main.py:129-133` | 外部监控频繁探测消耗配额 | 缓存或降频 |

### INFO

| # | 建议 | 说明 |
|---|------|------|
| I1 | 预检币种检查在 publisher 路径恒等 | 币种由 `resolve_account_currency` 唯一解析（`preflight.py:70-80`），`currency_mismatch` 实际不可触发；币种跟随本身正确 |
| I2 | name 上限 255 严于官方 | 官方 schema 描述为 500 字符；实现取 255，与架构 §5.1 一致，安全 |
| I3 | 工作区根目录存在两个明文凭证文件 | `api-key.env`（含 CLIENT_ID/API_KEY 键，mtime 2026-12-12 08:56）、`公司服-root.env`（mtime 2026-11-26）；均早于本次实现，且未被 `server/`、`client/`、`server/deploy/` 任何代码引用。**本次审查未回显任何值**。建议勿拷至服务器/勿入库 |
| I4 | `lotmi-auto/` 零改动已核验 | `lotmi-auto/app`、`lotmi-auto/tests` 最新 mtime 11:04/11:03，`deploy/listing_publish_watcher.py` 14:57，均早于实现起点 15:45；唯一新痕迹是本次重跑测试产生的 `.pytest_cache`（非源码） |
| I5 | 演练记录为返工前结果 | 报告第 63 行「4 条 attributes」；返工后含 `desc_ru` 应为 5 条，未重跑演练 |

## 实现 ↔ 架构一致性核验（要点）

- **payload 与官方 schema 一致（已交叉核对 `v3ImportProductsRequestItem`）**：必填 14 项齐备；无顶层 `brand`；`price`/`vat` 为 string；`depth/width/height/weight` 为整数且 >0；`currency_code` 枚举含 CNY；`images` ≤30；不传 `barcode`；描述走 attribute 4191（`payload.py:140-168`）。
- **响应解析与官方 schema 一致**：`/v1/seller/info` 顶层 `company`、`/v1/roles` 顶层 `expires_at`、`/v4/product/info/limit` 顶层 `daily_create/total`、类目树与类目属性走 `result`、import 走 `result.task_id`、import/info 走 `result.items` 且 `errors[].code` 优先——全部与 swagger 响应 schema 吻合。
- **写不重试**：`lotmi_client.py:185` `max_attempts = 1 if is_write else max_retries+1`；429 分支对写请求不重试。
- **默认 dry_run**：`config.py:77` + `is_real` 只认字面量 `real`，非法值抛错。
- **仅绑 127.0.0.1**：`main.py:257` 与 `lotmi-api.service:12`。
- **暴露面**：`nginx-lotmi.conf` 仅 `/uploads/[A-Za-z0-9]+\.(jpg|jpeg|png)` 免认证只读（`limit_except GET HEAD`、`autoindex off`），其余 `location /` 强制 Basic Auth + `limit_req`；无其他免认证路径；应用不提供上传 API。
- **安全**：SQL 全部参数化（列名来自固定白名单）；图片名经 `Path(name).name` 去目录（无穿越）；落盘名 `<sha256><ext>`；前端全量 `textContent`（无 `innerHTML`、无凭证透出）；`server/` 无硬编码凭证（仅测试夹具占位值）。
- **不经过项目安全闸门**：`server/`、`client/` 中无 ConfirmationGate / ApprovalVerifier / ALLOW_REAL_WRITE 任何引用，也不 import `lotmi-auto`。

## 测试执行证据（本人重跑）

| 命令 | 真实结果 | 退出码 |
|------|---------|--------|
| `cd C:/Users/admin/Lotmi && ./lotmi-auto/.venv/Scripts/python.exe -m pytest server/tests -q` | `95 passed, 1 warning in 8.00s` | 0 |
| `cd C:/Users/admin/Lotmi/lotmi-auto && ./.venv/Scripts/python.exe -m pytest -q` | `145 passed, 1 warning in 2.21s` | 0 |

说明：`server/pytest.ini` 的 `addopts=-q` 与命令行 `-q` 叠加成 `-qq`，会吞掉汇总行，故另跑一次不带 `-q` 取数字。唯一告警为 starlette TestClient 的 httpx 弃用提示。全部走 `httpx.MockTransport`（`conftest.py:119`），零真实 HTTP。

**测试通过但未覆盖的空档**：① 前端 681 行 JS 零自动化测试，「类目/类型与 5 项必填属性改下拉」仅经代码走查；② 无 M1（崩溃重启重复提交）、M2（SUBMITTED 卡死）用例；③ 无「`scan_inbox` 被运行时调用」用例（H1 因此逃过）；④ nginx 暴露面、systemd 绑定、install/rollback 无自动化验证；⑤ `test_default_image_probe_*` 用 monkeypatch 假 Client，未验真实 nginx `/uploads/` 三态（P8）。已覆盖：4191 描述、币种跟随、写不重试、dry_run 默认、预检各拦截、三路径 DONE。

## 验收标准逐条判定

| # | 标准 | 判定 | 证据 |
|---|------|------|------|
| 1 | 草稿可上传到服务器并在网页可见/可编辑/可确认 | **未满足** | H1：无 ingest 触发点 |
| 2 | 类目/类型与 5 项必填属性均为下拉，非裸填 ID | **部分满足，需部署后验证** | 类目/类型下拉已实现；必填属性仅在「字典型且取到值」时为下拉，否则回退文本框（`index.html:328-335`）；历史商品无属性取值（`options.py:194-199`）。需 P3 实测 |
| 3 | 点发布后发真实写并创建商品，结果含 task_id 与逐项状态 | **需部署后验证** | 代码路径完整且有测试；本次未发真实请求 |
| 4 | 发布链路不经过任何项目安全闸门 | **已满足** | 全仓无闸门引用 |
| 5 | 图片 URL 公网可达且 Lotmi 未报图片错误 | **需部署后验证** | P1 / H2 / H3 未执行 |
| 6 | 币种与账户一致 | **已满足** | `preflight.py:70-80` + `_check_currency` |
| 7 | 失败可定位、不静默、不无限重试；成功回写 PUBLISHED | **已满足（有遗留）** | 三路径写 DONE、rpcStatus 全量保真、`errors[].code` 优先；遗留见 M1/M2 |
| 8 | 服务器现有站点与服务未受影响 | **需部署后验证** | P6 未执行，本次未部署 |
| 9 | 独立审查通过 | **未满足** | 本报告 verdict=REJECT |

## 责任 Agent 与返工清单（required_changes）

| # | 发现 | 负责 Agent | 返工动作 |
|---|------|-----------|---------|
| H1 | ingest 无运行时触发 | engineer（architect 确认触发形态） | 补触发点 + 运行时调用测试 |
| M1 | 崩溃窗口重复提交 | engineer | 写前标记 / 续轮询 |
| M2 | SUBMITTED 无恢复路径 | engineer | 补回退路径 |
| M3 | 公网基址默认值危险 | engineer | install.sh 断言或预检拒绝回环地址 |
| M4 | 保存清空非必填属性 | engineer | 合并 attrs |
| M5 | 报告未披露缺口 | engineer | 返工报告补录 |
| L1/L2 | 门禁 B 枚举、事实数字 | architect | 订正架构 §7/§2 |

## 部署前人类阻塞项

1. **Lotmi 后台把服务器出口 IP `<SERVER_IP>/32` 加入 API 密钥白名单**（H4/P2）——阻塞全部读接口与预检。
2. **正式部署需用户单独确认**：`server/deploy/install.sh` 需 root；本次审查未执行任何部署、SSH 或脚本。
3. **真实写授权范围 1–10 件**：代码侧无件数上限（`publisher.process_pending` 处理全部待处理草稿），需人工把关或加配置上限。
4. 人工生成 `/etc/lotmi/htpasswd`（`htpasswd -B` 强随机口令）与 `/etc/lotmi/lotmi.env`（`LOTMI_CLIENT_ID`/`LOTMI_API_KEY`/`LOTMI_PUBLIC_BASE_URL`=公网地址/`PUBLISH_MODE=dry_run`）；脚本不生成、不校验值。
5. 先确认 nginx 落点（P7：`nginx -T`；宝塔为 `/www/server/panel/vhost/nginx/`，`install.sh` 默认 `/etc/nginx/conf.d`，可用 `NGINX_CONF_DIR` 覆盖），并确认 `limit_req_zone` 所在文件被 include 进 `http{}`。
6. 跑 P6 部署前后对比留证（`ss -tlnp`、`systemctl --failed`、wantong.shop / staging.wantong.shop / `http://<SERVER_IP>/` 状态码）。
7. 跑 P8 口令三态（未授权 401 / 授权 200 / `/uploads/` 免认证 200 + 限流生效）。
8. 磁盘仅剩 11G：跑 P4 估算并定清理策略（当前代码无清理逻辑）。
9. 建议尽快为 8090 上 HTTPS（H18，用户已接受明文风险）。
10. 服务器 Python 3.11.2 上重跑 `pytest server/tests`（需先手工拷测试并装 pytest，见 L3）。
11. 先以 `dry_run` 跑通真草稿确认 `write_calls=0`，再切 `real` 单件试跑（记录 H2/H3/H11 结论）。

## 下一步

- [ ] 结论 REJECT：退回 engineer 返工（H1 + M1–M5），`retry_count` 由 1 增至 2（已达自动返工上限 2 轮，若本轮返工后仍需再返工则升级人类决策）
- [ ] 返工后由 execution_reviewer 复审（重点：H1 触发点、M1 崩溃窗口、M5 报告如实性）
- [ ] 部署前阻塞项由人类逐条处理，未完成前不得声称可发布（架构 §1 末句）
