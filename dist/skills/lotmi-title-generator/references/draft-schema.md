# 草稿 JSON 字段说明（对齐 lotmi-auto DraftItem）

产出路径：skill 生成草稿 JSON → `workbuddy_bridge.load_drafts_from_file()` 载入 → 宽松导入表格对齐 offer_id/类目 → build_batch → 闸门 → dry-run。结构非法会在载入时抛 `ListingValidationError`，输出前建议自校验一次。

## 顶层（DraftBatch）

```json
{
  "batch_id": "DRAFT-20261212-001",
  "source_template": "workbuddy-image-flow",
  "items": [ ...DraftItem... ]
}
```

| 字段 | 必填 | 说明 |
|------|------|------|
| batch_id | 是 | 批次号，自定义但批内唯一 |
| source_template | 是 | 来源标识，如 `workbuddy-image-flow` |
| items | 是 | DraftItem 数组 |

## DraftItem 字段

```json
{
  "offer_id": "AI-TRIAL-001",
  "name_ru": "Куртка для верховой езды женская, утепленная флисовая, ...",
  "title_source": "history_reuse",
  "description_attribute": {"id": 4191, "complex_id": 0, "values": [{"value": "<俄语商品描述长文本>"}]},
  "attributes": [],
  "images": [{"public_url": "", "upload_status": "pending"}],
  "review_status": "DRAFT",
  "needs_review": ["category", "material_fabric"],
  "issues": [],
  "source_ref": "jacket-1.png",
  "title_candidates": ["<备选1>", "<备选2>"]
}
```

| 字段 | 必填 | 校验 | 说明 |
|------|------|------|------|
| offer_id | 是 | 字符串 | 可先占位；宽松导入模式会自动生成（`AI-前缀-序号`）并在 build_batch 前对齐 |
| name_ru | 是 | ≤255 | 主标题（validator PASS 后填入） |
| title_source | 是 | 枚举 | `history_reuse` / `image_new` / `manual` |
| description_attribute | 是 | dict | 俄语长描述，挂在平台描述属性下（id 按目标类目复核）；values[].value 为长文本 |
| attributes | 否 | list | 其他类目属性草稿 `{id, complex_id, values[]}`，字典值未确定时留空并标 needs_review |
| images | 否 | list | `{public_url, upload_status}`；图床未跑时 public_url 留空、status=pending |
| review_status | 是 | 枚举 | 产出时恒 `DRAFT`；用户逐项确认后才可 CONFIRMED（非 CONFIRMED 禁入批次，硬拦截） |
| needs_review | 否 | list[str] | 待用户复核标签（如 category/material_fabric/size）；未清空禁 CONFIRMED |
| issues | 否 | list[str] | 已知问题备注 |
| source_ref | 否 | str | 来源引用（图片文件名+标注），便于追溯 |
| title_candidates | 否 | list[str] | 备选标题，每条 ≤255（三路径均校验）；旧 JSON 无此字段兼容 |

## 与表格行的分工

- **草稿（本 skill）**：name_ru、title_source、描述、属性草稿、候选标题
- **表格（用户填）**：实物数据 depth/width/height/weight/price/vat/单位/图片路径——AI 不可猜
- **宽松导入（一图流）**：offer_id/description_category_id/type_id 可留空（pending_selection），但**提交闸门前必须补齐**——宽松只在导入阶段

## 中文翻译字段（2026-12-12 用户要求：每条外文下方附中文翻译注释）

| 字段 | 必填 | 说明 |
|---|---|---|
| name_zh | 是 | name_ru 的中文翻译，逐条对应 |
| title_candidates_zh | 与候选对齐 | list[str]，与 title_candidates 按索引一一对应 |
| description_zh | 是 | 俄语描述的中文翻译 |

草稿箱写入映射：`标题中文翻译` / `候选中文翻译`（JSON 数组字符串）/ `描述中文翻译`。展示规则：任何俄语文本下方紧跟「译：中文」注释行；候选标题被「采用」时同步替换主标题翻译。硬性要求见 SKILL.md 步骤 6。
