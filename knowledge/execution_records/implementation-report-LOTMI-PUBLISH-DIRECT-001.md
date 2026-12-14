# 实现报告：LOTMI-PUBLISH-DIRECT-001

> 模板来源：`.qoder-cn/skills/ai-team-workflow/templates/implementation-report.md`

---

## 元信息

- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **architecture_baseline_version**: **v1.2.1**（`knowledge/requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`，唯一实现依据；v1.2.1 = v1.2 基线 + 审查驱动补丁：明确 ingest 由 publisher 循环驱动、门禁 B 枚举订正、swagger 体积订正）
- **implementation_report_id**: IMPL-20261212-001（**第 2 轮返工修订**）
- **author**: engineer Agent
- **created_at**: 2026-12-12T16:01:34+08:00
- **updated_at**: 2026-12-12（**第 2 轮返工**：依据 `RR-LOTMI-PUBLISH-DIRECT-001-impl-01` 修 H1 / M1–M5 / L4）

## 变更摘要

按已批准基线在 `C:\Users\admin\Lotmi\server\` 从零实现「服务器侧草稿箱 + 在线确认前端 + 直连 Lotmi 写接口发布」全链路：SQLite WAL 存储、双 Header 客户端（错误全量保真）、类目/属性选项缓存、官方 `v3ImportProductsRequestItem` payload 构建、发布前预检、发布 worker（成功/失败/异常三路径必写 DONE）、inbox 摄入、FastAPI（仅 127.0.0.1）与 nginx/systemd 部署件；默认 `PUBLISH_MODE=dry_run`，零真实写请求。本地 `lotmi-auto/` 未做任何修改。

**第 1 轮返工（PM 核验后定向修复）**：`server/app/payload.py` 的 `build_attributes` / `build_import_item` 原先只输出 `draft["attrs"]` 里的属性，`desc_ru` 虽已落库却从未进入提交 payload。现按平台事实「商品描述走 attribute id=4191」补齐：`desc_ru` 去空白后非空、且 `attrs` 中**未显式**提供 4191 时自动追加；`attrs` 已显式含 4191 时以 attrs 为准；`desc_ru` 为空/空白时不追加。`build_import_item` 其余行为未动。

**第 2 轮返工（独立执行审查 REJECT 后）**：修 H1（ingest 无运行时触发）、M1（崩溃窗口重复提交）、M2（SUBMITTED 无恢复路径）、M3（回环基址预检自洽通过）、M4（保存清空未渲染属性）、M5（报告不如实）、L4（推送端引号与 rename 顺序）。逐条见下节。`payload.py` 的官方 schema 行为本轮**未动**。

---

## 第 2 轮返工（依据 `RR-LOTMI-PUBLISH-DIRECT-001-impl-01`）

### H1（HIGH）— ingest 无任何运行时触发点 → **已修**

- **缺口**：`scan_inbox` 全仓只有测试调用；`main.py` 无 startup/lifespan；`run_forever` 只调 `process_pending`；`server/deploy/` 只有两个单元；`ingest.py` 无 `__main__`。scp 到 inbox 的草稿永不进库。
- **修法（严格照架构 v1.2.1 §4/§6/§9 Step 3，未自创第三种）**：
  - `server/app/publisher.py` 新增 `scan_inbox()` + `run_once()`；`run_forever()` 每轮改为 `run_once()`，即**先 `scan_inbox` 再 `process_pending`**。`scan_inbox()` 整体异常被捕获并记日志，**不退出循环**。
  - `server/app/ingest.py`：`scan_inbox` 的单文件异常从 `(IngestError, ImageConflictError, ValueError)` 放宽为 `Exception`，并新增 `_move_quietly` / `_log_quietly`——坏草稿留痕（`failed/` + `ingest_log`）后**继续处理后续文件**。
  - `server/app/ingest.py` 新增 `main()` + `if __name__ == "__main__":`，手动补扫入口 `python -m server.app.ingest`（部署目录内 `python -m app.ingest`）。
  - **未新增第三个 systemd 单元 / timer / cron**；`server/deploy/` 仍是 `lotmi-api.service` + `lotmi-publisher.service` 两个单元。
- **证据（新增用例）**：
  - `test_run_once_scans_inbox_then_publishes`：往 tmp inbox 写真实草稿 + 图片 → 调 `Publisher.run_once()` → 断言草稿与图片**真的进库**（不是只测 `scan_inbox` 本身）。
  - `test_run_forever_scans_inbox`：把 `publisher.time.sleep` 打成抛哨兵 → 跑 `run_forever()` 一轮 → 断言草稿已入库（证明常驻循环本身会调 ingest）。
  - `test_run_once_survives_inbox_failure`：`ingest.scan_inbox` 抛错 → 循环不退出，本轮发布照常处理。
  - `test_bad_file_does_not_stop_scan` / `test_unexpected_exception_in_one_file_does_not_stop_scan`：坏文件在前、好文件在后 → 好文件仍成功入库。
  - `test_manual_scan_entry_point_runs`：真实子进程跑 `python -m server.app.ingest`，exit 0 且文件移入 `done/`。

### M1（MEDIUM）— 「已发写请求但未写 DONE」崩溃窗口会重复提交 → **已修**

- **修法**：
  - `publisher._run` 在 `client.import_products(...)` **之前**先 `update_run(state="submitting")` 落**写意图**；拿到 `task_id` 后立刻 `update_run(state="submitted", task_id=...)` 落盘。
  - `process_draft` 开头用 `store.latest_run_in_states(draft_id, ("submitting","submitted"))` 检查：命中即**绝不自动重发写请求**——有 `task_id` 只走 `_resume_poll`（续轮询），无 `task_id` 走 `_mark_unknown`（转「结果未知，需人工复核」，状态置 SUBMITTED、写 DONE、页面可见）。
  - 写路径的 `LotmiTransportError` 与「响应无 `result.task_id`」两种「可能已发出」情形，同样转 unknown，不再放回可重发状态。
  - `_finish` / `_mark_unknown` 改为**先写 DONE 标记再更新运行记录**，且 `process_pending` 增加 `store.list_drafts_with_open_runs(OPEN_STATES)` **崩溃恢复扫描**（与 `publish_request` 是否 DONE 无关），把「DONE 已落盘但运行记录未收口」这一步之间的崩溃也接住。
- **证据**：`test_crash_after_write_sent_is_never_resent`（`import_products` 抛 `BaseException` 模拟进程被杀 → 新 Publisher 复跑：`write_calls == 0`、`/v3/product/import` 不在调用列表、state=unknown、再下一轮为空）、`test_crash_during_poll_resumes_without_resend`（task_id 已落盘 → 只续轮询到 imported、零写）、`test_write_without_task_id_marks_unknown`、`test_open_run_is_swept_even_when_request_already_marked_done`、`test_open_intent_without_task_id_is_swept_to_unknown`。

### M2（MEDIUM）— 轮询超时后卡死 SUBMITTED，无恢复路径 → **已修**

- **修法（不碰数据库，全部走 API/页面）**：
  - `POST /api/v1/drafts/{id}/requery`：用 `store.latest_run_with_task_id` 取已持久化 task_id，**只轮询 `/v1/product/import/info`，绝不重发写请求**；无 task_id 返回 400。
  - `POST /api/v1/drafts/{id}/recover`（body `{"reason": "..."}`）：无 task_id 的结果未知草稿，人工显式确认后重新走发布；理由必填、写入 `publish_runs`（state=`manual_recovery`、`error_details.actor="human"`）**可审计**；已有 task_id 时拒绝（要求改用 requery）。
  - 前端 `static/index.html`：SUBMITTED 卡片新增「重新查询结果」「人工确认重新发布」两个按钮（按 `publish_run.task_id` 有无自动禁用其一），重新发布用 `window.prompt` 强制填理由。
- **证据**：`test_requery_only_polls_and_never_resends`、`test_requery_without_task_id_is_rejected`、`test_recover_requires_reason_and_writes_audit`（含「人工确认后才允许重发一次写请求」）、`test_recover_refused_when_task_id_exists`；API 层 `test_requery_without_task_id_returns_400` / `test_requery_polls_and_never_resends` / `test_recover_requires_reason` / `test_recover_writes_audit_and_requeues` / `test_recover_refused_when_task_id_exists`。

### M3（MEDIUM）— `LOTMI_PUBLIC_BASE_URL` 默认回环地址让预检自洽通过 → **已修**

- **修法**：
  - `preflight.py` 新增 `is_non_public_host()`（`ipaddress` 判定 loopback / private / link-local / reserved / unspecified；`localhost` / `*.localhost`；域名不解析 DNS）与 `_check_public_image_hosts()`；`run_preflight` 新增 `publish_mode` 入参——**`real` 模式阻塞（`image_base_not_public`），`dry_run`/未传只告警**。
  - `publisher._run` 把 `self.settings.publish_mode` 传给 `run_preflight`。
  - `server/deploy/install.sh` 在建目录之前用内联 `python3` 读取 `/etc/lotmi/lotmi.env` 的 `LOTMI_PUBLIC_BASE_URL` 做同样的判定；**只校验、不打印值**（错误信息只说「指向回环/非公网地址」），不通过即中止部署。
- **证据**：`test_non_public_base_blocks_in_real_mode`（参数化 6 个地址：127.0.0.1 / localhost / 10.x / 172.16.x / 192.168.x / ::1）、`test_non_public_base_only_warns_in_dry_run`、`test_public_base_passes_in_real_mode`、`test_is_non_public_host_classification`；publisher 层 `test_real_mode_blocks_loopback_public_base_url`（real 模式 + 回环图 → `preflight_blocked` + `write_calls == 0`）与 `test_dry_run_only_warns_about_loopback_base_url`。

### M4（MEDIUM）— 前端保存会清空未渲染的非必填属性 → **已修**

- **修法（后端合并为主，前端补齐空值提交）**：
  - `main.update_draft`：收到 `attrs` 时改为**与原 attrs 合并**（`merged = dict(旧); merged.update(normalize_attrs(提交))`），显式提交的键覆盖、未提交的键保留——ingest 带入但前端未渲染的可选属性（含 4191）不再丢失。
  - `static/index.html` 的 `collectAttrs` 改为**空值也提交**（原来 `if (!raw) return;` 会跳过），使「清空一个已渲染属性」仍然生效；未渲染属性不在 DOM 中，本来就不会被提交。
- **证据**：`test_update_merges_attrs_and_keeps_unrendered_optional`（ingest 带入 4191 → 只提交 9163 → 4191 与其他属性均保留）、`test_update_can_clear_a_rendered_attr`。

### M5（MEDIUM）— 实现报告不如实 → **已修**

- 本节即为缺口与修复方式的补录；`known_issues` / `remaining_work` / `deviations` 已与代码逐条对齐（见下）。
- **L3 措辞订正**（未改 `install.sh` 的部署内容）：`install.sh` 只拷 `app` 与 `requirements.txt`，`server/requirements.txt` 不含 pytest——**在服务器上重跑 `pytest server/tests` 需要人工把 `server/tests/` 与 `server/pytest.ini` 拷到 `/srv/lotmi/` 并在 venv 里另装 pytest**。原 known_issue #5 的「部署时在服务器 venv 内重跑」措辞已改为明示这一前置条件。
- **I5 演练记录已重跑更新**（不是标注为旧结果）：本轮重新执行 dry-run 端到端演练（零真实 HTTP，`httpx.MockTransport`），结果见「测试执行记录」——`attributes` 由返工前的 4 条变为 **5 条**（含 4191），item 字段 15 个（14 必填 + `currency_code`），无顶层 `brand`、无 `barcode`，`read_calls=6`、`write_calls=0`。

### L4（LOW）— 推送端远端路径未加引号 + rename 顺序非原子 → **已修**

- `client/push_draft.py`：scp 目标改为 `f"{remote_base}:{shlex.quote(remote_tmp)}"`（远端路径交给远端 shell 解释，含空格必须加引号）；上传与 rename 顺序改为**先图片、最后草稿 JSON**，保证 ingest（只扫 `*.draft.json`）只会看到完整的一套。
- **证据**：新增 `server/tests/test_push_draft.py`：`test_remote_paths_are_quoted_and_draft_renamed_last`（含空格远端目录被引号包住 + `mv` 命令中草稿 JSON 排最后）、`test_upload_order_puts_draft_json_last`。

### 本轮明确**未**修的项

| # | 原因 |
|---|------|
| L5（`/healthz` 每次请求都打上游） | 任务明确列为「记为已知问题，不改」；已写入 `known_issues` |
| 真实写件数上限 | 属安全敏感改动，**等用户决定**；本轮未加任何配置上限或新闸门 |
| L1 / L2（架构门禁 B 枚举、swagger 体积） | 属架构文档产物，已由 PM 在 v1.2.1 订正，工程师不改架构 |

---

## 改动文件清单

| 文件 | 类型 | 改动说明 |
|------|------|----------|
| `server/__init__.py` | 新增 | 包标记 |
| `server/app/__init__.py` | 新增 | 包标记 |
| `server/app/config.py` | 新增 | `Settings` 冻结数据类 + `from_env()`；`PUBLISH_MODE` 默认 `dry_run`，仅字面量 `real` 开写，非法值抛 `ConfigurationError` |
| `server/app/store.py` | 新增（**第 2 轮补充**） | SQLite WAL 存储；基线 §5.3 五张表；`images.sha256` 唯一，跨草稿冲突抛 `ImageConflictError`。**第 2 轮新增**：`latest_run_in_states()`（崩溃窗口判定）、`latest_run_with_task_id()`（重新查询/禁止重发判据）、`list_drafts_with_open_runs()`（崩溃恢复扫描） |
| `server/app/lotmi_client.py` | 新增 | `Client-Id`+`Api-Key` 双 Header；令牌桶限流；429 按 `Item-Retry-After` 退避；**读可重试、写只发一次**；`LotmiApiError` 保留 `rpcStatus{code,message,details}` 与原始文本 |
| `server/app/options.py` | 新增 | 类目树扁平化、类目属性（含 `is_required`）、属性字典值、历史商品类目/属性取值；TTL：类目/属性 24h、历史 1h |
| `server/app/payload.py` | 新增（第 1 轮返工修订，**本轮未动**） | 官方 14 必填字段；`attributes` 恒输出；无顶层 `brand`；`currency_code` 由预检注入；`price`/`vat` 字符串；尺寸重量正整数；`name`≤255；`images` 1–30 条公网 URL；无 `barcode`；`desc_ru` 非空且 attrs 未显式给 4191 时自动追加 attribute 4191 |
| `server/app/preflight.py` | 新增（**第 2 轮补充**） | 类目存在/未停用、必填属性齐全、币种与账号一致、图片无认证 GET 可达、配额余量、名称长度、尺寸重量>0、`/v1/roles` 密钥过期。**第 2 轮新增**：`is_non_public_host()` + `_check_public_image_hosts()` + `run_preflight(publish_mode=...)`——real 模式阻塞回环/私有图片基址，dry_run 只告警 |
| `server/app/publisher.py` | 新增（**第 2 轮大改**） | 取待处理 → 预检 → `POST /v3/product/import` → 轮询 `/v1/product/import/info` → 回写；错误码优先取 `errors[].code`；三路径必写 `DONE`；dry_run 打印将发 body 且不发写。**第 2 轮**：① `scan_inbox()` / `run_once()`（H1 运行时触发，`run_forever` 每轮先扫 inbox）；② 写前落 `submitting` 写意图、拿 task_id 立即落盘、`process_draft` 命中未收口运行即拒绝自动重发（`_resume_poll` / `_mark_unknown`）（M1）；③ `requery()` / `recover()` 人工恢复原语（M2）；④ `_finish` 先写 DONE + `process_pending` 崩溃恢复扫描（M1 加固）；⑤ 传 `publish_mode` 给预检（M3） |
| `server/app/ingest.py` | 新增（**第 2 轮补充**） | 扫 inbox、校验草稿 JSON、图片内容寻址入库并生成公网 URL、`offer_id` 幂等、失败留痕、只处理已 rename 文件（忽略 `.tmp`）。**第 2 轮**：单文件异常放宽到 `Exception` 且继续处理后续文件（`_move_quietly` / `_log_quietly`）；新增 `main()` + `__main__` 手动补扫入口 |
| `server/app/main.py` | 新增（**第 2 轮补充**） | FastAPI `create_app()` 工厂（无模块级 app）；基线 §5.2 端点；`/healthz`；静态前端；`main()` 仅监听 127.0.0.1:8000。**第 2 轮**：① `update_draft` 的 `attrs` 改为与原值**合并**（M4）；② 新增 `POST /api/v1/drafts/{id}/requery` 与 `POST /api/v1/drafts/{id}/recover`（M2） |
| `server/app/static/index.html` | 新增（**第 2 轮补充**） | 沿用前端基线交互语义；类目/类型下拉与联动必填属性下拉、发布按钮、卡片级红字提示。**第 2 轮**：① `collectAttrs` 空值也提交（配合后端合并，M4）；② SUBMITTED 卡片新增「重新查询结果」「人工确认重新发布」按钮与 `requeryDraft` / `recoverDraft`（M2） |
| `server/requirements.txt` | 新增 | fastapi / uvicorn / httpx / pydantic / python-multipart（**不含 pytest**） |
| `server/pytest.ini` | 新增 | `testpaths=tests`，`pythonpath=..`，`addopts=-q` |
| `server/tests/conftest.py` | 新增 | 零真实 HTTP：`httpx.MockTransport` 上游夹具、Recorder、默认上游响应 |
| `server/tests/test_payload.py` | 新增（第 1 轮返工补充） | payload 契约测试；desc_ru→4191 三组用例 |
| `server/tests/test_preflight.py` | 新增（**第 2 轮补充**） | 预检各项拦截测试；**第 2 轮新增** M3 的 9 条（6 参数化 + dry_run 告警 + 公网通过 + host 分类） |
| `server/tests/test_publisher.py` | 新增（**第 2 轮补充**） | 发布三路径、DONE 标记、429 退避、rpcStatus 保真、双 Header、task_id>0；**第 2 轮新增** H1（3 条）、M1（5 条）、M2（4 条）、M3（2 条）；`test_transport_error_writes_done` 改为 `test_transport_error_on_write_marks_unknown`（写路径传输失败现按「结果未知」处理） |
| `server/tests/test_ingest.py` | 新增（**第 2 轮补充**） | 摄入幂等、`.tmp` 忽略、失败留痕、图片冲突；**第 2 轮新增** 单文件异常不中断扫描（2 条）+ 手动补扫入口子进程实测（1 条） |
| `server/tests/test_api.py` | 新增（**第 2 轮补充**） | 端点契约；**第 2 轮新增** M4 合并（2 条）+ M2 恢复端点（5 条） |
| `server/tests/test_push_draft.py` | **第 2 轮新增** | 推送端远端路径引号 + 草稿 JSON 最后 rename（L4，2 条） |
| `server/deploy/lotmi-api.service` | 新增 | systemd：uvicorn `app.main:create_app --factory` 127.0.0.1:8000，User=www-data，EnvironmentFile=/etc/lotmi/lotmi.env |
| `server/deploy/lotmi-publisher.service` | 新增 | systemd：`python -m app.publisher`，同上（**仍是两个单元之一，未新增第三个**） |
| `server/deploy/nginx-lotmi.conf` | 新增 | 8090；`/uploads/` 无认证只读且正则限定图片扩展名；其余路径 Basic Auth + `limit_req`；反代 127.0.0.1:8000（本轮未改） |
| `server/deploy/install.sh` | 新增（**第 2 轮补充**） | root-only；缺 env/htpasswd 即中止；建目录、装 venv、`nginx -t` 门禁（失败回滚 conf）、启服务、自检 `/healthz`。**第 2 轮新增**：`LOTMI_PUBLIC_BASE_URL` 公网性校验（只校验、不打印值，不通过即中止）——**未改部署内容**（仍只拷 `app` 与 `requirements.txt`） |
| `server/deploy/rollback.sh` | 新增 | 停服务、移除 nginx conf、校验端口释放；`--purge` 才删数据（本轮未改） |
| `client/push_draft.py` | 新增（**第 2 轮补充**） | 本机推送端：仅 scp/ssh（`BatchMode=yes`，可指定 `-i`），不内嵌任何密码；`--dry-run` 只打印计划。**第 2 轮**：远端路径加引号；上传/rename 顺序改为先图片、最后草稿 JSON |

**是否落在批准文件范围内**：部分偏离（见「与批准架构的偏离」）。

---

## 测试执行记录

### 本轮（**第 2 轮返工后，亲自重跑**）

| 测试 | 命令 | 真实结果 | 退出码 |
|------|------|---------|--------|
| 服务器侧单元测试 | `cd C:/Users/admin/Lotmi && ./lotmi-auto/.venv/Scripts/python.exe -m pytest server/tests` | `130 passed, 1 warning in 16.48s` | **0** |
| 本地基线回归 | `cd C:/Users/admin/Lotmi/lotmi-auto && ./.venv/Scripts/python.exe -m pytest -q` | 全部通过（`-q` 与 `pyproject.toml` 的 `addopts="-q"` 叠加成 `-qq`，汇总行被吞；同目录另跑一次不带 `-q` 取数字：**`145 passed, 1 warning in 2.49s`**） | **0** |
| dry_run 端到端演练（**已重跑，替换 I5 的旧数字**） | 假草稿 → `Publisher.process_pending()`（`httpx.MockTransport`，零真实 HTTP） | **PASS，write_calls == 0**：`state=dry_run`；item 字段 **15 个**（14 必填 + `currency_code`）；`attributes` **5 条**（`31 / 4295 / 9163 / 10096 / 4191`，4191 为 `desc_ru`）；无顶层 `brand`、无 `barcode`；`currency_code=CNY`；`read_calls=6`、`write_calls=0`；上游仅 `/v1/seller/info`、`/v1/roles`、`/v4/product/info/limit`、`/v1/description-category/tree`、`/v1/description-category/attribute`；回写 `publish_request="DONE REQUESTED ..."`、草稿状态 `CONFIRMED` | 0 |
| 本地项目未改动核验 | `find lotmi-auto -type f -newermt "2026-12-12 15:45"`（排除 `.venv` / `.pytest_cache` / `*.pyc`） | **空**（`lotmi-auto/` 源码零改动） | — |

唯一告警为 starlette TestClient 的 httpx 弃用提示；全程零真实 HTTP、零 Lotmi 请求、未 SSH、未部署、未执行 `install.sh` / `rollback.sh`、未读取任何凭证文件。

### 历史记录（保留）

| 测试 | 命令/方式 | 结果 |
|------|----------|------|
| 服务器侧单元测试（第 1 轮返工后） | `pytest server/tests -q` | PASS（95/95），exit 0 |
| 服务器侧单元测试（首轮） | `pytest server/tests` | PASS（90/90），exit 0 |
| 本地基线回归（各轮） | `cd lotmi-auto && pytest` | PASS（145/145），exit 0 |
| 本地服务起服自检（首轮） | `python -m server.app.main` + `curl 127.0.0.1:8000` | PASS：`/healthz` 200；`/` 200；`/api/v1/drafts?status=DRAFT` → `[]`；netstat 确认仅 `127.0.0.1:8000 LISTENING` |
| 预检拦截反向验证（首轮） | 同上脚本首轮（静态根配错导致图片 404） | PASS（预期拦截）：`state=preflight_blocked`、`error_code=image_unreachable`，仍写 DONE，未发写请求 |

---

## 与批准架构的偏离

1. **新增 `server/app/config.py`**（不在基线 §8 文件清单内）：基线要求 `PUBLISH_MODE` 默认 `dry_run` 且只有显式 `real` 才写，但未指定承载该开关的文件；集中到一个冻结数据类，避免各模块各自读环境变量导致默认值漂移。
2. **`publish_runs.state` 增加取值**：基线列了 `preflight_blocked|submitted|imported|failed|error`；实现另有 `dry_run`（dry-run 也需留痕）、**`submitting`（M1 写意图标记）**、**`unknown`（M1 结果未知）**、**`manual_recovery`（M2 人工重新发布审计）**。均为基线未覆盖处的必要补齐，不改 §5.3 表结构。
3. **`drafts.attrs` 存为 `{attr_id: {"value","dictionary_value_id"}}`**：是基线 attrs 形状的超集，保留字典值 id 才能构造官方 `values[].dictionary_value_id`。
4. **`title_candidates` 存为 `[{"ru","zh"}]`**：兼容基线前端「候选标题」展示，同时保留中文对照。
5. **新增 `POST /api/v1/drafts/{id}/unconfirm`**：基线只列了 confirm，但「误点确认」必须能退回 DRAFT。
6. **第 2 轮新增 `POST /api/v1/drafts/{id}/requery` 与 `POST /api/v1/drafts/{id}/recover`**：基线 §5.2 未列这两个端点；它们是审查 M2「结果未知时必须有**不碰数据库**的人工恢复路径」的直接实现，且都**不发送任何写请求**（recover 只重新下达发布指令，实际写仍由 worker 走完整预检）。
7. **第 2 轮在 `install.sh` 增加 `LOTMI_PUBLIC_BASE_URL` 公网性校验**：属审查 M3 允许的「install.sh 或配置层加校验」，**只校验、不打印值**；未改部署内容（仍只拷 `app` 与 `requirements.txt`）。

以上均不改变 §3 暴露设计（nginx 8090、`/uploads/` 免认证只读、其余 Basic Auth + `limit_req`、应用仅监听 127.0.0.1）、§5 写契约与 §5.3 表结构。

---

## 已知未解决问题

| # | 问题 | 影响 | 处理计划 |
|---|------|------|----------|
| 1 | 历史商品选项不含属性取值：官方 `/v3/product/info/list` 响应无 `attributes` 字段 | 中：属性下拉只能取字典值，无法给出「本店历史用过什么」 | 已在 `options.history_products` 注释说明；如需历史取值，须上游提供含 attributes 的接口 |
| 2 | 属性字典值最多翻 3 页 × 2000 条 | 低：超大字典（如品牌）可能截断 | 预检只校验必填属性；若出现截断再调大上限 |
| 3 | `publish_request` 标记为秒级时间戳 | 低：同一秒内重复发起会得到相同标记 | 仅影响日志可读性，DONE 判定不受影响 |
| 4 | 服务器出口 IP 白名单未确认（任务卡 H4 阻塞项） | 高：部署后读接口可能全部 403 | 部署前由人工向 Lotmi 确认/加白 |
| 5 | 单元测试与演练均在本地完成，未在服务器 Python 3.11.2 上实跑 | 中：3.11 兼容性仅靠语法与依赖约束保证 | **注意（审查 L3 订正）**：`install.sh` 只拷 `app` 与 `requirements.txt`，`server/requirements.txt` **不含 pytest**——在服务器上重跑 `pytest server/tests` 需**人工**把 `server/tests/` 与 `server/pytest.ini` 拷到 `/srv/lotmi/`，并在 venv 里另装 pytest；本轮按要求**未改 `install.sh` 的部署内容** |
| 6 | **（审查 L5，本轮不改）** `/healthz` 每次请求都打上游 `/v1/seller/info` | 低：外部监控频繁探测会消耗只读配额 | 记为已知问题；后续可加短 TTL 缓存或降频 |
| 7 | **（待用户决定，本轮不改）** `process_pending` 无件数上限，而用户授权仅 1–10 件 | 高：若误点大量草稿的发布，会一次性全部提交 | **属安全敏感改动，等用户决定**是加配置上限还是纯人工把关；本轮**未加任何上限或新闸门** |
| 8 | 前端 681+ 行 JS 零自动化测试 | 中：类目/类型/属性联动与新增的「重新查询 / 人工确认重新发布」按钮仅经代码走查 | 本轮已用后端 pytest 覆盖 M2/M4 的服务端语义；前端交互仍需部署后人工验证 |
| 9 | M3 的域名基址只做字面量与 IP 段判定，**不做 DNS 解析** | 低：指向内网域名的公网 URL 不会被拦（但 `real` 模式下图片探活仍会实际 GET 一次） | 保持零外部依赖；P1 实测兜底 |
| 10 | 崩溃恢复扫描会把「DONE 已落盘但运行记录未收口」的草稿再收口一次 | 低：极窄窗口下可能把已成功的草稿显示成「结果未知」 | 宁可保守（绝不重发写请求）；人工可用「重新查询」/「人工确认重新发布」纠正 |

> 已修复（第 1 轮）：原「`desc_ru` 未发送给 Lotmi」——已在 `payload.build_attributes` 中按 attribute id=4191 输出商品描述。
> 已修复（第 2 轮）：H1 / M1 / M2 / M3 / M4 / M5 / L4，见「第 2 轮返工」章节。

---

## 剩余工作

- [ ] 待人工确认：服务器出口 IP 是否已在 Lotmi 侧加白（任务卡 H4）
- [ ] 待人工执行：`server/deploy/install.sh` 部署（需 root）；`/etc/lotmi/lotmi.env` 写入凭证与 `LOTMI_PUBLIC_BASE_URL`=**公网地址**（脚本会校验、拒绝回环/私有地址）、`PUBLISH_MODE=dry_run`
- [ ] 待人工执行：部署后先在服务器上以 `dry_run` 跑一次真草稿，确认 `/healthz` 的 `lotmi_reachable=true`、预检通过且 `write_calls=0`；**并确认 ingest 真的把 scp 到 inbox 的草稿入库（探针 P5）**
- [ ] 待人工决策：确认后才把 `PUBLISH_MODE` 改为 `real`，并首单小批量发布（P9）
- [ ] **待用户决定**：真实写件数上限（已知问题 7）——加配置上限还是纯人工把关
- [ ] 待产品确认：已知问题 1（历史属性取值）的处理方式
- [ ] 待人工执行：nginx Basic Auth 口令文件 `/etc/lotmi/htpasswd` 由人工生成（脚本不生成、不落仓库）
- [ ] 待人工执行：如需在服务器上重跑测试，按已知问题 5 手工拷 `server/tests/` + `server/pytest.ini` 并装 pytest
- [ ] 待人工验证：部署后页面「重新查询结果 / 人工确认重新发布」按钮的实际交互（前端无自动化测试）
- [ ] **独立执行审查复审**（`retry_count=2` 已达自动返工上限；若复审仍需返工则升级人类决策）
