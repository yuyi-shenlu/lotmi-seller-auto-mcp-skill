# Lotmi MCP Server（阶段 3 接入契约）

- 协议版本：**2025-11-25 起步**（WorkBuddy 客户端支持矩阵待阶段 0 复核；若确认支持再评估 2026-07-28）。
- SDK：官方 `mcp` Python SDK（`FastMCP`）。
- 传输：默认 Streamable HTTP（单端点）；如需 stdio，可把 `server.main()` 中 `transport` 改为 `"stdio"`。
- 启动：`python -m app.integrations.mcp.server`
- 工具：`lotmi.get_seller_info` / `lotmi.list_products` / `lotmi.list_orders` / `lotmi.get_dashboard`（只读）；`lotmi.prepare_change`（dry-run）；`lotmi.commit_change`（契约占位，默认 `E_DRY_RUN`）。
- 所有工具输出统一信封：`{ok, data?, error?: {code,message,retryable,upstream_status}, request_id}`。
- 工具内部调用同一 `DashboardService`，**不直连 Seller API、不持有密钥**。
- 写能力需阶段 5 单独立项 + 人工批准；当前 `commit_change` 永不执行真实写。
