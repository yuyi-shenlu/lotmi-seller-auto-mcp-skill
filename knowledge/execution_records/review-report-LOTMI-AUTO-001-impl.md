# 实现阶段独立审查报告 LOTMI-AUTO-001（IMPLEMENTATION_REVIEW）

- **review_report_id**: REVIEW-LOTMI-AUTO-001-IMPL-v1
- **task_id**: LOTMI-AUTO-001
- **review_stage**: IMPLEMENTATION_REVIEW（实现审查，审查对象是代码，非架构文档）
- **reviewed_artifact**: `C:/Users/admin/Lotmi/lotmi-auto/`（83 文件，已排除 .venv/.pytest_cache 等缓存）
- **verdict**: **PASS**（无 CRITICAL/HIGH；附 4 项非阻塞改进项）
- **审查日期**: 2026-12-12 GMT+8
- **审查 Agent 标识**: reviewer-impl（执行审查 Agent / 独立验收者，ai-team-workflow v2.1）
- **审查依据**: `review-checklist-LOTMI-AUTO-001-implementation.md`；架构 `architecture-LOTMI-AUTO-001-v2.1.md` §6/§9/§10/§12；v1 架构审查报告三个 HIGH（F-01/F-02/F-03）
- **独立性声明**: 全部结论以本人实际运行的 pytest、实际启动服务后的 curl、排除 .venv 的全仓 grep、逐文件源码/测试阅读取证；未采信工程师自述；未修改任何被审代码。

## 核验结论摘要

以批判视角逐条核验后，三个架构打回根因（404 双语义、确认闸门三态原子消费、适配器三态）均在代码中真实落地且测试断言有效；密钥无明文、写端点确实禁写、日志脱敏生效。本人亲自跑测试得到 **31 passed**（与工程师自述数字一致），亲自启动 uvicorn 并 curl 三处只读端点 + 写端点均得预期响应。**未发现 CRITICAL/HIGH 缺陷**。发现 1 项 MEDIUM 观察（阶段 5 前置）与 3 项 LOW 改进项，均不阻塞交付。结论：**可交付用户本地运行（Mock 模式）**，阶段 4 真实联调及阶段 0 人工事项仍未完成。

---

## A 组 一票否决项（CRITICAL/HIGH）逐项证据

### A-C-1 密钥与写操作安全 —— PASS
- **密钥明文扫描**（实际命令：Python `os.walk` 排除 `.venv/.pytest_cache/__pycache__/.git`，正则匹配 UUID 形态并把值替换为 `***UUID***` 后打印）：全仓仅 **1 处** UUID 形态字面量，位于 `tests/unit/test_log_redaction.py:9`，为测试占位符 `12345678-1234-1234-1234-123456789abc`；业务代码/文档/配置无 UUID 明文。
- **`api-key.env` 存在性**（只查结构、不打印值）：位于 `C:/Users/admin/Lotmi/api-key.env`，2 行，字段名 `CLIENT_ID`（值长度 0）与 `API_KEY`（值长度 36）；未被代码读进日志/测试输出/文档。
- **默认 Mock 零真实调用**：`app/config.py:42` `api_provider: ApiProvider = ApiProvider.MOCK`；`app/factory.py:23` Mock 分支返回 `MockAdapter`；`app/api/adapters/mock.py:119` 全部方法用 fixture、不触网、不写库。未运行任何真实探针。
- **写接口禁写**：`app/api/adapters/ozon_compat.py:54,59` 的 `create_product`/`ship_order` 抛 `E_DRY_RUN`；`app/api/base.py:159` 对 `operation == "write"` 抛 `E_DRY_RUN`；实测 `POST /api/changes/commit` 返回 `{"ok":false,"error":{"code":"E_DRY_RUN",...}}`（见 C 组 curl）；MCP `commit_change`（`app/integrations/mcp/server.py:80`）与 Skill `lotmi_commit_change` 均声明阶段 5 前禁写。
- **日志脱敏**：`app/logging_utils.py:20 redact()` 对 header/UUID/Bearer/长 hex 统一替换为 `***`，`RedactionFilter`（:29）先格式化再整体脱敏；`tests/unit/test_log_redaction.py` 两个测试断言明文不残留。

### A-C-2 404 双语义（F-01 根因）—— PASS
- **源码**（`app/api/errors.py:127-150`）：404 + 非 JSON/`payload is None` → `E_ADAPTER_PATH`（:130）；404 + JSON `code==5` 且 message 含 `invalid api-key` → `E_AUTH`（:138）；404 + JSON 其他 → `E_NOT_FOUND`（:145）。`retryable=False`，`E_ADAPTER_PATH` 不在 `RETRYABLE_CODES`（:33-37）。
- **不重试**：`app/api/base.py:182` `if exc.code not in RETRYABLE_CODES: raise`，`E_ADAPTER_PATH` 直接抛出，无重试、无熔断计数（:180-185）。
- **不触发切换**：`app/api/base.py` 全文无适配器切换逻辑；`app/api/factory.py` 仅按静态配置 `API_PROVIDER` 选适配器。`app/api/adapters/ozon_compat.py:5` 与 `deploy/rollback_runbook.md:7` 明确 404 纯文本不得切换。
- **单测真实覆盖**：`tests/unit/test_errors.py:10/18/26` 三测试分别断言三种语义；`tests/unit/test_base_and_config.py:37` `test_404_plain_text_is_not_retried` 用桩适配器返回 404 纯文本，断言 `code==E_ADAPTER_PATH` 且 `adapter.calls==1`（确实未重试）。全部实测通过。

### A-C-3 确认闸门（F-03 根因）—— PASS
- **canonical 五字段确定性序列化**：`app/governance/confirmation.py:31-52`，`json.dumps(sort_keys=True, separators=(",", ":"), default=str)` 覆盖 `op/target/payload/actor/expires_at`；`tests/unit/test_canonical.py` 断言键序无关且逐字段变更均改变摘要。
- **独立 HMAC 密钥**：`confirmation.py:55-67` HMAC-SHA256，密钥来自 `CONFIRM_SIGNING_KEY`（`app/config.py:48,148`），非 Api-Key；Mock 模式用开发占位常量（:154），真实模式缺失即 fail-fast（:155）。
- **DB 只存哈希非明文 token**：`app/infra/db.py:12-25` `confirmation_records` 表存 `token_hash`（SHA256，`confirmation.py:70`）、`canonical_digest`、业务字段与状态，**无 confirm_token 明文列**；审计 `audit_logs`（:28-38）只存 `token_id=token_hash` 与摘要。工程师自称新增的 `canonical_payload` 列（:15）存的是 canonical JSON 文本（含 payload 业务内容），供 commit 重算摘要所用，**不是 token 明文**，不削弱"只存哈希"要求。
- **commit 校验顺序**（`confirmation.py:191-256`，逐行核对）：① 身份+二次凭据非空（:203）、提议人自批拒绝（:216）、verifier 校验（:219-221）；② 摘要逐字节比对 `hmac.compare_digest`（:236）；③+④ 未过期且 prepared 的单条原子 UPDATE `WHERE token_hash=? AND status='prepared' AND expires_at>?`，以 `cursor.rowcount != 1` 判 `E_CONFIRM_CONSUMED`（:242-256）。顺序与架构 §6.2 完全一致。
- **原子消费真实性**：`app/infra/db.py:46-49` `sqlite3.connect(timeout=10, isolation_level=None)` + `PRAGMA busy_timeout=10000`，默认 rollback journal；消费用 `BEGIN IMMEDIATE` 行锁事务（:241）。关于工程师自称"rollback journal + busy_timeout 而非 WAL"：架构未强制 WAL；原子性由单条 UPDATE 的事务与 rowcount 保证，不依赖 journal 模式；`test_2_concurrent` 实测两独立 SQLite 连接并发仅 1 成功，未削弱语义、未引入并发漏洞。
- **四类专项测试 + 附加测试真实存在且断言有效**（`tests/unit/test_confirmation_gate.py` 全文逐读）：`test_1_replay`（:50，二次 commit 断言 `E_CONFIRM_CONSUMED`）、`test_2_concurrent_cross_connection_only_one_succeeds`（:60，独立 gate/独立连接 + `Barrier(2)`，断言 1 success + 1 `E_CONFIRM_CONSUMED`）、`test_3_expired`（:85，TTL=-1 推进时钟断言 `E_CONFIRM_CONSUMED`）、`test_4_payload_and_op_tamper`（:96，篡改 payload/op 断言 `E_VALIDATION`，且篡改失败不消费 token）；另 `test_missing_*`（:119）、`test_proposer_self_approval`（:131）、`test_bad_second_credential`（:139）、`test_audit_binds_both_actors`（:147，断言 who 含双方 + token_id=hash + what 含摘要）。非空壳，全部实测通过。

### A-F-02 适配器三态与回滚目标 —— PASS
- 三态切换：`app/api/factory.py:21-30` 按 `mock/ozon_compat/lotmi_native` 返回不同实现；业务域（`CatalogService`/`OrderService`/`DashboardService`）构造只接收 `SellerApiClient` 抽象（`app/api/client.py`），切换不改领域代码。
- `LotmiNativeAdapter`（`app/api/adapters/lotmi_native.py`）全部 6 方法抛 `E_ADAPTER_UNSUPPORTED`，常量 `_NOT_IMPLEMENTED`（:14）明确"阶段 4.5 交付项，不得作为回滚目标"；README 与 runbook 同步声明。

---

## B 组 架构一致性（HIGH/MEDIUM）逐项证据

| 核验点 | 结论 | 证据（实际读取的文件/行） |
| --- | --- | --- |
| 文件树与 §9 对齐、四大域边界、service 占位 | PASS | `app/` 下 config/main/api/domains/agent/governance/integrations/web/infra 齐备；`app/domains/service/placeholder.py` 为客服域占位，调用抛 `E_ADAPTER_UNSUPPORTED`；`deploy/lkg/{mock,ozon_compat}/` 占位 README（阶段 4 冻结后才填实际产物，合理） |
| endpoint 全 POST + `{}` + 路径配置化 | PASS | `app/api/endpoint_contract.py:29-63` 6 端点全 `POST`，:82-85 `default_body` 空返回 `{}`；路径由 `Settings`（`config.py:53-63`）注入；`tests/unit/test_endpoint_contract.py:9` 全 POST + `{}` 断言通过 |
| seller info 双候选配置化 | PASS | `config.py:158-163 seller_info_paths` + `use_seller_info_fallback`；`endpoint_contract.py:71-77 candidates()`；`test_endpoint_contract.py:25` 覆盖 |
| 分页 `{items,cursor,has_more}`、DTO 规范化 | PASS | `app/domains/common.py:18-21 Page`；`mock.py:104-116 _paginate`；`common.py:35-60 to_utc_iso/normalize_status`；`catalog/dto.py:11-18,38-56` 金额 `Money(currency)` + 状态枚举映射；`order/dto.py:11` 同理 |
| 限流 Token-Bucket 按 endpoint、退避仅 retryable、429 Retry-After、熔断 | PASS | `base.py:30-59 TokenBucket`（key=spec.path，:161）、:100-112 指数退避+抖动、:115-122 解析 Retry-After、:62-98 熔断；仅 `RETRYABLE_CODES` 重试（:182）；`test_rate_limit.py`/`test_backoff.py` 通过 |
| 错误信封一致 | PASS（附 LOW-1） | `errors.py:61-68 ok_envelope/error_envelope` 结构 `{ok,data?,error?,request_id}`；REST/MCP 均用之；但 `main.py:66,72` 错误时 HTTP 状态码固定 200（见 findings LOW-1） |
| MCP 只读 6 工具、不直连、不持密钥 | PASS | `mcp/server.py:41-84` 4 只读工具经 `dashboard` 服务；`prepare_change` 用 gate.prepare（dry-run）；`commit_change` 直接抛 `E_DRY_RUN`；全文无 API 客户端/密钥引用；`tests/integration/test_mcp.py` 断言 6 工具注册 |
| Skill 每工具一个 SKILL.md、经统一接口、无旁路 | PASS | `app/integrations/skill/` 下 6 个工具目录各含 SKILL.md；`lotmi_commit_change` 声明经 `POST /api/changes/commit`、`get_dashboard` 经 `GET /api/dashboard`；均为占位/契约，无直连密钥 |
| Web 看板显著标注 Mock + 四类内容 | PASS | `app/web/index.html:6` 标题含"Mock 演示"，:38 banner"演示数据 / Mock（非真实店铺数据…）"，:127-128 动态 banner；实测 curl `/` 命中该标注；页面含店铺概览/商品列表/订单列表/指标 |
| `.env.example` 仅占位、`.gitignore` 覆盖密钥 | PASS | `.env.example:4-6` 用 `<正整数>`/`<UUID 格式占位>` 等；`.gitignore:2-5,15-17` 含 `api-key.env`/`.env`/`venv`，且 `!.env.example` 白名单 |

---

## C 组 质量验收（MEDIUM/LOW）逐项证据

- **pytest 真实通过数**：实际命令 `cd C:/Users/admin/Lotmi/lotmi-auto && .venv/Scripts/python.exe -m pytest -q` → `............................... [100%]`，**31 passed**（仅 1 条 Starlette/httpx 弃用告警，无失败）。工程师自称"31 passed"经本人复跑，数字与结果一致。
- **单元测试覆盖**：`tests/unit/` 含 test_errors / test_rate_limit / test_backoff / test_log_redaction / test_endpoint_contract / test_canonical / test_confirmation_gate / test_base_and_config，覆盖错误码/限流/退避/脱敏/endpoint 映射/canonical 摘要/闸门，全部通过。
- **集成测试端到端**：`tests/integration/test_dashboard.py:9` 断言 `data_mode=="mock"`、seller/2 仓库/各 5 商品订单、分页 has_more、指标聚合一致；`test_rest.py`/`test_mcp.py` 覆盖只读可达、写禁写、MCP 注册。全部通过。
- **本地启动三项 curl + 写端点**（实际命令：启动 `uvicorn app.main:app --host 127.0.0.1 --port 8123`，curl 后 TaskStop 停服并复验端口已关闭）：
  - `GET /api/health` → HTTP 200，`{"ok":true,"data":{"status":"ok","data_mode":"mock"},...}`
  - `GET /api/dashboard?limit=3` → HTTP 200，`ok:true`，含 seller/2 仓库/3 商品（cursor:"3", has_more:true）/订单/指标
  - `GET /` → HTTP 200，HTML 含"Mock 演示""演示数据 / Mock"
  - `POST /api/changes/commit`（body 三字段）→ `{"ok":false,"error":{"code":"E_DRY_RUN","retryable":false,...}}`，禁写确认
  - 停服后 `curl` 端口返回 `000`，无后台进程残留。
- **README 完整**：含本地运行命令、Mock/真实/Ozon 兼容/Lotmi 原生切换、安全须知。
- **依赖安装**：当前 `.venv` 依赖齐全，pytest/uvicorn/mcp 均正常运行，无网络失败现象（未重新 `pip install`，记为环境已就绪，见 MEDIUM-1 关于 coverage 工具缺失）。
- **覆盖率 ≥80%**：**unverified**——pytest-cov 未安装（`pytest --cov` 报 `unrecognized arguments`）。清单措辞为"如有 coverage 工具"，故不构成阻塞；建议补装出报告。

---

## findings

### F-I-01 [MEDIUM] 阶段 5 启用真实写前须确保 commit 执行体绑定 canonical_payload
- **responsible_agent**: engineer（阶段 5 承接人）
- **evidence**: `confirmation.py:223-237` 的"逐字节摘要比对"在调用方不传 `op/target/payload` 时用 DB 存储的 `canonical_payload` 重算（:224-227），此时比对必然匹配；真实 REST `CommitRequest`（`routes.py:22-25`）不含这三个参数。
- **impact**: 阶段 1-3 写端点恒返回 `E_DRY_RUN`，当前无真实写、不构成漏洞；但阶段 5 一旦执行真实写，必须以 `canonical_payload` 中绑定的原始 `op/target/payload` 为执行入参，否则存在"确认一份 payload、执行另一份"的错位风险。
- **retest_criteria**: 阶段 5 真实写上线时，commit 执行体实际参数须逐字节等于 `canonical_payload` 解析值，并有一条"传入不同 payload 被拒"的集成测试（现有 `test_4` 单测已覆盖闸门侧，需在写执行链路再验一次）。

### F-I-02 [LOW] 错误响应 HTTP 状态码恒为 200
- **responsible_agent**: engineer
- **evidence**: `app/main.py:63-72` 的 `AppError`/`RequestValidationError` handler 均 `status_code=200`，错误靠信封内 `ok:false` 区分；curl 写端点返回 HTTP 200 + `error.code=E_DRY_RUN`。
- **impact**: 统一信封一致，但 REST 语义不够规范，监控/网关按 HTTP 状态码判故障时可能漏报。
- **retest_criteria**: 后续版本按错误码映射合理 HTTP 状态（4xx/5xx），或在 README/OpenAPI 明确"所有业务响应用 HTTP 200 + 信封 ok 区分"的约定并沿用。

### F-I-03 [LOW] 覆盖率工具缺失，≥80% 门槛未实测
- **responsible_agent**: engineer
- **evidence**: 实际执行 `pytest --cov=app` 报 `unrecognized arguments: --cov`；`pyproject.toml` dev 依赖无 `pytest-cov`。
- **impact**: "核心模块覆盖率 ≥80%"无法量化验证；清单措辞留有余地（"如有 coverage 工具"），非阻塞。
- **retest_criteria**: 将 `pytest-cov` 加入 dev 依赖，产出 `coverage report -m` 且核心模块（errors/confirmation/base/config/factory）≥80%。

### F-I-04 [LOW] canonical_payload 为架构字段清单外的 schema 扩展（记录项，非缺陷）
- **responsible_agent**: engineer（记录）
- **evidence**: 架构 §6.2 字段清单未列 `canonical_payload`，`db.py:15` 实增该列存 canonical JSON 文本。
- **impact**: 用途正当（commit 重算摘要所需），不含 token 明文，不影响原子消费；仅与架构字段清单不完全一致。
- **retest_criteria**: 在架构 §6.2 或 README 注明该扩展列及其用途，避免后续审查误解为"存了明文凭据"。

---

## required_changes

阻塞交付项：**无**（verdict=PASS，可交付用户本地 Mock 运行）。

非阻塞改进项（按优先级）：
1. 阶段 5 真实写上线前落实 F-I-01：commit 执行参数绑定 `canonical_payload`，补写链路集成测试。
2. 补 `pytest-cov` 并出覆盖率报告（F-I-03）。
3. 明确或修正错误 HTTP 状态码约定（F-I-02）。
4. 文档化 `canonical_payload` 扩展列（F-I-04）。

## 仍待人工事项（非本次实现审查范围，承接架构 §10 阶段 0）
- 批准 MVP=①只读数据看板；补充有效 Client-Id（当前 `api-key.env` 的 `CLIENT_ID` 值为空）。
- 阶段 4 真实联调前执行 H1/H2/H3 探针并确认 404 归因；未通过前不得切 `OzonCompatAdapter`。
- 确认阶段 4.5 `LotmiNativeAdapter` 交付计划（关停前必须完成）。
- 确认 MCP 协议版本（2025-11-25 vs 2026-07-28）与 `confirm_actor` 身份/二次凭据体系；真实写启用需阶段 5 单独立项 + 人工批准。

## 独立性核验声明
- 全程未修改 `C:/Users/admin/Lotmi/lotmi-auto/` 下任何源码/测试/配置文档；仅写本报告文件。
- `api-key.env` 仅确认存在与字段名，未读取/输出任何值。
- 网络/连接：本地 curl 一次即成功，无重试；未做任何真实 Seller API 请求。
