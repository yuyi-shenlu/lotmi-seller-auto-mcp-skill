# Lotmi Skill 封装（阶段 3）

本目录每个子目录对应一个 `SKILL.md`，与 MCP 工具 `lotmi.*` 一一对应。

## 安装方式（人工操作，未自动安装）

将所需子目录复制到本地 skill 目录（例如 `~/.workbuddy/skills/`），再在 WorkBuddy 中启用。复制前请自行审阅内容。

## 安全约束

- Skill **不直连 Seller API、不持有密钥**，统一通过本机 FastAPI 领域接口调用；
- 所有输出为统一信封 `{ok, data?, error?, request_id}`；
- 一期默认 Mock，前端/返回数据须标注「演示数据/Mock」；
- `prepare_change` 仅 dry-run，`commit_change` 为契约占位，默认返回 `E_DRY_RUN`；
- 真实写能力须阶段 5 单独立项并经人工批准。
