# 执行审查报告 LOTMI-LISTING-impl v1.2 增补（聚焦复核）

## 元信息

- **review_report_id**: `REVIEW-20261212-LISTING-IMPL-V12`
- **task_id**: LOTMI-LISTING-001
- **review_stage**: EXECUTION_REVIEW（v1.2 增补聚焦复核，阶段 1–4 基线已 PASS，111 测试基线不变）
- **author**: impl-reviewer-v12 Agent（与实现方零上下文共享，独立取证）
- **created_at**: 2026-12-12
- **架构基线**: v1.2（用户 2026-12-12 10:55 增补，PM 裁定随增补实现聚焦复核）

## 结论

**verdict**: PASS

**摘要**：亲跑全量测试 145 passed / 0 failed（tests/listing 83 通过），与报告自述完全一致；72+72+1 个点位全部通过，既有 111 基线零回归。代码抽查确认：①宽松模式仅限导入阶段，`assert_rows_complete` 确在 `build_batch` 组装 payload 前被调用（`batch_builder.py:70`），对三个补齐列按**实际值**复核，pending 行无法拼出合法 batch；②实物列（尺寸/重量/price/vat/单位/图片）与密度校验在 `strict=False` 下零放松（`schema.py:173-176,194-233`、`validator.py:51-63`）；③`title_corpus.py` 纯标准库、无网络/无 env/无依赖，只做统计匹配不做组题决策，符合 §5③ 边界；④`title_candidates` 构造/JSON 解析/序列化三路径均 ≤255 校验，旧 JSON 兼容；⑤复用层四文件 mtime（08:39–09:45）早于增量文件（11:00–11:04），零改动确认；⑥密钥扫描无泄漏；⑦无 scope_out 越界。发现项 2 LOW + 2 INFO，不阻塞验收。

## 亲跑测试证据

```
cd C:/Users/admin/Lotmi/lotmi-auto
./.venv/Scripts/python.exe -m pytest -q        # 145 点位全过（72+72+1），exit=0
./.venv/Scripts/python.exe -m pytest tests/listing -q  # 83 点位全过（72+11）
# 新增分文件实测：test_title_corpus 10 / test_lenient_import 17 / test_draft_candidates 7
# （grep -c '^def test_' 逐一核对 = 34，与自述一致）
```

## 抽查取证（文件:行号）

1. **提交闸门安全核心**：`app/listing/orchestration/batch_builder.py:67-71`——`build_batch` 第一行即调 `assert_rows_complete`，先于 payload 组装；`batch_gate.py:48-103` prepare/commit 仍直复用既有 ConfirmationGate，commit 顺序（approval_ref → verifier → allow_real_write → 闸门）未受增量影响。`validator.py:74-99` 硬闸门按字段实际值复核（offer_id 空串、两 id None 即拦截）并刷新过期标记；宽松导入→硬拦截→补齐放行全链路有测试（`test_lenient_import.py:166-211`，含标记被清空仍拦截的防呆用例 `:175`）。
2. **宽松模式边界**：`schema.py:64-68` 仅 offer_id/类目/type_id 三列可缺省；`schema.py:173-176` 实物列在 strict=False 仍进必填检查；`schema.py:194-233` 尺寸/重量/price/vat/单位/图片校验不分支；`validator.py:22,51-57` 密度与 old_price 校验对宽松行照常执行；非空非法 id 两模式均报错（`test_lenient_import.py:102`）。
3. **auto_offer_id**：`schema.py:309-344` 纯函数无随机/时钟，前缀归一化 + 长度截断恒 ≤50；`fill_auto_offer_ids` 冲突跳号保证批内唯一，补齐后从 pending_selection 移除（`schema.py:341-342`），与实际值复核语义一致。
4. **title_corpus**：`title_corpus.py:24` `[\W_]+`（UNICODE，\w 覆盖西里尔）切词；`:83-108` 语料去重保序、词频、2–3 词 n-gram、示例 ≤3（`:18,44`）；`:111-151` 关键词规范化子串匹配 + `(-count, gram_size, key)` 全序排序 + 跨关键词去重，确定性可复现（专项测试 `test_title_corpus.py:99`）。全文 grep 无 requests/urllib/socket/subprocess/environ/secret 命中。
5. **title_candidates 三路径**：构造校验 `draft_schema.py:79-82`；JSON 解析校验 `:177-180` 且旧 JSON 兼容（`raw.get("title_candidates") or []`，专项测试 `test_draft_candidates.py:94`）；序列化回传 `:117`。超长拒绝与旧草稿兼容均有测试。
6. **复用层零改动**：仓库非 git 管控，以 mtime 取证——`confirmation.py`（09:45）/`audit.py`（08:39）/`client.py`（09:23）/`base.py`（09:41）均早于全部增量文件（11:00–11:04）；且既有 111 基线测试零修改全绿（新增测试均为独立新文件）佐证。
7. **密钥扫描**：三个新增代码文件 + 新测试文件 grep 密钥/网络模式，无明文、无 env 读取、无网络调用。
8. **scope_out 核查**：增量代码无库存开卖、无自动提交接线；commit 仍需独立批准证据 + `ALLOW_REAL_WRITE`，本轮未动。

## 发现列表

| ID | severity | evidence | impact | retest_criteria |
|---|---|---|---|---|
| F-V12-1 | LOW | `batch_gate.py:66-103` 的 `commit_batch` 接受任意 `payload_items`，完整性校验只在 `build_batch`（`batch_builder.py:70`）——若调用方绕过 build_batch 直接以手工 dict 走 prepare/commit，pending 值可进入 payload | 实际风险极低：`build_batch` 是行→payload 唯一转换点，且 commit 仍需 approval 链与平台侧拒绝 None 类目兜底；属纵深防御缺口 | 阶段 5 前在编排集成测试中断言"未经 build_batch 的 payload 不得进入 commit_batch"（或将 assert_rows_complete 语义下沉到 BatchGate 入口） |
| F-V12-2 | LOW | `title_corpus.py:135` 子串匹配（`kw in key`）可能中词误命中（如 `круж` 命中 `окружение`）；词首截断场景 `startswith` 更精确 | 仅影响候选建议质量（供 AI/人工筛选），不影响任何闸门/提交路径 | 如组题命中率不理想，改为词首匹配或双模式并加测试 |
| F-V12-3 | INFO | `draft_schema.py:117` `item_to_dict` 对空 title_candidates 也回传空数组 | 无害，仅 prepare payload 多一空字段 | 无需处理 |
| F-V12-4 | INFO | 实现方自述 deviations 3 处（实际值复核 / 前缀归一化 / 注解放宽）逐条核实属实，均低风险且与"宽松仅限导入阶段"语义一致 | 无 | 无 |

## 验收判定

- 亲跑测试 145/145 通过（listing 83），与自述一致 ✅
- 闸门安全核心（宽松不放松提交前补齐）取证通过 ✅
- §5③ 边界（只统计匹配、不组题决策）取证通过 ✅
- 复用层零改动 / 密钥扫描 / scope_out 取证通过 ✅
- 2 LOW 均不阻塞，F-V12-1 建议纳入阶段 5 升级前置检查清单
