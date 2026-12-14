# 实现阶段独立审查报告 LOTMI-AUTO-001（真实响应归一化 + 真实只读模式 · 独立验收）

- **report_id**: REVIEW-LOTMI-AUTO-001-NORMALIZE-v1
- **task_id**: LOTMI-AUTO-001（子任务 #11「补齐 Lotmi 真实响应归一化与真实只读模式就绪」，owner=engineer-normalize）
- **review_stage**: IMPLEMENTATION_REVIEW（执行审查 / 最终独立验收）
- **reviewed_artifact**: `C:/Users/admin/Lotmi/lotmi-auto/`
- **verdict**: **PASS**（无 CRITICAL/HIGH；3 项 MEDIUM/LOW 改进项，不阻塞交付）
- **审查日期**: 2026-12-12 GMT+8
- **审查者**: reviewer-normalize（ai-team-workflow v2.1 执行审查 Agent，全新审查者）
- **审查基线**: `data/real-response-samples.json`；`knowledge/requirements_design/lotmi-api-console-facts.md`；上轮 `review-report-LOTMI-AUTO-001-apifix.md`（F-APIFIX-01）；team-lead 真实凭证实测事实（商品/仓库列表 HTTP 200）。
- **独立性声明**: 全部结论来自本人亲自逐文件读源码/测试、亲自跑 pytest、亲自 grep 全仓（排除 `.venv`），**未采信工程师自述**；**未修改任何被审代码/文档**，仅写本报告；**全程未读取/输出 `api-key.env` 的值**。

---

## A 组 归一化正确性（核心）

### A1 商品分页归一化 —— PASS
- `app/api/normalize.py:126-143`：`normalize_product_page()` 由 `_real_page(payload,"items")` 识别 `result.items`（:81-89，非 list 即返回 None → 透传），`cursor=_text(_first(result,"last_id","cursor"))`（:132），`total` 优先 `result.total_items`、缺失时回退 `result.total`（:133-135），`items` 经 `normalize_product()` 映射（:136），返回 `items/cursor/last_id/has_more/total`（:137-143）。与真实样本 `data/real-response-samples.json:5-31`（`result.items` / `last_id` / `total_items`）逐字段一致。
- 内部 Page 已补齐字段：`app/domains/common.py:18-24`（items/cursor/last_id/total/has_more），`last_id` 与 `total` 均非摆设。
- 有效断言：`tests/unit/test_real_normalize.py:106-129`（cursor/last_id == `result.last_id`、total==41、has_more、DTO 校验）、`:131-140`（删 `total_items` 后回退 `total=7`、空 `last_id` → cursor=None/has_more=False）。

### A2 仓库列表归一化 —— PASS
- `app/api/normalize.py:161-171`：先取顶层 `payload["warehouses"]`（:165），非 list 才尝试 `result.warehouses`（:167），仍非 list 则原样透传（:169-170）；返回 `{"items":[...]}` 无分页字段。与样本 `:37` 顶层 `warehouses` 数组一致（样本无 `result` 信封）。
- 单条映射 `normalize_warehouse()` `:146-158`：`address_info.address → address`（:155，兼容顶层 address），`utc` 保留（:156）；DTO `app/domains/catalog/dto.py:29-37` 含 `address`、`utc` 字段及注释。
- 有效断言：`tests/unit/test_real_normalize.py:156-169`（2 条、OGL物流、address、UTC+08:00、WarehouseDTO 校验）。

### A3 商品 DTO 特有字段 —— PASS
- `app/api/normalize.py:96-123`：`offer_id`（:101）、`has_fbo_stocks`（:119）、`has_fbs_stocks`（:120）、`archived`（:99/:121）、`is_discounted`（:122）均映射；字段名与真实样本 `data/real-response-samples.json:9-13` 完全一致。`status` 在无 status 时按 archived 推导为 active/inactive（:103-107），不臆造库存数量（:116-117）。
- DTO 已加默认值保持 Mock 兼容：`app/domains/catalog/dto.py:49-54`。断言：`test_real_normalize.py:113-128,220`（`offer_id=="F-108"`、`archived` 映射为 inactive）。

### A4 订单页归一化（按文档，未真实验证）—— PASS
- `app/api/normalize.py:209-224`：`_real_page(payload,"postings")`（:211）、`cursor` 取 `result.cursor` 回退 `last_id`（:215）、`total=result.total`（:216）；`normalize_order()` `:174-206` 映射 posting/amount/items，买家固定掩码 `***`（:203）。
- 未验证标注真实存在且一致：`normalize.py:10`、`:175`、`:210`，`tests/unit/test_real_normalize.py:81`、`:172`，`README.md:52`。真实样本文件仅含 product_list 与 warehouse_list（grep 无订单 `postings` 响应），故「未真实验证」表述诚实。

### A5 纯函数 / Mock 透传 / 真实调用链 —— PASS
- 纯函数：`normalize.py` 全文件仅做结构映射；`UNKNOWN_TIME` 为固定常量（:18），无触网/读配置/当前时间/随机数；`_as_mapping`/`_as_list` 防御非 Mapping（:21-26）；透传用 `dict(payload)` 浅拷贝（:130/:170/:213），不改入参。断言：`test_real_normalize.py:143-153`（JSON 快照比对 + 三种 Mock 结构原样透传）。
- Mock 隔离：`app/api/adapters/mock.py:119` 直接继承 `SellerApiClient`，不经 `ApiBase`，归一化只在真实链运行，不会二次处理 Mock 看板。
- 真实调用链为实调用非注释：`app/api/base.py:246`（warehouse）、`:262`（product）、`:286`（order）均 `return normalize_*(self._request(...))`；import 在 `:25-29`。`SampleHttpAdapter` 继承 `ApiBase` 并用内联真实样本替代 HTTP：`test_real_normalize.py:189-222`，断言三条链全部产出归一化字段。

### A6 测试样本等价性 —— PASS（附说明）
- `tests/unit/test_real_normalize.py:27-103` 内联 PRODUCT_SAMPLE/WAREHOUSE_SAMPLE/ORDER_SAMPLE。真实样本文件因 `<num-redacted>` 占位（如 `data/real-response-samples.json:8,15,39`）不是合法 JSON，无法直接 `json.load`；工程师用数值替换的内联等价结构合理，且关键字段名/嵌套/布尔值/游标字符串与样本逐一对应（`:28-55` vs 样本 `:5-31`；`:58-79` vs 样本 `:37-47`）。
- 8 个用例均含有效断言（非空壳），其中 `:225-250` 覆盖 factory 真实只读+写禁写，`:253-273` 覆盖启动日志无密钥值。

## B 组 真实只读模式与切换

### B7 factory 真实适配器与写禁写 —— PASS
- `app/api/factory.py:21-23` `data_mode()`：`mock` → "mock"，其余 → "live"；`:30-32` `API_PROVIDER=ozon_compat` 构造 `OzonCompatAdapter(settings)`（真实 HTTP 执行器在 `app/api/adapters/ozon_compat.py:32-51`）。
- 真实只读方法走真实调用：`app/api/base.py:241-286`（白名单内 4 个只读方法均 `_request`）；写方法仍禁写：`app/api/base.py:175-176`（operation=="write" → E_DRY_RUN）、`ozon_compat.py:56-64`（create_product/ship_order → E_DRY_RUN）、`app/api/client.py:49-53`（抽象基类默认禁写）。
- 有效断言：`test_real_normalize.py:225-250`（factory 返回 OzonCompatAdapter、data_mode=live、base_url、limiter.rate==50、双 Header 集合、两个写方法 E_DRY_RUN）。

### B8 配置/限流/日志/启动日志 —— PASS
- QPS 默认 50：`app/config.py:69` `request_qps: float = 50.0`，`.env.example:23` `REQUEST_QPS=50` 同步；正值校验 `:92-97`。
- 双 Header：`app/config.py:141-149`（Client-Id/Api-Key/Content-Type），真实适配器构造 fail-fast `:127-139` + `ozon_compat.py:24-25`；限流/退避/熔断：`app/api/base.py:35-117,167-238`（TokenBucket/CircuitBreaker/仅 429/5xx/网络重试、429 头退避 :208-216）。
- 日志脱敏保留：`app/logging_utils.py:11-26,29-41`；启动日志 `app/main.py:50` 仅打印 `data_mode=%s provider=%s`，无密钥值。断言：`test_real_normalize.py:253-273`（含 `data_mode=live`、`provider=ozon_compat`、占位密钥不出现在日志）。健康端点 `app/api/routes.py:39-41` 返回 `data_mode`，与 README:48 一致。

### B9 F-APIFIX-01 核心验收点 —— **已解决（PASS）**
- 上轮 F-APIFIX-01（`review-report-LOTMI-AUTO-001-apifix.md:98-102`）要求：把 `result.items/last_id/total_items` 归一化为 `{items,cursor,total,has_more}` 并补翻页单测。本轮 `normalize.py:126-143` 完整实现，`common.py:18-24` 补 Page 字段，`base.py:262` 真实链调用，`test_real_normalize.py:106-140,213-222` 提供映射/回退/真实链单测，51 测试全绿。缺口已闭合，非文字性修补。

## C 组 安全与既有机制未回退

### C10 错误分类 / 确认闸门 / 三态适配器 / 审计 —— PASS
- 404 双语义：`app/api/errors.py:174-191`（纯文本/非 JSON → E_ADAPTER_PATH，:175-182；JSON 按文本 → E_AUTH/E_IP_WHITELIST/:183-185；其他 → E_NOT_FOUND）；不重试：`app/api/base.py:201-203`（非 retryable 直接抛），`factory.py:26-35` 无按错误码切换逻辑。
- 鉴权文本：`errors.py:126-138`（IP 白名单优先 :134-135；四类官方文本匹配 :136-137），不依赖数字 code（:97-115 仅解析不使用）。
- 确认闸门：`app/governance/confirmation.py:55`（canonical_digest）、`:244-250`（单条 UPDATE + rowcount==1 原子消费）、`:70/137/157/206-211`（token_hash 存储/查询），自批拒绝与审计沿用上轮报告 `C10` 证据；51 测试中 `test_confirmation_gate.py`/`test_canonical.py` 全通过。
- 三态适配器：`app/api/factory.py:26-35`、`app/api/adapters/lotmi_native.py:14-49`（全抛 E_ADAPTER_UNSUPPORTED，明确不得作回滚目标）。
- 全链禁写：`client.py:49-53`、`base.py:175-176`、`ozon_compat.py:56-64`、`lotmi_native.py:45-49`、`app/api/routes.py:124-128`、`app/integrations/mcp/server.py:79-84`。

### C11 密钥扫描 —— PASS
- 全仓（排除 `.venv`，未读取 `api-key.env`）UUID 形态字面量仅 1 处：`tests/unit/test_log_redaction.py:9` 的测试占位符 `12345678-1234-1234-1234-123456789abc`。`CLIENT_ID=`/`API_KEY=` 命中仅 `README.md:37`（字段名说明）与 `deploy/probe_readonly.py:115-116`（只打印 SET/EMPTY，不打印值）。运行代码/配置/文档无真实密钥值。`api-seller.ozon.ru` 仅 `README.md:7` 历史说明，运行代码零残留。

### C12 写接口全链禁写 —— PASS（见 C10 逐行证据）

## D 组 质量

### D13 亲自跑 pytest —— PASS
- 命令：`cd C:/Users/admin/Lotmi/lotmi-auto && .venv/Scripts/python.exe -m pytest`（另 `-q` 复跑）。
- 实测：**51 passed, 1 warning in 1.65s**（与工程师自述一致）；唯一告警为 starlette/httpx TestClient 弃用告警，无失败/错误。

### D14 README「真实只读联调」章节 —— PASS（附改进项 F-NORM-03）
- `README.md:39-54` 描述启动方式、data_mode=live、已验证接口字段、未验证订单、归一化纯函数、安全边界；无密钥值，与代码一致。
- 瑕疵：`README.md:35` 称仓库列表「无分页信封」，但 `data/real-response-samples.json:2948-2950` 显示顶层 `warehouses` 之后还有 `has_next`/`cursor`（无 `result` 信封，但存在分页字段）；`README.md:32` 与 `ozon_compat.py:4-5,20` 仍称「仅调用骨架/不执行真实联调」，与 live 实际执行 HTTP 矛盾。均为文档陈旧，不影响功能。

---

## findings

### F-NORM-01 [MEDIUM] 卖家信息只读响应未归一化、无真实样本/单测，live 看板首步存在验证缺口
- **responsible_agent**: engineer-normalize（后续阶段承接；若人工实测确认字段可关闭）
- **evidence**: `app/api/base.py:241-242` 的 `get_seller_info()` 直接返回 `_request` 原始 JSON，未调用任何 normalize 函数；`app/domains/catalog/service.py:16-17` 直接 `SellerDTO.model_validate(raw)`，而 `app/domains/catalog/dto.py:21-26` 要求 `seller_id/name/created_at`；`app/domains/mvp_dashboard/service.py:76-77` 的 `get_dashboard()` 首步即调用它。真实样本文件（`data/real-response-samples.json`）只有 product_list 与 warehouse_list，无 seller-info 响应；`README.md:52` 称卖家信息「已确认鉴权通过」但无字段级证据。
- **impact**: 若 `/v1/seller/info` 真实响应存在 `result` 信封或字段命名差异，切 live 后 `GET /api/dashboard` 会在首步 Pydantic 校验失败，整个只读看板不可用。商品/仓库归一化已正确，故定为 MEDIUM 而非 HIGH；不属于 F-APIFIX-01 回退。
- **retest_criteria**: 提供一条脱敏 seller-info 真实响应样本 + `normalize_seller_info()` 纯函数单测（断言映射为 SellerDTO 必填字段），或人工实测确认原始响应可直接通过 `SellerDTO.model_validate` 并在报告中留证。

### F-NORM-02 [LOW] 仓库内联测试样本与真实样本不等价（缺顶层 cursor/has_next，归一化丢弃）
- **responsible_agent**: engineer-normalize
- **evidence**: 真实样本 `data/real-response-samples.json:2948-2950` 在 `warehouses` 数组同级含 `has_next:false` 与 `cursor`；内联样本 `tests/unit/test_real_normalize.py:58-79` 无这两个字段，且 `:159` 断言 `"cursor" not in page`；`normalize.py:161-171` 只返回 `{"items":[...]}`。
- **impact**: 当前领域接口 `CatalogService.list_warehouses`（`app/domains/catalog/service.py:19-22`）不接收分页参数，仓库数量有限，不阻塞本次交付；但「内联等价结构」的说法不完全成立，未来仓库分页需求会被该静默丢弃坑到。
- **retest_criteria**: 内联 WAREHOUSE_SAMPLE 补 `cursor`/`has_next`，并明确断言归一化输出是否保留（或明确声明有意丢弃）分页字段；README 改为「无 result 信封，顶层含 cursor/has_next，当前不使用」。

### F-NORM-03 [LOW] 文档/注释陈旧：仍称「仅调用骨架、不执行真实联调」
- **responsible_agent**: engineer-normalize
- **evidence**: `README.md:32`「代码仅提供调用骨架」；`app/api/adapters/ozon_compat.py:4-5,20`「阶段 1-3 不执行真实联调」「仅构造，不自动调用」；与 `ozon_compat.py:32-51` 实际执行 httpx 请求、`README.md:41-46`「可按下列方式启动真实模式」矛盾。
- **impact**: 仅表述误导，不影响运行或安全边界；可能让运维误判真实模式是否已就绪。
- **retest_criteria**: 更新上述三处措辞为「真实只读调用已实现，需人工批准后切换；写接口仍禁写」，并与 `README.md:39-54` 保持一致。

## required_changes

阻塞交付项：**无**（verdict=PASS；无 CRITICAL/HIGH，F-APIFIX-01 已真正解决）。

非阻塞改进项：
1. F-NORM-01（MEDIUM）：补 seller-info 真实样本 + 归一化/单测，或人工实测留证后再宣称 live 看板完全就绪。
2. F-NORM-02（LOW）：仓库内联样本补分页字段并明确丢弃策略。
3. F-NORM-03（LOW）：更新 README 与 ozon_compat 注释的陈旧表述。

## 是否可切真实适配器拉真实数据

**可以（只读），但需满足条件与人工批准**：
- `API_PROVIDER=ozon_compat` 时 factory 构造真实 HTTP 适配器（`factory.py:30-32`），商品/仓库按真实样本归一化（A1/A2），订单按文档归一化但**尚未真实验证**（A4），写方法全部 E_DRY_RUN（B7/C12），鉴权/白名单/404/限流/退避/熔断/脱敏机制保持（B8/C10/C11）。
- 前置条件：IP 白名单已生效、凭证有效、经人工批准切换；切换后先验证 `GET /api/health`（data_mode=live）与 `GET /api/dashboard`（注意 F-NORM-01 卖家信息风险）。`API_PROVIDER=lotmi_native` 仍不可作为回滚目标（`lotmi_native.py:14-49`）。

## 待人工事项

1. 人工批准后方可将 `API_PROVIDER` 从 `mock` 切到 `ozon_compat`；保持写操作禁写。
2. 实测 `POST /v4/posting/fbs/list` 真实响应形状，验证/修正 `normalize_order_page`（当前仅按文档实现）。
3. 实测 `GET /v1/seller/info` 真实响应，关闭 F-NORM-01（否则 live 看板首步可能失败）。
4. 卖家后台确认密钥有效期（3 个月）与 CIDR 白名单来源 IP，到期前轮换密钥。

---
**reviewer 签署**：reviewer-normalize ｜ **verdict**：PASS ｜ **日期**：2026-12-12 GMT+8
