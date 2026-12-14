# lotmi-title-generator

为 Lotmi（Ozon 同源）平台生成、诊断俄语商品标题，优先复用本店历史标题语料，输出可直接对接 lotmi-auto dry-run 链路的草稿 JSON。

- 符合开放 Agent Skill 标准，入口见 [`SKILL.md`](SKILL.md)。
- 纯本地算法技能，**无需 API 凭证**；`scripts/` 内为分词/词块匹配与校验脚本，`references/` 为规则与草稿 schema 参考。
- 铁律：实物数据（尺寸/重量/价格/VAT）不可臆造；标题 ≤255 字符；最终组题由 AI + 用户确认。
- 安装：复制本目录到 AI 助手的 skills 目录并审阅 `SKILL.md` 后启用。

License: MIT © 2026 yuyi-shenlu（见仓库根目录 `LICENSE`）。
