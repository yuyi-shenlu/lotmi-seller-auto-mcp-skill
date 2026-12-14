# lotmi-prepare-change

为写操作生成 dry-run 提议与确认令牌（写:dry-run）。

- 符合开放 Agent Skill 标准，入口见 [`SKILL.md`](SKILL.md)。
- 不直连 Seller API、不持有密钥；统一通过本机 FastAPI 服务（默认 `http://127.0.0.1:8000`）的领域接口调用。
- 输出统一信封 `{ok, data?, error?, request_id}`；一期默认 Mock，演示数据须标注。
- 安装：复制本目录到 AI 助手的 skills 目录（如 `~/.claude/skills/` 或 `~/.workbuddy/skills/`）并审阅 `SKILL.md` 后启用。

License: MIT © 2026 yuyi-shenlu（见仓库根目录 `LICENSE`）。
