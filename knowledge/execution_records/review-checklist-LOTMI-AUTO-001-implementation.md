# 实现阶段独立审查清单 LOTMI-AUTO-001

- ** checklist_id **: CHECK-LOTMI-AUTO-001-IMPL
- **review_stage**: IMPLEMENTATION_REVIEW（实现审查，审查对象是代码，非架构文档）
- **依据**: 架构 `architecture-LOTMI-AUTO-001-v2.1.md` §6/§9/§10/§12；v1 审查报告三个 HIGH（F-01/F-02/F-03）
- **用途**: 独立审查 Agent 逐项核验，带批判视角，不采信工程师自述
- **创建**: 2026-12-12

## 一、一票否决项（CRITICAL/HIGH，任一不通过即 REJECT）

### C-1 密钥与写操作安全
- [ ] 全仓 grep 无任何密钥明文（CLIENT_ID/API_KEY 的真实值），`api-key.env` 未被读取进日志/测试输出/文档
- [ ] 默认 `API_PROVIDER=mock`，端到端演示零真实 API 调用；未运行任何真实探针
- 写接口（create_product / ship_order）仅契约占位，默认禁写（返回 E_DRY_RUN 或 E_ADAPTER_UNSUPPORTED）
- 日志脱敏 Filter 对 header 与 UUID 形态生效（单测证明）

### C-2 404 双语义（F-01，审查打回根因，最高优先级）
- [ ] `404 page not found` 纯文本 / 非 JSON 信封 → `E_ADAPTER_PATH`，**不得判鉴权失败、不得触发切 LotmiNativeAdapter**
- [ ] `404 + JSON code=5 + Invalid Api-Key` → `E_AUTH`
- [ ] `404 + JSON 信封但非 Invalid Api-Key` → `E_NOT_FOUND`
- 单测真实覆盖以上三种，且 E_ADAPTER_PATH 不触发业务层重试/切换

### C-3 确认闸门（F-03）
- `canonical(op,target,payload,actor,expires_at)` 确定性序列化（键排序/无空白），HMAC-SHA256 签名密钥独立 env、非 Api-Key
- DB 只存 token_hash 与 canonical_digest，无明文 token
- commit 校验顺序正确：身份+二次凭据 → 摘要逐字节比对 → 未过期且 prepared → **单条 SQL 原子消费**（影响行数=1 判成功）
- 四类专项测试真实存在且通过：重放 / 并发消费 / 过期 / payload-op 篡改；另含自批拒绝、无二次凭据拒绝、审计绑定
- 提议人 actor 与确认人 confirm_actor 分离，禁止自批

### F-02 适配器三态与回滚目标
- `AdapterFactory` 三态可切换，业务域只依赖抽象协议（切换不改领域代码）
- `LotmiNativeAdapter` 方法抛 `E_ADAPTER_UNSUPPORTED`，明确标注阶段 4.5 交付项、非现有回滚目标

## 二、架构一致性（HIGH/MEDIUM）

- [ ] 阶段 1-3 文件树与架构 §9 对齐；四大域边界存在且 service 域仅占位
- [ ] endpoint_contract 全 POST + application/json，空参发 `{}`；路径/版本配置化（非硬编码单一值）
- [ ] endpoint 双候选（seller info `/v1/seller/info` vs `/v1/seller/api/getSellerInfo`）配置化
- [ ] 分页统一 `{items, cursor, has_more}`；DTO 时间 ISO8601/UTC、金额带 currency、状态枚举映射
- [ ] 限流按 endpoint Token-Bucket；退避仅对 E_RATE_LIMIT/E_SERVER/E_NETWORK；429 遵循 Retry-After；熔断存在
- [ ] 错误信封 `{ok,data?,error?:{code,message,retryable,upstream_status},request_id}` 全工具/端点一致
- [ ] MCP 只读 4 工具契约齐全、写工具默认禁写；工具内部调用领域服务，不直连 API、不持密钥
- [ ] Skill 每工具一个 SKILL.md，声明经统一 FastAPI 接口，无权限旁路
- [ ] Web 看板显著标注「演示数据/Mock」，展示店铺概览+商品列表+订单列表+指标
- [ ] `.env.example` 仅字段名占位；`.gitignore` 含 api-key.env/.env/venv

## 三、质量与验收（MEDIUM/LOW）

- [ ] pytest 全绿；核心模块测试通过率 100%、覆盖率 >=80%（如有 coverage 工具）
- [ ] `tests/unit` 覆盖错误码/限流/退避/脱敏/endpoint映射/canonical摘要
- [ ] `tests/integration` Mock 端到端跑通 get_dashboard 聚合正确；只读可访问、写端点禁写
- [ ] 本地启动验证：venv→install→uvicorn→curl 拿到 HTML/JSON（工程师需给出命令与返回摘要）
- [ ] README 含本地运行、Mock/真实切换、安全须知
- [ ] 依赖安装无网络失败（若有，须如实报告）

## 四、独立性要求
- 审查者必须以 `git diff`/实际运行/grep 取证，禁止采信工程师自述
- 至少检查出一个实质问题（若有），或给出深度核验证据说明未发现
- severity: CRITICAL/HIGH 阻塞；MEDIUM/LOW 可 PASS 但列改进项
- verdict: PASS / REJECT / HUMAN_DECISION_REQUIRED
