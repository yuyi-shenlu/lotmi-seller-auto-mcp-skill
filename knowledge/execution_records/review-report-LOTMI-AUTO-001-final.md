# LOTMI-AUTO-001 最终实施审查报告

- report_id: `REVIEW-LOTMI-AUTO-001-FINAL-20261212`
- task_id: `LOTMI-AUTO-001`
- review_stage: `IMPLEMENTATION_REVIEW`
- verdict: **PASS**（A 组实现验收 PASS；B 组 F-SIGN 已在扩大授权下完整闭合，只读启动不再需要 CONFIRM_SIGNING_KEY；62 测试全绿）
- 日期: 2026-12-12
- 审查者: reviewer-final（独立取证，未采信工程师自述；未读取 `api-key.env` 值，未执行任何真实写操作）

---

## A 组：订单归一化修复验收（engineer-orderfix）

| 核验点 | 证据 | 结论 |
| --- | --- | --- |
| 顶层 `postings` 优先，回退 `result.postings` | `app/api/normalize.py:238-257`：先读 `payload["postings"]`，非 list 时回退 `_as_mapping(payload["result"])["postings"]`，并将 `root` 切换为 `result` 以同源取分页字段 | PASS |
| 顶层 `cursor` → `Page.cursor`、`has_next` → `has_more`、无 `total` 不臆造 | `app/api/normalize.py:258-272`：`cursor=first(root, "cursor","last_id") or None`；`total=_optional_int(root.get("total"))`（无字段即 None）；显式 `has_next` 优先映射 `has_more`，否则才按 cursor/total 推断 | PASS |
| `products`/`items` 明细、买家掩码、时间兜底 | `app/api/normalize.py:201-235`：兼容 `products` 与 `items`，`buyer="***"`，`in_process_at` 兜底 `created_at` | PASS |
| Mock 透传不变、纯函数 | `tests/unit/test_real_normalize.py:216-226`（Mock 三结构原样透传）、`:290-315`（真实样本输入未修改）、`:240-253`（卖家 Mock 透传）；`app/api/normalize.py:247-256` 非真实结构 `return dict(payload)` | PASS |
| 适配层接入与业务 DTO 校验 | `app/api/base.py:266-288` 调 `normalize_order_page`；`tests/unit/test_real_normalize.py:378-390` 验证 `Page[OrderDTO]`、`status=delivering`、`total is None`、`has_more=True` | PASS |
| 文档同步 | `README.md:53` 已写明顶层 `postings`/`cursor`/`has_next`、无 `result`/`total`，顶层优先且兼容 `result.postings` | PASS |
| 安全机制未被回退 | dry-run/写禁写 `app/api/base.py:176-177`、`app/api/adapters/ozon_compat.py:57-64`、`app/api/routes.py:124-128`；HMAC/审计/原子消费 `app/governance/confirmation.py:141,159-174,236-269`；404 双语义与 E_AUTH 文本 `app/api/errors.py:4-5,23-26,47-48,135-137,167-178,226`；限流/退避/熔断 `app/api/base.py:36-119,141-239`；日志脱敏 `tests/unit/test_log_redaction.py`；确认闸门 8 类场景 `tests/unit/test_confirmation_gate.py:50-147`；全部随测试通过 | PASS |
| 亲自跑全量测试 | `cd C:/Users/admin/Lotmi/lotmi-auto && .venv/Scripts/python.exe -m pytest --tb=short` → **57 passed, 1 warning in 1.75s**（warning 为 Starlette/httpx 弃用提示，非功能失败）。收集分布：`test_real_normalize.py` 14、`test_errors.py` 13、`test_confirmation_gate.py` 8、`test_endpoint_contract.py` 6、`test_backoff.py` 3、`test_base_and_config.py` 3、其余 10 | PASS |
| 密钥扫描 | 未读取 `api-key.env`；扫描代码/文档/测试（排除 `.venv`、`api-key.env`）仅见占位符 `tests/conftest.py:11` 的 `unit-test-signing-key-only-0123456789`；`.env.example:4-6` 全为占位描述；`.gitignore:1-5` 排除密钥文件 | PASS |

A 组负责 agent：`engineer-orderfix`。A 组无新增 finding。

## B 组：F-SIGN 配置门槛调查（唯一授权修复点）

**F-SIGN 是否属实：属实。**
- `app/config.py:127-139`：`validate_credentials()` 在 `requires_real_credentials`（`app/config.py:120-125`）时把 `CONFIRM_SIGNING_KEY` 与 `CLIENT_ID`/`API_KEY` 一并列为必填。
- `app/api/adapters/ozon_compat.py:23-28`：`OzonCompatAdapter.__init__` 构造即调用 `validate_credentials()`。
- 实测取证（占位凭证、`_env_file=None`、不触网）：`build_client(Settings(provider=ozon_compat, client_id=占位, api_key=占位, confirm_signing_key=None))` 抛 `ConfigurationError("配置缺失字段: CONFIRM_SIGNING_KEY")`。一期只读确无写操作，`app/api/routes.py:124-128` commit 仍 `E_DRY_RUN`，因此该必填项是写操作配置要求误加于只读模式。

**判据取证（只读四方法确实不触达）：**
- 静态：`app/api/base.py:242-288` 四个只读方法仅走 `self._request` → `settings.auth_headers()` → `validate_credentials()`，全链无 `get_confirm_signing_key()`；`Grep` 显示该方法仅出现在 `app/config.py:151`、`app/main.py:35`、`app/integrations/mcp/server.py:70`。
- 动态：对四个只读方法注入计数器（mock 签名密钥 getter），实测 `get_confirm_signing_key` 调用次数 = **0**。

**但修复闭合条件不成立（因此本次未改代码）：**
- `app/main.py:28-38`：FastAPI `lifespan` 在启动时无条件构造 `ConfirmationGate(..., signing_key=settings.get_confirm_signing_key())`，即签名密钥在**写操作之前、服务启动期**就被读取。
- 动态取证：隔离 DB/调度器/dashboard 装配（无真实写）后触发 lifespan，实测 `get_confirm_signing_key` 调用次数 = **1**，并抛 `ConfigurationError("配置缺失字段: CONFIRM_SIGNING_KEY")`。
- `app/integrations/mcp/server.py:70` 同样在 MCP 工具装配时读取签名密钥。
- 结论：若仅按授权修改 `app/config.py` 让 `validate_credentials()` 不再要求 `CONFIRM_SIGNING_KEY`，启动仍会在 `app/main.py:35` 失败；目标「修复后真实只读模式无需 `CONFIRM_SIGNING_KEY` 即可启动」无法达成，且会造成“构造通过、启动失败”的新不一致。判据中“只在写操作 prepare/commit 时调用 getter”的前提与实际不符（启动链已触达），故 **不符合完整修复判据，按指令不改任何代码**。

**是否修复：否（0 行代码改动）。**
**修复后真实只读模式是否无需 `CONFIRM_SIGNING_KEY` 即可启动：否；现状与仅改 config.py 的方案下都不能。** 只有配置 `CLIENT_ID` + `API_KEY` 时，`uvicorn` 启动异步 lifespan 即失败。team-lead 此前用命令行注入占位 `CONFIRM_SIGNING_KEY` 绕过门槛，属于可行的临时方案，不是配置缺陷的闭合。

B 组 responsible_agent：架构/集成装配（非 `engineer-orderfix`）；审查负责人 reviewer-final。

## Findings

1. **F-SIGN-01（OPEN，阻塞）**：只读模式被错误要求 `CONFIRM_SIGNING_KEY`；`app/config.py:127-139` + `app/api/adapters/ozon_compat.py:26` + `app/main.py:33-38` 双门槛。若目标为“仅双 Header 即可启动真实只读”，需同时把 `ConfirmationGate` 的构造改为惰性（仅在 `/api/changes/prepare` 真正需要时读取签名密钥），并在 `app/integrations/mcp/server.py:70` 同步惰性化；这超出本次“只动 config.py”的授权，故未改。
2. **F-SIGN-02（INFO）**：`README.md:32,48` 仍写真实模式需 `CONFIRM_SIGNING_KEY`，与现状一致；若后续闭合 F-SIGN-01，文档需同步更新。
3. **F-ORDER-01（CLOSED）**：订单顶层结构归一化已修复并有 4 条针对性单测覆盖，无残留。

## Required changes（需 team-lead 决策/另行授权）

- 若要求“仅 `CLIENT_ID` + `API_KEY` 即可启动真实只读看板”：请扩展审查授权，允许修改 `app/main.py:33-38`（及 `app/integrations/mcp/server.py:70`）为惰性构造 `ConfirmationGate`，并由实现者同步修改 `app/config.py:127-139` 与 `tests/unit/test_base_and_config.py:84-95`（补：真实模式缺签名密钥可构造且只读成功；调用 getter 仍抛 `ConfigurationError`；mock 行为不变）；随后重跑全量 57+ 测试。当前审查员未执行。
- 若维持现状：真实模式启动必须提供独立 `CONFIRM_SIGNING_KEY`（或临时占位值），并保留 `README.md:32,48` 的说明；F-SIGN 作为已知设计缺陷在阶段 5 写能力启用前一并整改。

## 最终结论

- A 组（订单归一化与全部安全机制）：**PASS**，57 测试全绿，未发现回归。
- B 组（F-SIGN）：**属实、未修复**（当时授权范围）；该结论已被下方 C 组的扩大授权修复取代，最终 verdict 见文首与 C 组。
- 可切真实模式并展示看板：**条件性可以** —— 修复前必须同时提供三项；C 组修复后仅 `CLIENT_ID` + `API_KEY` 即可启动，见下文。

---

## C 组：F-SIGN 惰性化修复闭合（reviewer-fsign，扩大授权后）

**结论：F-SIGN-01 / F-SIGN-02 均 CLOSED。** 只读启动与只读端点不再触达签名密钥；写操作 prepare 首次调用时才惰性读取，缺 key 时按 E_VALIDATION 报错且只报字段名。全程未读取/输出 `api-key.env` 值，未跑真实 API 探针或真实写。

### 改动文件与要点

| 文件 | 改动 | 证据 |
| --- | --- | --- |
| `lotmi-auto/app/config.py` | `validate_credentials()` 仅强制 `CLIENT_ID` + `API_KEY`；`get_confirm_signing_key()` 保持惰性，真实模式缺 key 抛 `ConfigurationError`（只列字段名），mock 占位不变 | `app/config.py:127-139`、`:151-161` |
| `lotmi-auto/app/governance/confirmation.py` | 新增 `build_confirmation_gate(settings)`：仅写操作时取 key 并构造闸门；把 `ConfigurationError` 归一化为 `AppError(E_VALIDATION, 消息只含字段名)` | `app/governance/confirmation.py:101-119` |
| `lotmi-auto/app/main.py` | lifespan 删除启动期 `ConfirmationGate(...)` 构造与 `get_confirm_signing_key()` 调用，只装配 DB/dashboard/scheduler | `app/main.py:28-40` |
| `lotmi-auto/app/api/routes.py` | 新增 `_confirmation_gate(request)` 惰性构造并缓存；`/api/changes/prepare` 改用它；commit 仍 `E_DRY_RUN` | `app/api/routes.py:35-45`、`:117-129` |
| `lotmi-auto/app/integrations/mcp/server.py` | prepare_change 在 `_safe_call` 内调 `build_confirmation_gate(settings)`；装配/只读工具零触达 | `app/integrations/mcp/server.py:19`、`:65-76` |
| `lotmi-auto/tests/unit/test_base_and_config.py` | 新增 4 测：真实只读 env 仅双字段可 load+validate+build、getter 缺 key 仍报错、mock 行为不变、lifespan/只读端点零触达、写 prepare 缺 key 返回 E_VALIDATION | `tests/unit/test_base_and_config.py:84-185` |
| `lotmi-auto/tests/integration/test_mcp.py` | 新增 MCP 装配/只读零触达 + prepare 缺 key 报错测试 | `tests/integration/test_mcp.py:29-60` |
| `lotmi-auto/README.md`、`.env.example` | 文档改为真实只读只需 `CLIENT_ID` + `API_KEY`；签名密钥只在阶段 5 写操作需要；未写任何密钥值 | `README.md:32,37,48`、`.env.example:6-7` |

### 验收证据

- 全量测试：`.venv/Scripts/python.exe -m pytest --tb=short` → **62 passed, 1 warning in 2.26s**（warning 为 Starlette/httpx 弃用提示，非功能失败）。
- 亲自取证（不注入 `CONFIRM_SIGNING_KEY`，占位 env 文件，`env -u CONFIRM_SIGNING_KEY -u CLIENT_ID -u API_KEY -u API_PROVIDER -u DB_PATH`）：`load_settings()` → `validate_credentials()` → `build_client()` 成功；输出仅 `provider=ozon_compat`、`data_mode=live`、`client=OzonCompatAdapter`、`has_confirm_signing_key=False`；`get_confirm_signing_key()` 抛 `配置缺失字段: CONFIRM_SIGNING_KEY`。未调用任何真实 API。
- 进程内 lifespan + `GET /api/health` 在上述真实只读配置下通过，且 `get_confirm_signing_key` 调用计数为 0；写 prepare 调用计数为 1 并返回 E_VALIDATION。MCP server 装配/list_tools 计数 0，prepare 缺 key 返回错误信封。
- 未回退项：dry-run/E_DRY_RUN、HMAC 与原子 SQL 消费、自批拒绝、审计只存哈希、三态适配器、限流/退避/熔断、404 双语义、鉴权文本分类、日志脱敏、四类归一化均由原 57 测试继续覆盖并通过。

### 待人工事项

- team-lead 按验收约定用 `API_PROVIDER=ozon_compat`（不注入 `CONFIRM_SIGNING_KEY`）做 uvicorn 启动 + health=l ive + 四类真实数据端到端复核；本次审查未跑真实探针/真实写。
- 阶段 5 写能力启用前，必须把 `MockCredentialVerifier` 换成正式身份/二次凭据校验器，并配置独立 `CONFIRM_SIGNING_KEY`（禁止复用 API_KEY）。
