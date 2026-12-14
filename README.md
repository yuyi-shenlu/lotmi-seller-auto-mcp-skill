# Lotmi Seller 自动化上品系统

> 面向 Lotmi（与 Ozon 同源的俄语电商平台）卖家的一体化上品工具链：从商品图片与资料生成**俄语标题 / 描述 / 属性草稿**，经人工在线确认后，由服务器**直连 Lotmi Seller API 真实上架**，并追踪发布结果。

项目同时包含一套只读的店铺自动化底座（MCP / Skill 集成）和一整套带安全约束的发布链路。**默认 `dry_run`，任何真实写都必须显式开启**，且对崩溃窗口、重复提交、失败定位做了专门设计。

---

## 核心能力

| 模块 | 说明 |
|---|---|
| **草稿生成** | 图片 / 文字 / 表格 → 俄语标题候选（历史语料复用优先）→ 属性补全 → 对齐草稿 schema；每条俄语内容附中文翻译注释 |
| **在线确认** | 网页草稿箱：待审核 / 已确认 / 已提交 / 已发布四个生命周期视图，字段可直接编辑、确认前校验必填项 |
| **直连发布** | 服务器侧 ingest 入库 → 网页确认 → 一次提交 → 轮询 `task_id` 至 `imported`，结果回写页面 |
| **发布安全** | 预检（类目属性 / 公网图床 / 额度）、写不重试、写意图落盘、崩溃后拒绝自动重发、`requery` / `recover` 人工兜底 |
| **只读底座** | 商品 / 订单 / 看板只读查询，Mock 与真实 API 双适配器，便于离线开发与测试 |
| **平台集成** | 提供 MCP server 与 Agent Skill，供 AI 助手查询店铺数据与执行受控变更 |

**当前状态**：发布链路已完成生产验证——真实提交返回 `HTTP 200` 并轮询至 `imported`，商品在卖家后台可见，服务器图床图片被 Lotmi 成功下载。

---

## 架构与链路

```
本机 (client/push_draft.py)
        │  SFTP/SSH 推送草稿 JSON + 图片（先传图片、最后 rename 草稿，原子落盘）
        ▼
server/inbox  ──(publisher 循环：每轮先 scan_inbox 再 process_pending)──▶  SQLite 草稿库
        │                                                                    │
        │                                                              网页确认 (FastAPI + 静态页)
        │                                                                    │ 点「发布」
        ▼                                                                    ▼
   ingest 归档(done/failed)                                            preflight 预检
                                                                             │
                                                                    LotmiClient (双 Header 鉴权)
                                                                             │ POST /v3/product/import
                                                                             ▼
                                                                   轮询 /v1/product/import/info
                                                                             │
                                                                    publish_runs 审计 + 页面回写
```

对外仅暴露一个带 Basic Auth 的只读页面端口与 `/uploads/` 图床路径；应用本体只监听本机回环地址，由 nginx 反向代理。

---

## 技术栈

- **语言**：Python 3.11+
- **Web**：FastAPI + uvicorn + Pydantic v2
- **HTTP / 测试**：httpx（`MockTransport`，测试全程不触网）+ pytest
- **存储**：SQLite（标准库 `sqlite3`）
- **部署**：systemd 单元 + nginx，install.sh / rollback.sh 一键脚本
- **集成**：MCP（stdio server）、Agent Skill（Markdown + Python 脚本）

---

## 目录结构

```
.
├── server/                    # 直连发布链路（主程序）
│   ├── app/                   # FastAPI 应用：config / store / ingest / payload /
│   │                          #   preflight / publisher / lotmi_client / options / main
│   ├── deploy/                # systemd 单元、nginx 配置、install.sh / rollback.sh
│   ├── tests/                 # 130 个测试（MockTransport，零真实写）
│   └── requirements.txt
├── lotmi-auto/                # 只读底座 + 草稿生成（145 个测试）
│   ├── app/                   # api / domains / governance / listing / integrations ...
│   ├── deploy/                # 运维与监听脚本
│   └── pyproject.toml
├── client/push_draft.py       # 本机 → 服务器草稿推送
├── skills/lotmi-title-generator/   # 俄语标题生成 Skill（归档副本）
├── workbench/listing-draft-box/    # 网页草稿箱前端源码
├── knowledge/                 # 需求 / 架构 / 评审 / 执行记录（过程文档）
└── .env.example               # 凭证配置模板（复制后填值，切勿提交真实值）
```

---

## 快速开始

> 所有测试通过 `httpx.MockTransport` 运行，**不需要真实凭证、不触网、零写操作**。

```bash
# 安装依赖
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r server/requirements.txt      # Windows
# 或: source .venv/bin/activate && pip install -r server/requirements.txt

# 运行测试
.venv/Scripts/python.exe -m pytest server/tests        # 期望 130 passed
cd lotmi-auto && .venv/Scripts/python.exe -m pytest    # 期望 145 passed
```

启动本地服务（默认 `dry_run`）：

```bash
cp .env.example .env            # 填入配置；真实凭证只放服务器环境文件，不进仓库
uvicorn app.main:create_app --factory --app-dir server --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000/healthz` 检查状态。

---

## 配置与安全

配置全部来自环境变量，凭证**不进仓库、不进日志、不进前端**。关键项见 `.env.example`：

| 变量 | 说明 |
|---|---|
| `LOTMI_CLIENT_ID` / `LOTMI_API_KEY` | Seller API 双 Header 凭证 |
| `LOTMI_PUBLIC_BASE_URL` | 图片公网基址（real 模式禁止回环/私网地址） |
| `PUBLISH_MODE` | `dry_run`（默认）或 `real`；仅字面量 `real` 放行写请求 |
| `LOTMI_DB_PATH` / `LOTMI_INBOX_DIR` / `LOTMI_UPLOADS_DIR` | 数据、收件箱、图床目录 |

**安全设计要点**

- `PUBLISH_MODE=dry_run` 时所有写请求被拦截，仅打印请求体，`write_calls=0`
- 写请求不自动重试（`max_attempts=1`），避免超时后重复提交
- 发写请求前先落 `state=submitting` 写意图；拿到 `task_id` 立即落盘；崩溃重启后**拒绝自动重发**，无 `task_id` 的转 `unknown` 供人工复核
- `requery` 只轮询绝不重发；`recover` 需人工填写理由并写入审计
- API Key 有 IP 白名单：调用来源 IP 必须在 Lotmi 卖家后台「允许网络」中登记，否则返回 `Api-Key is restricted to specific IP addresses`

> ⚠️ 部署到生产前，请先确认凭证文件的访问权限（仅服务账号可读），且**从未**提交到 Git。

---

## 部署

`server/deploy/install.sh` 完成 venv 创建、systemd 单元安装、nginx 配置、权限设置与自检；`rollback.sh` 用于回退。部署前请按实际环境修改端口、nginx 配置目录与 nginx worker 用户。

应用本体只绑定回环地址，由 nginx 反向代理并施加 Basic Auth 与限流；仅 `/uploads/` 路径免认证、只读提供图片。

---

## 文档

`knowledge/` 保存了完整的需求确认、架构演进、独立评审报告与执行记录，可作为设计决策的追溯依据：

- `requirements_design/task-card-*.md` — 任务卡与验收标准
- `requirements_design/architecture-*.md` — 架构基线与核心假设
- `execution_records/review-report-*.md` — 独立审查记录
- `execution_records/*publish*.md` — 试跑与真实发布记录

> 说明：部分执行记录含真实商品、offer_id 与业务数据，公开仓库请按需裁剪或脱敏。

---

## 已知限制

- 一期范围为 1–10 件试水，未实现库存开卖 / 改价 / 发货 / 客服
- 未设置单次发布件数硬上限，依赖人工控制
- 图床使用明文 HTTP + 非标端口，HTTPS 尚未启用
- `/healthz` 每次请求都会探测上游，生产高频调用需注意

---

## License

[MIT](LICENSE) © 2026 yuyi-shenlu

## MCP / Skill 社区收录

本项目的 MCP Server 与 Agent Skills 已按开放标准整理，可独立安装：

- **MCP Server**：见 [`server.json`](server.json)（官方 MCP Registry 元数据）
- **Agent Skills**：见 [`dist/skills/`](dist/skills/)（7 个符合 `SKILL.md` 开放标准的可安装技能）
- **上架清单与各社区提交步骤**：见 [`COMMUNITY_LISTING.md`](COMMUNITY_LISTING.md)

> 提示：这些工具面向 Lotmi 卖家场景，需配合本项目的 FastAPI 服务与 Lotmi 账号使用；一期默认 Mock / dry-run，写操作需单独授权。
