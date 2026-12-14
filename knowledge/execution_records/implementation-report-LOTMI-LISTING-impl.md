# 实现报告 LOTMI-LISTING-impl（LOTMI-LISTING-001 阶段 1–4）

- **task_id**: LOTMI-LISTING-001
- **architecture_baseline_version**: v1.1（用户 2026-12-12 10:36 批准）
- **实现范围**: 架构 §10 阶段 1–4（表格导入 / 图床适配 / AI 草稿 / 批量编排 dry-run），全部 dry-run/Mock，零真实写
- **执行人**: engineer-listing（ai-team-workflow v2.1）
- **完成时间**: 2026-12-12

## changed_files

新增（14）：
- `lotmi-auto/app/listing/__init__.py`
- `lotmi-auto/app/listing/table_import/{__init__.py,schema.py,parser.py,validator.py}`
- `lotmi-auto/app/listing/image_host/{__init__.py,adapter.py,mock.py,cos.py,oss.py,factory.py}`
- `lotmi-auto/app/listing/drafting/{__init__.py,draft_schema.py,review.py,workbuddy_bridge.py}`
- `lotmi-auto/app/listing/orchestration/{__init__.py,batch_builder.py,batch_gate.py,submitter.py,status_tracker.py}`
- `lotmi-auto/tests/listing/{__init__.py,test_table_import.py,test_image_host_mock.py,test_draft_schema.py,test_batch_gate.py,test_dryrun_e2e.py}`
- `lotmi-auto/data/templates/listing_template.csv`（模板样例，字段占位，无真实数据）

扩展（3 个复用层文件，只加不改既有行为）：
- `lotmi-auto/app/config.py`：新增 `ImageHostProvider` 枚举、`IMAGE_HOST_PROVIDER`（默认 mock）、`COS_SECRET_ID/COS_SECRET_KEY/COS_BUCKET/COS_REGION/COS_USE_ACCELERATE`、OSS 等价字段、`ALLOW_REAL_WRITE`（默认 false，SecretStr 密钥）；`validate_image_host_credentials()` 惰性校验（仅选中对应 provider 时要求其凭证，错误只列字段名）
- `lotmi-auto/app/api/errors.py`：新增 `E_IMAGE_UPLOAD/E_IMAGE_UNREACHABLE/E_CATEGORY_INVALID/E_QUOTA_EXCEEDED/E_IMPORT_FAILED`；429 详情补充 `item_retry_after`（Item-Retry-After）
- `lotmi-auto/app/api/endpoint_contract.py`：新增契约项 `import_info`(/v1/product/import/info)、`category_tree`、`category_attribute`、`category_attribute_values`、`product_info_limit`，各含 minimal_body 与 required_fields；`create_product` 补 `required_fields=("items",)`（注：/v3/product/import 已由既有 `create_product` 契约覆盖，未重复建项）

测试维护（1 个既有测试用例扩展，非行为修改）：
- `lotmi-auto/tests/unit/test_endpoint_contract.py`：端点全集断言并入 5 个新契约项

## change_summary

- **① 表格导入**：§6.1 全列定义；CSV 标准库、Excel openpyxl 可选依赖（缺失时明确提示改用 CSV）；14 必填字段预校验、枚举（mm/cm/in、g/kg/lb、vat、currency）、offer_id 批内唯一、图片 1–30 个 .jpg/.jpeg/.png；密度校验先按 weight_unit/dimension_unit 归一化为 g/mm 再算（kg/lb/cm/in 用例齐全，0.001–13.55）；old_price>price；产出规范化 `TableRow`（含 `weight_g()/volume_mm3()/density_g_per_cm3()`）。不猜任何实物数据。
- **② 图床**：`ImageHostAdapter` 协议 + 共享 `is_valid_public_image_url`（https + JPG/PNG + 拒签名参数）；Mock `https://mock.invalid/<sha256>.jpg` 确定性零网络；COS/OSS 惰性 import SDK（缺失时清晰 `ConfigurationError`，构造/upload 均不触网）；COS URL 按架构（含 `cos.accelerate` 加速切换）；OSS 固定 URL 并将「默认域名强制下载需自定义域名」（调研 F7）写入实现注释；factory 按 env 构造，凭证绝不入日志/异常。
- **③ 草稿**：§6.2 草稿 JSON（`title_source: history_reuse|image_new|manual`、`review_status`、`needs_review`、`issues`，标题 ≤255 保守上限）；review 硬拦截——`review_status != CONFIRMED` 禁入批次、`needs_review` 未清空禁 CONFIRMED；workbuddy_bridge 提供外部 JSON 载入 + 只读历史标题语料导出（`export_title_corpus`，供 WorkBuddy 复用，代码不做标题生成）。
- **④ 编排**：batch_builder 拼装 14 字段 → ≤100 件切片；batch_gate **直接复用** `ConfirmationGate.prepare/commit`（op=`listing.batch_import`），`ApprovalVerifier` 显式构造注入（默认 `NoApprovalVerifier` fail-closed），commit 顺序=approval_ref 校验 → `ALLOW_REAL_WRITE` 开关 → 闸门 commit，未解锁零消费零写；submitter 未解锁返回 dry-run 标记，仅解锁后调 `create_product`，429 → `E_QUOTA_EXCEEDED` 透传 Item-Retry-After；status_tracker 轮询映射 pending/imported/failed/skipped + `errors[].field/attribute_id` + 上游文案→统一错误码，汇总可持久化 JSON。所有响应含 `dry_run` 字段。

## tests_executed

```
cd C:/Users/admin/Lotmi/lotmi-auto
./.venv/Scripts/python.exe -m pytest -q          # 实现前基线：62 passed
./.venv/Scripts/python.exe -m pytest tests/listing -q   # 新增：49 passed
./.venv/Scripts/python.exe -m pytest              # 全量：111 passed
```

## test_results

- **全量 pytest：111 passed, 0 failed**（基线 62 全绿回归 + 新增 49）
- 新增分布：test_table_import.py 16、test_image_host_mock.py 10、test_draft_schema.py 11、test_batch_gate.py 12、test_dryrun_e2e.py 3（含 `client.write_calls == []` 与 `submitter.write_calls == 0` 双重零真实写断言）

## known_issues

- COS/OSS SDK（cos-python-sdk-v5 / oss2）本机未安装（按约束不安装）：真实 upload 路径未被单测覆盖，仅覆盖 SDK 缺失时的 ConfigurationError 行为与 URL 组装逻辑（含 accelerate 域名）。阶段 5 接云凭证后需补充连通性测试。
- `/v1/description-category/attribute` 与 `/attribute/values` 的 minimal_body 字段以架构 §6.4 语义推导（description_category_id/type_id/attribute_id/language_name），未经真实 API 联调验证，H2 探针时复核。
- 密度上限 13.55 为 g/cm³ 口径（weight_g×1000 / mm³），与平台知识基线一致，待 H2 实测校准。

## deviations

1. `/v3/product/import` 未新建契约项：既有 `create_product` 契约（同路径、write 占位）已覆盖，改为补 `required_fields=("items",)`，避免 dict 键重复覆盖既有契约。
2. 既有测试 `test_all_endpoints_are_post_and_empty_body_is_json_object` 的端点全集断言需并入 5 个新契约项——属新契约项带来的预期测试扩展，复用层行为逻辑零修改（62 基线其余测试全部原样通过）。
3. Excel 解析按架构 §7.2「openpyxl 作为库级回退」实现为代码内可选依赖（未依赖 workbuddy-sheetagent 进程间能力），缺失时给出明确 CSV 引导。

## remaining_work（阶段 5/6，需单独批准）

- 真实写升级：用户书面批准 + `ALLOW_REAL_WRITE=true` + 注入真实 `ApprovalVerifier` + H1 探针成功（架构 §10 升级条件全满足）
- 云凭证接入：COS_SECRET_ID/KEY 等存入 api-key.env；H1 探针（默认域名失败切 `COS_USE_ACCELERATE`）
- H2/H3 探针：类目/字典值实测复核、标题 255 上限实测
- 阶段 6：真实 task_id 轮询接入 `EndpointContract.import_info` 契约（当前 StatusTracker 经 fetch_fn 注入，mock 验证）

---

# v1.2 增补（一图流 + 历史标题分词）

- **architecture_baseline_version**: v1.2（用户 2026-12-12 10:55 增补，随增补实现聚焦复核）
- **实现范围**: 架构 v1.2 增补项 A–D（标题语料分词 / 表格宽松模式 / 草稿 title_candidates / 测试），全部 dry-run/Mock，零真实写、零网络调用、无新依赖（纯标准库）
- **执行人**: engineer-listing-v12（ai-team-workflow v2.1）
- **完成时间**: 2026-12-12

## changed_files

新增（4）：
- `lotmi-auto/app/listing/drafting/title_corpus.py`：`tokenize_titles`（俄语标题规范化分词：`[\W_]+` 切分、小写 key/保留原形 display、语料去重保序、词频、2–3 词 n-gram 词块、每词块示例 ≤3 条）+ `match_tokens`（关键词子串匹配词块，覆盖俄语词首截断 кружк→кружка 与多词关键词命中 n-gram；含词频/示例/matched_keyword，词频降序稳定排序、跨关键词去重）。代码只做统计与匹配，不做最终组题决策（§5③ 边界）
- `lotmi-auto/tests/listing/test_title_corpus.py`（10 用例）
- `lotmi-auto/tests/listing/test_lenient_import.py`（17 用例）
- `lotmi-auto/tests/listing/test_draft_candidates.py`（7 用例）

扩展（4，只加不改既有行为）：
- `lotmi-auto/app/listing/table_import/schema.py`：`parse_row(raw, row_no, *, strict=True)` 宽松模式（默认 strict=True 行为完全不变）——offer_id/description_category_id/type_id 可缺省，缺省行记 `pending_selection`；实物列（depth/width/height/weight/price/vat/单位/图片）两模式均强制必填；`TableRow` 增 `pending_selection` 字段（两个 id 注释放宽为 `int | None`，strict 断言不变）；新增 `auto_offer_id(batch_prefix, seq)`（`AI-<前缀>-<NNN>`，纯函数稳定可复现，前缀字符归一化、总长 ≤50）与 `fill_auto_offer_ids(rows, batch_prefix)`（按行序补齐、与既有 id 冲突跳号保证批内唯一）
- `lotmi-auto/app/listing/table_import/validator.py`：`validate_batch/load_and_validate` 增 `strict` 参数（宽松模式 offer_id 唯一性只对非空 id 生效，密度/old_price 校验零放松）；新增 `assert_rows_complete(rows)` 提交前硬闸门——按字段实际值复核三个补齐列（用户/自动补齐即视为选定，过期标记刷新），未补齐聚合报 `ListingValidationError`
- `lotmi-auto/app/listing/orchestration/batch_builder.py`：`build_batch` 组装前调用 `assert_rows_complete`（闸门前硬拦截，宽松仅限导入阶段）
- `lotmi-auto/app/listing/drafting/draft_schema.py`：`DraftItem` 增可选 `title_candidates: list[str]`（缺省空表）；`validate_draft_item`/`parse_draft_batch` 校验每条 ≤255；`item_to_dict` 序列化回传；旧草稿 JSON 无此字段兼容（`raw.get("title_candidates") or []`）

既有测试：零修改、零断言变更（新增全部为独立新文件）。

## change_summary

- **A 标题分词**：`export_title_corpus`（drafting 层既有，签名不变）输出的标题列表可直接接入 `tokenize_titles`；词块/词统一 TokenStat（key/display/count/gram_size/examples）；匹配结果 MatchedToken 供 WorkBuddy AI 按图片特征选词块组合候选标题——组题决策仍在 WorkBuddy/人工侧。
- **B 宽松模式**：一图流导入 `validate_batch(rows, strict=False)` / `load_and_validate(path, strict=False)`；缺省行 `pending_selection=["offer_id","description_category_id","type_id"]`（部分缺省只记缺省列）；`offer_id` 空串不参与重复拦截（稍后 auto 唯一补齐）；实物列缺失/为 0/密度越界在宽松模式下依旧硬报错；提交前 `build_batch` 内 `assert_rows_complete` 未补齐即 `ListingValidationError`——宽松只在导入阶段，闸门零放松。
- **C 草稿增补**：`title_candidates` 三路径（构造校验、JSON 解析、序列化）全部 ≤255；旧 JSON 兼容性有专项测试。
- **D 测试**：分词/匹配 10、宽松模式+auto+硬拦截 17、title_candidates 7，共 34 新增；既有 111 全部原样通过。

## tests_executed

```
cd C:/Users/admin/Lotmi/lotmi-auto
./.venv/Scripts/python.exe -m pytest tests/listing -q   # listing 全量：83 passed
./.venv/Scripts/python.exe -m pytest                    # 仓库全量：145 passed
```

## test_results

- **全量 pytest：145 passed, 0 failed**（v1.2 增补前基线 111 全绿回归 + 新增 34）
- listing 目录：83 passed（基线 49 + 新增 34）

## deviations

1. `assert_rows_complete` 以字段**实际值**复核（而非照抄 pending_selection 标记）：用户/AI 补齐字段值即视为已选定，并刷新过期标记——比"标记驱动"更防呆（标记被外部清空/字段已填时仍能正确判定），语义与"提交前强制补齐"一致。
2. `auto_offer_id` 前缀对非 `[A-Za-z0-9_-]` 字符（含中文）归一为 `-` 并去首尾 `-`、空回落 `"B"`，保证总长恒 ≤50（平台硬约束）；批内唯一由 `fill_auto_offer_ids` 冲突跳号保证。
3. `TableRow.description_category_id/type_id` 类型注解放宽为 `int | None`（仅注解，strict 运行时断言与既有行为不变，既有测试零改动通过）。

## remaining_work

- WorkBuddy AI 侧组题落地：按图片特征调 `match_tokens` 选词块组合候选标题写入 `title_candidates`（代码侧契约已就绪，决策不在本仓库）
- 一图流表格模板样例（宽松列留空版）可在阶段 5 前补 `data/templates/`；属可选交付，未阻塞闸门
- 阶段 5/6 真实写升级与探针工作项与前报告一致（需单独批准），本轮无变化
