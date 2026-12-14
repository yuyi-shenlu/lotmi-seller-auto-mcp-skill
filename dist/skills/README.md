# Lotmi Seller Agent Skills

面向 Lotmi（与 Ozon 同源的俄语电商平台）卖家的一组 Agent Skills，符合开放的 [`SKILL.md`](https://agentskills.io/) 标准，可安装到支持该标准的 AI 助手（Claude Code、WorkBuddy、Cursor 等）。

## 技能清单

| 技能 | 作用 | 类型 |
|---|---|---|
| `lotmi-get-seller-info` | 读取卖家信息 | 只读 |
| `lotmi-list-products` | 分页读取商品列表，支持状态筛选 | 只读 |
| `lotmi-list-orders` | 分页读取订单/货件列表 | 只读 |
| `lotmi-get-dashboard` | 聚合店铺概览、商品、订单与关键指标 | 只读 |
| `lotmi-prepare-change` | 为写操作生成 dry-run 提议与确认令牌 | 写:dry-run |
| `lotmi-commit-change` | 写操作确认提交契约占位（默认禁写） | 契约占位 |
| `lotmi-title-generator` | 生成/诊断俄语商品标题，复用本店历史语料 | 独立工具 |

前 6 个与 MCP Server 的 `lotmi.*` 工具一一对应，通过本机 FastAPI 领域接口调用；第 7 个为独立的俄语标题生成工具。

## 安装

将所需技能目录复制到你的 AI 助手的 skills 目录，例如：

```bash
# Claude Code
cp -r lotmi-get-seller-info ~/.claude/skills/

# WorkBuddy
cp -r lotmi-get-seller-info ~/.workbuddy/skills/
```

安装后请审阅 `SKILL.md` 内容再启用。

## 前置条件与安全说明

- 前 6 个技能**不直连 Seller API、不持有密钥**，统一通过本机 FastAPI 服务（默认 `http://127.0.0.1:8000`）调用，需先部署并运行 [`lotmi-auto`](../../lotmi-auto/) 服务。
- 一期默认 Mock 数据模式，返回数据须标注「演示数据/Mock」，不得直接用于经营决策。
- `lotmi-prepare-change` 仅生成 dry-run 提议；`lotmi-commit-change` 为契约占位，默认返回 `E_DRY_RUN`，真实写能力需单独授权。
- `lotmi-title-generator` 为纯本地算法技能，无需 API 凭证。

## License

[MIT](../../LICENSE) © 2026 yuyi-shenlu
