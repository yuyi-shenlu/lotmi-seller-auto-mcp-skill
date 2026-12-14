# 执行审查报告 LOTMI-LISTING-impl（阶段 1–4）

## 元信息

- **review_report_id**: `REVIEW-20261212-LISTING-IMPL`
- **task_id**: LOTMI-LISTING-001
- **review_stage**: EXECUTION_REVIEW
- **author**: impl-reviewer-listing Agent（与实现方零上下文共享，独立取证）
- **created_at**: 2026-12-12
- **架构基线**: v1.1（用户 2026-12-12 10:36 批准）

## 结论

**verdict**: PASS

**摘要**：亲跑全量测试 111 collected / 111 passed / 0 failed（其中 tests/listing 49 通过），与报告总数一致。关键代码抽查确认：batch_gate 直接复用既有 ConfirmationGate（无第二套闸门）、ApprovalVerifier 显式注入且默认 fail-closed、commit 校验顺序正确；submitter 未解锁时零真实 HTTP 写且 e2e 测试为真实计数断言；表格 14 必填/密度归一化/枚举/唯一性校验齐全；图床惰性 import、凭证仅 SecretStr 且不落日志；草稿层 needs_review/CONFIRMED 硬拦截到位；密钥扫描无明文泄漏；无 scope_out 越界实现。3 处 deviations 均属实且低风险。发现项全部为 LOW/INFO，不阻塞验收。

## 亲跑测试证据

```
cd C:/Users/admin/Lotmi/lotmi-auto
./.venv/Scripts/python.exe -m pytest -q        # 111 passed（72+39 点位）
./.venv/Scripts/python.exe -m pytest tests/listing -q  # 49 passed
# 分文件实测：test_table_import 15 / test_image_host_mock 10 / test_draft_schema 10
#            test_batch_gate 11 / test_dryrun_e2e 3
```

## 抽查取证（文件:行号）

1. **batch_gate 复用闸门**：`app/listing/orchestration/batch_gate.py:57`（prepare 直调 `gate.prepare`）、`:96`（commit 直调 `gate.commit`），仅委托 `app/governance/confirmation.py:137/209`，无平行实现。commit 顺序 `:80-95`：approval_ref 非空 → `approval_verifier.verify` → `allow_real_write` → 闸门消费，符合任务要求。默认 `NoApprovalVerifier` fail-closed（`:29-33,45`）。
2. **零真实写**：`app/api/client.py:49-50` create_product 默认 `E_DRY_RUN` 禁写占位；`submitter.py:44-50` unlocked=False 恒 dry-run 不触 client；`tests/listing/test_dryrun_e2e.py:193-197` 真实断言 `client.write_calls == []` 与 `submitter.write_calls == 0`（RecordingClient 记录器，非形式断言）。
3. **表格导入**：`schema.py:37-66` 12 必填列（名称由草稿提供，合计 14 必填字段）+ 单位因子归一化；`schema.py:102-115` weight_g()/volume_mm3() 先归一 g/mm 再算密度；`validator.py:26-42` offer_id 批内唯一；图片 1–30、.jpg/.jpeg/.png（`schema.py:184-191`）；枚举/vat/currency/old_price>price 齐全。
4. **草稿层**：`draft_schema.py:17-24` title_source/review_status/needs_review 枚举；`review.py:28-39` needs_review 未清空禁 CONFIRMED；`review.py:15-25` 非 CONFIRMED 禁入批次（E_CONFIRM_REQUIRED）。
5. **图床**：`cos.py:33-49`/`oss.py:33-47` SDK 惰性 import、缺失抛 ConfigurationError 不触网；`factory.py:15-22` env 三态切换；`adapter.py:26-53` URL 校验拒签名参数；凭证仅经 `Settings` SecretStr（`config.py:53-62`），异常消息只列字段名（`config.py:196-225`）。
6. **复用层只加不改**：`config.py:34-66` 新增图床字段与 `allow_real_write: bool = False`；`errors.py` 新增 5 错误码 + `item_retry_after`；`endpoint_contract.py` 新增 5 只读契约项（import_info/category_tree/category_attribute/category_attribute_values/product_info_limit），`create_product` 补 `required_fields=("items",)`。仓库非 git 管控，无法 diff 取证，以既有 62 基线测试全绿 + 新增段落均带注释追加作为佐证。
7. **密钥扫描**：`app/listing/` 全文 grep 无明文密钥；仅 SecretStr 传递与字段名引用；测试用 signing key 为占位符（`test_dryrun_e2e.py:27`）。
8. **scope_out 核查**：`app/listing/` 无 stock/inventory/开卖/自动提交代码；submitter 仅由显式 unlocked 参数驱动，阶段 1–4 无任何解锁接线。

## 发现列表

### CRITICAL
无。

### HIGH
无。

### MEDIUM
无。

### LOW

| # | 问题 | 证据 | 影响 | 重测标准 |
|---|------|------|------|---------|
| L1 | 实现报告分文件测试计数不准：自述 16/10/11/12/3=52，实测 15/10/10/11/3=49（总数 49 正确） | `implementation-report-LOTMI-LISTING-impl.md:47` vs 亲跑 `--collect-only` | 文档精度，不影响代码 | 修正报告数字 |
| L2 | 仓库未纳 git 管控，「复用层只加不改」无法 diff 级取证 | `git status` → not a git repository | 审计追溯性弱 | 建议 `lotmi-auto` 纳入 git 基线后再做阶段 5 |

### INFO

| # | 建议 | 说明 |
|---|------|------|
| I1 | 架构 §6.5「commit 未解锁返回 mark_dry_run」与 §6.4「返回 E_DRY_RUN」措辞不一致；实现取 §6.4（抛 AppError E_DRY_RUN），e2e 测试一致 | 属架构文档内部措辞差异，非实现缺陷，建议架构 v1.2 统一措辞 |
| I2 | `data/templates/listing_template.csv` 占位行（depth=0 等）直接导入会校验失败 | 占位样例属预期行为，建议加注释说明占位行不可直接导入 |
| I3 | `validator.py:188-191` 图片扩展名非法时 `break` 只报首个问题 | 聚合报错可更完整，非必须 |

## deviations 复核

1. `/v3/product/import` 复用既有 `create_product` 契约（补 `required_fields=("items",)`）——属实，同路径同语义，避免键重复，低风险成立。
2. 既有端点全集测试并入 5 个新契约项——属新契约带来的预期扩展，62 基线其余测试原样通过（亲跑验证），成立。
3. Excel 走 openpyxl 库级回退（架构 §7.2 允许「openpyxl 作为库级回退」）——`parser.py:27-35` 缺失时明确报错引导 CSV，成立。

## 计划内事项（不计缺陷）

- 架构阶段未跑 H1–H3 探针（架构 §8 明确架构阶段不跑）。
- COS/OSS SDK 未安装（实现约束），真实 upload 路径留待阶段 5。
- 真实写与阶段 6 轮询接入留待阶段 5/6，需单独批准。

## 责任 Agent 与返工清单

| # | 发现 | 负责 Agent | 返工动作 |
|---|------|-----------|---------|
| L1 | 报告测试计数 | engineer-listing | 修正 implementation-report 分文件数字 |
| L2 | 无 git 基线 | team-lead | 建议 `lotmi-auto` 初始化 git 并打 tag |

## 下一步

- [x] 结论 PASS：阶段 1–4 验收通过；进入阶段 5（真实写升级）前须满足架构 §10 全部升级条件并单独取得用户批准。
