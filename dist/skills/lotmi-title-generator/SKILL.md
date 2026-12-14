---
name: lotmi-title-generator
version: "1.0.0"
display_name: "Lotmi 俄语标题生成器"
display_name_en: "Lotmi Russian Title Generator"
description: 为 Lotmi（Ozon 同源）平台生成、诊断与批量生成俄语商品标题。当用户给出商品图片、文字描述或表格，要求生成俄语标题/上品标题、复用店铺历史标题语料、诊断已有俄语标题、或输出可直接喂给 lotmi-auto dry-run 链路的草稿 JSON 时使用。核心原则：历史语料优先复用、图片只提可确认属性、标题 ≤255 字符、语料分词词块匹配辅助组题。
description_zh: 为 Lotmi（Ozon 同源）平台生成、诊断与批量生成俄语商品标题。支持图片/文字/表格输入、历史标题语料复用（分词+词块匹配）、标题校验与草稿 JSON 输出，与 lotmi-auto 上品链路无缝对接。
description_en: Generate, diagnose, and batch-generate Russian product titles for the Lotmi (Ozon-compatible) marketplace. Supports product image, text, and spreadsheet input; reuses the seller's own historical titles via tokenization and n-gram matching; validates titles; and outputs draft JSON compatible with the lotmi-auto dry-run pipeline.
agent_created: true
---

# Lotmi 俄语标题生成器

## 概述

为 Lotmi 平台（API 与 Ozon Seller API 同源，基址 `api-seller.lotmi.cn`）生成俄语商品标题。与通用标题生成器的根本区别：**先复用本店历史标题语料，再按图片特征补词**，而不是从零写标题。输出直接对接 `lotmi-auto` 的草稿 JSON（DraftItem schema），可进入已验收的 dry-run 上品链路。

三条铁律：
1. **实物数据不可猜**：尺寸/重量/价格/VAT 来自用户表格，标题只描述图片可确认的属性；不确定的属性标 `needs_review`，不臆造。
2. **标题 ≤255 字符**：schema 名义 500，但平台错误文案 255，一律按 255 保守执行。
3. **代码只做统计与匹配**：词块组合成最终标题的决策由本技能（AI）+ 用户确认完成，不自动提交。

## 工作流程

### 步骤 1：识别任务类型

| 用户意图 | 任务类型 | 执行路径 |
|---------|---------|---------|
| 给商品图片，要俄语标题 | 单品生成 | 步骤 2 → 3 → 4 → 5 → 6 |
| 给表格/多图，要批量 | 批量生成 | 逐条走单品生成，最后汇总草稿 JSON |
| 给已有俄语标题，问怎么样/怎么改 | 标题诊断 | 加载 `references/lotmi-platform-rules.md` → 按诊断清单逐项检查 → 改写 → 步骤 5 校验 |
| 只是要看历史语料/词块 | 语料查询 | 直接运行 `scripts/corpus_export.py`（步骤 2） |

### 步骤 2：拉取并匹配历史语料（每次生成必做）

运行桥接脚本（必须用 lotmi-auto 的 venv 解释器，凭据走 env，零写操作）：

```bash
# 2a. 导出历史标题语料（只读 API；列表接口若为货号会自动回退详情接口 /v3/product/info/list）
C:/Users/admin/Lotmi/lotmi-auto/.venv/Scripts/python.exe \
  "C:/Users/admin/.workbuddy/skills/lotmi-title-generator/scripts/corpus_export.py" \
  export --out C:/Users/admin/Lotmi/lotmi-auto/data/corpus/titles.txt

# 2b. 按图片关键词匹配词块（纯本地统计，无网络）
C:/Users/admin/Lotmi/lotmi-auto/.venv/Scripts/python.exe \
  "C:/Users/admin/.workbuddy/skills/lotmi-title-generator/scripts/corpus_export.py" \
  match --corpus C:/Users/admin/Lotmi/lotmi-auto/data/corpus/titles.txt \
        --keywords "куртка,женская,флис,зимняя,розовый" \
        --out matched.json
```

`--keywords` 为图片识别出的俄语关键词（步骤 3 的产出），逗号分隔。`matched.json` 返回命中词块（display/count/gram_size/examples），按词频降序——**高频词块是本店被验证过的搜索词，优先选用**。

语料缓存可复用：同一天多次生成时跳过 2a，直接 2b。用户要求刷新语料或新上品较多时重跑 2a。

### 步骤 3：识别图片 → 俄语关键词

用视觉能力识别：品类、颜色、材质、设计细节、适用人群/场景、规格标签。
- 只提取图中**可确认**的信息，不确定的属性（如材质成分、尺码表）标"待确认"进 `needs_review`，不臆造。
- 产出俄语关键词列表（名词优先，形容词其次），作为 2b 的 `--keywords` 输入。
- 关键词用**词首截断形式**也可命中（кружк → кружка），但尽量写完整词。

### 步骤 4：组题（按 `references/lotmi-platform-rules.md`）

优先级从高到低：
1. **history_reuse（整条复用）**：matched 词块的 examples 中存在与本图同款的历史标题 → 整条作主标题（仍须校验 ≤255 与违禁词）。
2. **词块组合**：从 matched 高频词块中选 4–8 个，按"品类词前置 → 属性词 → 颜色/材质 → 场景/人群"顺序连接，逗号+空格分隔，语料中没有的图片新词可插入（标 image_new）。
3. **从零组题**：语料无命中且无同款 → 按平台规则从零写（此时整单标 `needs_review`，用户必须终审）。

每件商品输出 1 条主标题 + 2–4 条备选（`title_candidates`，每条 ≤255）：主推版 / 搜索强化版（多属性词覆盖）/ 卖点强化版。

### 步骤 5：校验（每条标题必跑）

```bash
python "C:/Users/admin/.workbuddy/skills/lotmi-title-generator/scripts/validate_title_lotmi.py" "标题内容" --json
```

校验失败按报告修正后重试，最多 2 次；仍不通过时输出最佳版本并明确标注问题。纯标准库，任意 python3 可运行。

### 步骤 6：输出

**单品/批量展示**（给用户看）：

```
【主推标题】title_source=history_reuse｜132/255 字符｜Куртка для верховой езды женская, ...
【中文翻译】女式马术骑行夹克，……（每条俄语标题/描述下方必须附中文翻译注释）
【备选标题】1. ...（搜索强化） 2. ...（卖点强化）——每条备选同样附中文翻译
【词块来源】утепленная флисовая(freq=5)  леопардовый принт(freq=3)  ...
【风险提示】需复核项（类目/材质/尺寸来源）
```

**中文翻译硬性要求**：所有面向用户展示或写入草稿箱的俄语内容（主标题、每条候选标题、商品描述）都必须同时给出中文翻译，逐条对应；用户确认前看不懂俄语不算合格交付。草稿箱字段映射：`标题中文翻译` / `候选中文翻译`（JSON 数组，与候选标题逐条对齐）/ `描述中文翻译`。

**草稿 JSON**（对接 lotmi-auto dry-run 链路，schema 见 `references/draft-schema.md`）：
- 必填：`batch_id`、`source_template`、`items[]`（每项 `offer_id`（可占位，宽松导入会自动生成后对齐）、`name_ru`、`title_source`、`description_attribute`）
- 惯例：`review_status: "DRAFT"`、不确定项写入 `needs_review`、`title_candidates` 存备选；`title_candidates_zh` / `name_zh` / `description_zh` 存对应中文翻译（供草稿箱展示）
- 写出后可用 `workbuddy_bridge.load_drafts_from_file()` 载入验证结构合法性（lotmi-auto venv）

## 资源

- `references/lotmi-platform-rules.md`：Lotmi/Ozon 俄语标题规则、组题模板、诊断清单、违禁词
- `references/corpus-reuse.md`：语料分词/词块匹配原理与 title_source 标记规则
- `references/draft-schema.md`：草稿 JSON 字段说明（DraftItem 对齐）
- `scripts/corpus_export.py`：语料导出（只读 API，含货号回退详情接口）+ 词块匹配
- `scripts/validate_title_lotmi.py`：俄语标题校验（255 字符/重复词/违禁词/西里尔占比）

## 质量检查清单

生成完成后逐项确认：
- [ ] 标题 ≤255 字符（validator PASS）
- [ ] 每条俄语标题/候选/描述均附中文翻译，逐条对应无遗漏
- [ ] 优先复用了历史语料（history_reuse > 词块组合 > 从零），title_source 标记正确
- [ ] 核心品类词前置，无关键词重复堆砌
- [ ] 所有属性与图片可确认信息一致，未臆造材质/品牌/功效
- [ ] 无俄语违禁词/极限词/促销承诺
- [ ] 西里尔字母占比正常（validator 报警时修正语言混杂）
- [ ] 不确定属性已写入 needs_review，用户明确知晓
- [ ] 输出草稿 JSON 可被 load_drafts_from_file 正常解析
