# 历史语料复用：分词与词块匹配

## 原理

本店历史标题是被平台搜索验证过的词组合。俄语长标题是关键词堆叠，**2–3 词 n-gram 词块比单词更有用**（如 "утепленная флисовая"、"леопардовый принт" 是完整搜索意图）。

统计实现（已验收代码，位于 `C:/Users/admin/Lotmi/lotmi-auto/app/listing/drafting/title_corpus.py`，skill 脚本只是桥接调用）：

- **tokenize_titles(titles)**：标题去重 → `[\W_]+` 规范化切词（`\w` 覆盖西里尔字母）→ 词频 + 2/3 词词块统计；key 小写规范化，display 保留原形；每词块附 ≤3 条示例标题。
- **match_tokens(vocab, keywords)**：关键词同样规范化后与词块 key 做**子串匹配**（支持词首截断 кружк→кружка；多词关键词拼接命中 2/3 词词块）；结果按词频降序 → 词块长度升序 → key 升序稳定排序；同一词块只返回一次。
- **边界铁律**：代码只做统计与匹配，词块组合成最终标题由 AI 按图片特征选择 + 用户确认。

## title_source 标记规则

| 值 | 含义 | 使用条件 |
|----|------|---------|
| `history_reuse` | 整条复用历史标题 | matched 词块的 examples 中存在与本图同款标题；仍须过 validator |
| `image_new` | 词块组合 + 图片新词 | 高频词块为主骨架，语料没有的图片特征词插入 |
| `manual` | 手动兜底 | 用户明确给了标题文本，或语料零命中后从零组题（须标 needs_review） |

## 语料导出细节（corpus_export.py export 模式）

1. 走 lotmi-auto `build_client(Settings)` 只读拉商品列表（`export_title_corpus`）。
2. **货号检测回退**：若全部 name 无西里尔字母、无空格、≤16 字符（如 F-108）→ 列表接口拿不到真实标题，自动改调 `/v3/product/info/list` 详情接口（只读）提取俄语标题。
3. 结果缓存为文本文件（一行一个标题），同日复用，避免重复请求。

## 匹配结果使用方法（corpus_export.py match 模式）

输出 JSON：`[{token, freq, gram, examples, matched_keyword}]`。
- **freq 高的词块优先**（被验证的搜索词）；
- gram=2/3 的词块优先于单词（语义完整）；
- `examples` 用于判断是否有与本图**同款**的历史标题（→ history_reuse）；
- matched_keyword 显示命中的是哪个图片关键词，便于核对匹配是否误命中（子串匹配可能中词误命中，如 круж 命中 окружение——人工核一眼 display 合理性）。
