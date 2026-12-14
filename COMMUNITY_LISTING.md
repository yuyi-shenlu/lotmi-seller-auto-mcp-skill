# MCP / Skill 社区上架清单

> 仓库：`https://github.com/yuyi-shenlu/lotmi-seller-auto-mcp-skill`（public，MIT）
> 更新：2026-12-14　|　策略：仅免费渠道；付费加速与官方付费目录留作可选
>
> 说明：本清单区分两类动作——
> **【已备好】** = 物料已生成、可直接使用；
> **【需本人】** = 需你登录账号 / 填表单 / 授权，我无法代做（涉及你的身份与账号安全）。

---

## 上架资产与物料

| 资产 | 物料 | 状态 |
|---|---|---|
| MCP Server | `server.json`（已通过官方 schema 严格校验） | 已备好 |
| MCP Server 源码 | `lotmi-auto/app/integrations/mcp/` | 已在仓库 |
| Agent Skills ×7 | `dist/skills/`（frontmatter 全部合规） | 已备好 |
| 开源协议 | `LICENSE`（MIT） | 已备好 |
| 项目说明 | `README.md`（含社区收录段） | 已备好 |

统一填写文案（复制即用）：

- **名称**：Lotmi Seller Auto（MCP） / Lotmi Seller Agent Skills（Skill）
- **一句话描述**：Read-only MCP server and Agent Skills for Lotmi sellers — shop, products, orders, dashboard and Russian title generation, via a local FastAPI bridge.
- **分类**：E-commerce / Productivity / Developer Tools
- **标签**：`lotmi` `ozon` `ecommerce` `seller` `mcp` `agent-skills` `russian` `fastapi` `read-only`
- **仓库 URL**：`https://github.com/yuyi-shenlu/lotmi-seller-auto-mcp-skill`

---

## A. MCP Server 渠道

### A1. 官方 MCP Registry（首选，免费，发布即上线）

- 站点：`https://registry.modelcontextprotocol.io/`
- CLI：`mcp-publisher`（Go 二进制）；本机当前**未安装**，`npx`/`brew` 无现成包，需按官方发布页下载二进制到 PATH。
- 步骤：
  1. 安装 `mcp-publisher`（官方 GitHub Releases 下载对应平台二进制）。
  2. `cd` 到仓库根目录，`mcp-publisher validate`（`server.json` 已备好，预期通过）。
  3. `mcp-publisher login github` → 浏览器授权（**【需本人】**，命名空间 `io.github.yuyi-shenlu/*` 与你账号匹配）。
  4. `mcp-publisher publish`。
  5. 验证：`curl https://registry.modelcontextprotocol.io/v0/servers?search=lotmi-seller-auto`。
- 价值：发布后 Glama、GitHub MCP Registry、PulseMCP（待其恢复提交）会自动从官方 Registry 同步，一处发布多处可见。
- **【需本人】**：CLI 安装 + GitHub 浏览器授权。我可以远程协助命令，但授权登录必须由你完成。

### A2. mcp.so（免费人工审核）

- 提交页：`https://mcp.so/submit`
- 字段：项目类型选 **MCP Server**；Repository URL 填仓库地址；Name / 简述 / 分类 / 标签用上方统一文案；安装命令留空或填 README 链接。
- 选择 **Free（reviewed before publishing）**，不要选 $39 快速档。
- **【需本人】**：网页表单提交（无需付费）。

### A3. Glama（索引型，免费）

- 站点：`https://glama.ai/mcp/servers`
- 方式：通常 GitHub 抓取自动收录；也可在站内 "Add MCP Server" 提交仓库链接。
- 提交后在 A1 发布官方 Registry，Glama 会同步。
- **【需本人】**：如手动添加需网页登录。

### A4. mcpservers.org（策展目录，免费）

- 站点：`https://mcpservers.org/`
- 方式：网页表单提交公共仓库 URL + 名称 + 简述 + 安装方式 + LICENSE（MIT ✅）。
- **【需本人】**：网页表单。

### A5. ToolIndex（免费，多方式）

- 站点：`https://toolindex.org/`，CLI：`npx toolindex`
- 方式（任选）：网页表单 / GitHub PR / CLI：
  ```bash
  npx toolindex login            # 【需本人】浏览器授权
  npx toolindex template         # 生成 listing.json 模板
  npx toolindex new --file listing.json --submit
  ```
- 每条都人工审核。
- **【需本人】**：账号授权。

### A6. awesome-mcp-servers（GitHub Awesome List，免费）

- 仓库：`https://github.com/punkpeye/awesome-mcp-servers`
- 方式：在对应分类按字母顺序加一行，提 PR：
  ```
  - [Lotmi Seller Auto](https://github.com/yuyi-shenlu/lotmi-seller-auto-mcp-skill) - Read-only MCP server for Lotmi sellers: shop, products, orders and dashboard.
  ```
- **【需本人】**：需你的 GitHub 账号发 PR（我可代拟 PR 文案）。

### A7. Smithery（可选，需公开 HTTPS 端点）

- 站点：`https://smithery.ai/new`
- 要求：公开 HTTPS Streamable HTTP 端点 + OAuth。当前 MCP Server 是本地 stdio/HTTP 且依赖本机 FastAPI，**没有公开端点**，暂不满足。
- 结论：**暂缓**，除非后续部署公开网关。

---

## B. Agent Skill 渠道

### B1. agentskillsdir.com（免费，人工审核，约一周）

- 提交页：`https://agentskillsdir.com/submit`
- 字段：Public URL 填 `https://github.com/yuyi-shenlu/lotmi-seller-auto-mcp-skill/tree/main/dist/skills`（或仓库根）；Name 用 Lotmi Seller Agent Skills；描述/分类（Claude skills）用统一文案；联系邮箱填你的。
- 明确免费、不卖排名。
- **【需本人】**：网页表单提交。

### B2. AgentSkillsHub（免费标准队列 / 付费 48h 快速）

- 提交页：`https://agentskillshub.top/submit`
- 前置：README ✅、LICENSE ✅、**至少 10 stars 或活跃提交**——当前仓库新建、stars=0，标准队列可能受限。
- 选择 **标准免费队列**（不要选付费 Fast-Track）。
- 建议：等仓库积累少量 stars 后再提交，通过率更高。
- **【需本人】**：网页表单。

### B3. skills.sh（Vercel 生态，按安装量排名）

- 安装命令：`npx skills add yuyi-shenlu/lotmi-seller-auto-mcp-skill`
- 方式：基于公开 GitHub repo 收录，通常需要仓库被索引；可先确保 `dist/skills/` 下每个技能 `SKILL.md` 规范（已就绪）。
- **【需本人】**：如站点有提交入口需网页操作；否则靠自然索引。

### B4. claudeskillsgithub.com（人工精选）

- 方式：提交 GitHub URL + 说明 + 分类 + 联系方式；编辑会读 README、尝试安装、人工评估，不保证收录。
- 提示：README 完整、LICENSE 明确、有安装说明有利于通过（均已备好）。
- **【需本人】**：网页表单。

### B5. Anthropic 官方 Claude 目录（可选，需付费账户）

- 站点：`https://claude.ai/directory/manage`
- 前置：需打包成 Plugin（`.claude-plugin/plugin.json` + `skills/`）+ **付费 claude.ai 计划**（Pro/Max/Ultra 本人提交）；`claude plugin validate --strict` 通过。
- 当前选择"仅免费渠道"，**暂缓**；如日后要做，我可以先帮你生成 Plugin 结构并本地校验。
- **【需本人】**：付费账户登录提交。

---

## C. 提交顺序建议

1. **你先做 A1**（官方 MCP Registry）——一处发布，多个目录自动同步，性价比最高。
2. **A2 / A4 / B1 / B4** 网页表单，文案已备好，逐个提交即可。
3. **A6** GitHub PR（我可代拟 PR 正文）。
4. **B2** 等有 stars 后再投；**B3** 靠自然索引。
5. **A7 / B5** 需公开端点或付费账户，暂缓。

## D. 我需要你做的

- 安装 `mcp-publisher` 并完成 GitHub 授权（A1）——这是可读性最高的一步。
- 用浏览器打开 A2/A4/B1/B4 的提交页，按上文文案填写（我可逐步引导）。
- 提供你的联系邮箱（部分表单必填，我不会公开它）。

**我可以远程协助**：命令执行、文案填充、PR 正文、解析各站点反馈、排查 validate/审核失败。凡涉及你的账号登录、授权、付费、邮箱，都需要你本人操作。
