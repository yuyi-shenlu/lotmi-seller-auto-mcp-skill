# 架构文档 LOTMI-PUBLISH-DIRECT-001

## 元信息

- **doc_id**: `ARCH-LOTMI-PUBLISH-DIRECT-001-v1.2`
- **version**: `v1.2.1`（v1.2 基线 + 审查驱动的补丁，见变更日志）
- **status**: APPROVED（v1.2 基线已批准；v1.2.1 补丁不改技术栈/模块边界/暴露面）
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **owner**: architect（**本轮由 PM agent 代行**：独立架构师子代理因额度耗尽未能执行；事实来源均为 PM 已复核的实测与勘察）
- **reviewers**: execution_reviewer, human
- **created_at**: 2026-12-12T17:10:00+08:00
- **approved_at**: 2026-12-12（用户批准 v1.1 为基线；v1.2 为按用户审批意见的定向修订）
- **supersedes**: `architecture-LOTMI-PUBLISH-DIRECT-001-v1.md` v1.0（本机守护进程 + WorkBuddy 草稿表方案，已被用户决策推翻；其契约核对与实测结论继续有效）

---

## 1. 需求摘要

本机生成的草稿（标题 skill）上传到公司服务器；用户在服务器网页上确认/编辑（类目与 5 项必填属性全部下拉）；点「发布」后由服务器常驻进程**直连 Lotmi 写接口真实创建商品**（1–10 件试水），全链路**不经过任何项目安全闸门**；结果与失败原因回写记录。草稿存储从 WorkBuddy 草稿表迁到服务器自建存储。

成功后长什么样：本机 skill 出草稿 → `scp` 推到服务器 inbox → ingest 入库并在页面可见 → 用户选类目/属性、确认 → 点发布 → worker 预检 → `POST /v3/product/import` → 拿 `task_id` → 轮询 `/v1/product/import/info` → 页面显示逐项结果，成功置 PUBLISHED。失败可定位、不静默、不无限重试。

**在 §9 Step 0（服务器 IP 加白名单）完成前，不得声称可发布。**

---

## 2. 基线诊断依据（门禁 A — 强制章节）

### 诊断来源列表

| # | 来源 | 类型 | 关键发现 |
|---|------|------|---------|
| 1 | `knowledge/execution_records/diagnostic-h1h2h3-probe-20261212.md` | 探针记录 | 基址 `api-seller.lotmi.cn`；凭证有效；**Ozon 兼容假设证伪，应为 Lotmi 原生接口**；错误信封 `rpcStatus{code,message,details}`；鉴权失败是错误文本；白名单 IP `<LOCAL_PUBLIC_IP>/32` |
| 2 | `knowledge/execution_records/trial-listing-first-dryrun-20261212.md` | 试跑记录 | dry-run 全链路跑通，零真实写 |
| 3 | `knowledge/requirements_design/lotmi-api-console-facts.md` | 事实基线 | 285 接口；鉴权/限额/错误文本；写端点当时未核对 |
| 4 | `88676207/lotmi-swagger-parsed.json`（1,452,652 字节 ≈ 1.45 MB / 285 path） | **官方 OpenAPI 原始件** | 写端点契约唯一事实源（PM 已复核，见 §5.1） |
| 5 | `architecture-LOTMI-PUBLISH-DIRECT-001-v1.md` | 前版架构 | 写端点逐字段核对、6 项只读实测、14 条假设状态、`pytest -q` 145 全绿 |
| 6 | PM 复核实测（2026-12-12，只读） | 实测 | `/v1/seller/info` → `currency=CNY`、`country=CHN`；类目树 827 KB，`17036735`/`97672` **不存在**，`200000933`/`93137` 存在 |
| 7 | 服务器只读勘察（2026-12-12，SSH） | 实测 | Debian 12 / Python 3.11.2 / pip3 / nginx / systemd 252；8080、8090、9000 空闲；**磁盘仅剩 11G**；共享生产机（wantong.shop 等）；公网 IP `<SERVER_IP>`；pypi 200 |
| 8 | `HANDOVER.md` §5/§6/§8 | 交接文档 | 失败也必须标 DONE（否则无限重试）；数字读出可能是 float；`--stdin` 漏传会静默失败 |
| 9 | 代码事实 | 代码核验 | `ApiBase._request` 硬拦截 write；`create_product` 三处占位；`errors.normalize_response` 400 分支丢弃上游 details；`batch_builder` 三处与官方 schema 不符 |

### 核心结论

1. **「关个开关」不成立**：闸门与写实现是两道独立的锁——`BatchSubmitter.submit(unlocked=False)` 根本不触碰 client 写方法，而适配器 `create_product` 本身就是抛错占位。必须「不经过闸门 + 新建写通道」同时做。
2. **必须连草稿存储一起搬**：WorkBuddy 草稿表只能经本机客户端访问（宿主命名管道 IPC，沙箱路径也是本机内部代理 `spaceengine.agent-gateway.auth-proxy.local`）。服务器进程读不到草稿表，因此发布进程若在服务器上，存储必须自建——这与用户决策一致。
3. **四项数据缺口必须闭合**：类目占位值无效、目标类目 5 项必填属性无字段、币种 RUB 与账户 CNY 冲突、图片 URL 为 Mock 不可达。
4. **服务器是共享生产环境**：磁盘只剩 11G、80/443 已被现有站点占用，部署必须独立目录 + 独立端口 + 独立 systemd 单元，且不改动现有 vhost。

---

## 3. 架构总览

一句话：**服务器上跑一个只监听本机的 Web 应用（存储 + 确认前端 + API）加一个独立发布 worker；公网只暴露一个只读图片路径；本机通过 SSH 推草稿、通过 SSH 隧道看页面。**

```mermaid
graph TD
    L[本机 标题 skill<br/>生成草稿 + 图片] -->|scp over SSH| I[/srv/lotmi/inbox/]
    I --> G[lotmi-ingest<br/>校验入库 + 移图]
    G --> DB[(SQLite WAL<br/>/srv/lotmi/data)]
    G --> U[/srv/lotmi/uploads/]
    B[用户浏览器<br/>公网访问] -->|nginx :8090<br/>basic auth| A[lotmi-api<br/>FastAPI + 静态前端]
    A --> DB
    A -->|选项缓存| R[Lotmi 只读 API<br/>类目树/属性/历史商品/配额/币种]
    P[lotmi-publisher<br/>systemd 常驻] -->|轮询 publish_request| DB
    P -->|预检| R
    P -->|POST /v3/product/import| W[Lotmi 写 API]
    P -->|轮询 /v1/product/import/info| W
    P -->|结果/状态回写| DB
    U -->|nginx :8090 location /uploads/<br/>免认证只读| PUB[公网 / Lotmi 图片下载]
```

**暴露面设计（安全关键，用户 2026-12-12 拍板：页面公网可访问 + 口令）**：
- nginx 新增独立 server block 监听 **8090**：`location /uploads/` **免认证**、只读（GET/HEAD）、只允许图片扩展名、禁目录列表——Lotmi 要求图片无授权可达。
- 其余全部路径（页面 + `/api/*`）**强制 HTTP Basic Auth**（强随机口令，存服务器 `/etc/lotmi/htpasswd`，不进仓库），并配 `limit_req` 限制登录尝试频率。
- 应用本身只监听 `127.0.0.1:8000`，由 nginx 反代——应用不直接面对公网。
- 草稿上传走 SSH（scp），**不建公网上传 API**，从根上去掉第二个鉴权面。
- **遗留风险**：口令走明文 HTTP（见 H18），建议尽快为该端口上 HTTPS（自签或域名 + Let's Encrypt）。

---

## 4. 模块职责

| 模块 | 职责 | 输入 | 输出 | 状态 |
|------|------|------|------|------|
| `server/app/main.py` | FastAPI 应用：草稿 CRUD、选项、发布请求、健康检查；托管静态前端 | HTTP（仅 127.0.0.1） | JSON / HTML | 新增 |
| `server/app/store.py` | SQLite（WAL）访问层：草稿/图片/发布记录/选项缓存 | — | 行对象 | 新增 |
| `server/app/ingest.py` | 扫描 inbox：校验草稿 JSON、移图入库、生成公网 URL、失败留痕 | inbox 文件 | 草稿记录 | 新增；**运行时由 `lotmi-publisher` 循环每轮先调用 `scan_inbox` 驱动**（v1.2.1 明确），另提供 `python -m server.app.ingest` 手动补扫入口 |
| `server/app/lotmi_client.py` | Lotmi HTTP 客户端：双 Header、限流、429 退避、错误保真（`rpcStatus` 全量保留） | 请求 | 响应/错误 | 新增 |
| `server/app/options.py` | 下拉选项：类目树、类目必填属性、属性字典值、历史商品类目/属性值；带 TTL 缓存 | 只读 API | 选项 JSON | 新增 |
| `server/app/payload.py` | 按官方 schema 构建 `v3ImportProductsRequestItem`（不复制本地 `batch_builder`） | 草稿记录 | payload item | 新增 |
| `server/app/preflight.py` | 提交前预检（类目/必填属性/币种/图片可达/配额/长度/密钥有效期） | payload + client | 阻塞原因列表 | 新增 |
| `server/app/publisher.py` | 发布 worker：取请求 → 预检 → 写 → 轮询结果 → 回写；写不重试 | 草稿记录 | 发布记录 | 新增 |
| `server/app/static/index.html` | 在线确认前端（沿用既有交互语义 + 下拉联动） | — | 页面 | 新增（改造自 `workbench/listing-draft-box/frontend/index.html`） |
| `server/deploy/*.service` / `nginx-lotmi.conf` / `install.sh` | systemd 单元、nginx server block、安装与回滚脚本 | — | — | 新增 |
| `client/push_draft.py` | 本机侧：把草稿 JSON + 图片打包 scp 到 inbox | 草稿 | 文件 | 新增 |
| 本地 `lotmi-auto/` | **冻结**：闸门代码保留、145 测试不变；watcher 保留为 dry-run 演示 | — | — | 复用/冻结 |

---

## 5. 接口与数据契约

### 5.1 Lotmi 写端点（官方 swagger 已核实）

`POST https://api-seller.lotmi.cn/v3/product/import`（`ProductAPI_ImportProductsV3`，**create-or-update，`offer_id` 为幂等键**）
请求体 `{"items":[<v3ImportProductsRequestItem>]}`，≤100 件/批；响应 200 `{"result":{"task_id":<int>}}`；错误为 `rpcStatus{code,message,details}`；429 带 `Item-Retry-After`。

`v3ImportProductsRequestItem` 必填 14 项：`attributes, description_category_id, depth, dimension_unit, height, images, name, offer_id, price, type_id, vat, weight, weight_unit, width`
可选：`currency_code`（RUB/BYN/KZT/EUR/USD/CNY，**必须与账户币种一致否则报错**）、`barcode`、`old_price`（须 > price）、`primary_image`、`color_image`、`complex_attributes`、`promotions`、`pdf_list`、`geo_names`、`service_type`、`new_description_category_id`。**无顶层 `brand`**（品牌走 attribute id=31）。

字段类型要点：`price`/`vat` 是 **string**（vat ∈ {0, 0.05, 0.07, 0.1, 0.2, 0.22}）；`depth/width/height/weight` 是 int 且不得为 0；`description_category_id`/`type_id` 是 int64；`name` 错误码 `name_too_long` = **255**；`images` ≤30（传 `primary_image` 时 ≤29），JPG/PNG，公网可达**且无需授权**。

结果查询 `POST /v1/product/import/info {"task_id": <int>}`（task_id 必须 >0）
响应 `{"result":{"items":[{"offer_id","product_id","status","errors":[]}],"total":N}}`；`status ∈ {pending, imported, failed, skipped}`；`errors[]` 含 `code/message/state/level/description/field/attribute_id/attribute_name`——**官方错误码在 `errors[].code`（如 `all_image_failed`），不在 message**。

只读辅助端点（全部 POST）：`/v1/seller/info`（`company.currency`）、`/v1/roles`（`expires_at`）、`/v4/product/info/limit`（`daily_create/daily_update/total/quota_by_category`）、`/v1/description-category/tree {"language":"DEFAULT"}`、`/v1/description-category/attribute {description_category_id,type_id,language}`、`/v1/description-category/attribute/values {attribute_id,language}`、`/v3/product/list {filter,last_id,limit}`、`/v3/product/info/list {offer_id[],product_id[],sku[]}`（**真实标题/类目/属性在详情接口**）。

### 5.2 服务器侧 API 契约（应用仅监听 127.0.0.1:8000，经 nginx :8090 反代，Basic Auth 保护）

```
GET  /healthz                      -> {ok, db, lotmi_reachable, publish_mode}
GET  /api/v1/drafts?status=        -> [Draft]
GET  /api/v1/drafts/{id}           -> Draft（含 publish_runs 最近一条）
POST /api/v1/drafts/{id}           -> 更新可编辑字段（标题/描述/类目/属性/实物数据/价格/VAT）
POST /api/v1/drafts/{id}/confirm   -> 校验必填项（读记录值），通过置 CONFIRMED，否则 400 + 缺项列表
POST /api/v1/drafts/{id}/publish   -> 置 publish_request（幂等：已有未完成请求则返回同一请求），立即返回
GET  /api/v1/options/categories    -> 类目树（缓存）
GET  /api/v1/options/attributes?category_id=&type_id=  -> 该类目属性（含 is_required）+ 字典值
GET  /api/v1/options/history       -> 历史商品真实类目/属性值（缓存）
GET  /uploads/{name}               -> 由 nginx 直出（不经应用）
```

`Draft` 字段：`id, offer_id, name_ru, name_zh, title_source, title_candidates[], desc_ru, desc_zh, category_id, type_id, attrs{attribute_id: value}, depth_mm, width_mm, height_mm, weight_g, price, vat, currency, images[{name, public_url, sha256, bytes}], status(DRAFT|CONFIRMED|SUBMITTED|PUBLISHED), needs_review[], source, batch_id, publish_request, publish_result, created_at, updated_at`

### 5.3 存储表结构（SQLite，WAL）

- `drafts`：`id INTEGER PK, offer_id TEXT UNIQUE, name_ru, name_zh, title_source, title_candidates JSON, desc_ru, desc_zh, category_id INTEGER, type_id INTEGER, attrs JSON, depth_mm/width_mm/height_mm/weight_g INTEGER, price TEXT, vat TEXT, currency TEXT, status TEXT, needs_review JSON, source, batch_id, publish_request TEXT, publish_result TEXT, created_at, updated_at`
- `images`：`id PK, draft_id FK, filename, sha256 UNIQUE, bytes INTEGER, public_url, created_at`
- `publish_runs`：`id PK, draft_id FK, task_id INTEGER NULL, state(preflight_blocked|submitted|imported|failed|error), request_body JSON, response_body JSON, error_code, error_message, error_details JSON, items_result JSON, created_at, updated_at`
- `option_cache`：`key TEXT PK, payload JSON, fetched_at, ttl_seconds`
- `ingest_log`：`id PK, file, status, error, created_at`

### 5.4 草稿上传文件契约（本机 → 服务器）

`scp` 到 `/srv/lotmi/inbox/`：`<offer_id>.draft.json` + `<offer_id>.<n>.<ext>` 图片；**必须先写 `.tmp` 再 rename**（防 ingest 读到半截文件）；ingest 处理完移入 `/srv/lotmi/inbox/done/`（成功）或 `failed/`（留痕）。`offer_id` 唯一 → 重复推送为更新（幂等）。

---

## 6. 技术选型与理由

| 选型 | 理由 |
|------|------|
| FastAPI + uvicorn（服务器自建 venv） | 服务器全局无框架，pypi 可达；与本地技术栈一致，便于复用经验 |
| **两个 systemd 单元**：`lotmi-api` + `lotmi-publisher` | 发布 worker 崩溃/重启不影响页面；避免在请求线程里做长任务；`Restart=always` 自愈。**ingest 不单独起第三个单元/timer**（v1.2.1）：它是纯本地「文件→SQLite」操作、无外部依赖，由 publisher 循环每轮先扫一次即可，避免在共享生产机上多一个进程与失败面 |
| SQLite（WAL）+ 文件系统存图 | 1–10 件规模零运维；磁盘紧张时备份 = 拷两个目录；避免为试水引入 PostgreSQL |
| 页面公网可访问 + nginx Basic Auth + 限流（用户 2026-12-12 拍板） | 页面能触发真实上架，必须有口令；但应用只监听 127.0.0.1 由 nginx 反代，避免应用直接面对公网；图片路径单独免认证 |
| 草稿上传走 scp + inbox 扫描 | 复用已有 SSH，不建公网上传 API，从根上去掉鉴权面与暴力破解面 |
| 公网仅暴露只读图片路径（nginx 独立 server block，端口 8090） | Lotmi 要求图片无授权可达；不触碰 80 端口 staging vhost，隔离风险最低 |
| 服务器侧**重写** payload 构建，不复制本地 `batch_builder` | 本地版本有三处与官方 schema 不符且被 145 测试冻结；重写可避免「修正即破基线」与两端漂移 |
| 写请求不自动重试（`max_retries=0`） | 超时后重复提交风险高；`offer_id` 幂等只保证不重复创建，不保证失败原因可判定 |
| 错误全量保真（`rpcStatus` + `errors[].code`） | 「失败可定位」是硬验收项；本地 `normalize_response` 丢弃 details 的做法不可沿用 |
| 选项缓存 TTL 24h（类目/属性）、1h（历史商品） | 类目树 827 KB 不宜每次拉；下拉需要即时响应 |

---

## 7. 核心假设与最小验证（门禁 B — 强制章节）

| # | 假设 | 验证状态 | 探针/证据 | 风险 |
|---|------|---------|----------|------|
| H1 | `/v3/product/import` + 修正 payload 可被接受 | **unverified_minimal_probe** | 契约已逐字段核对官方 swagger（但契约核对 ≠ 实测通过）；见探针 P9（单件真实提交最终验证） | 中 |
| H2 | 服务器提供的公网图片 URL 能被 Lotmi 下载 | **unverified_high_risk** | 见探针 P1 | 高 |
| H3 | Lotmi 接受 **http + 非标准端口 8090** 的图片 URL | **unverified_minimal_probe** | 见探针 P1（同批对比 80 端口） | 中 |
| H4 | 服务器 IP `<SERVER_IP>` 加白后可调 Lotmi API | **unverified_minimal_probe** | 见探针 P2（需用户后台加白） | 高 |
| H5 | 历史商品记录 + 类目树/属性字典能提供类目与 5 项必填属性下拉选项 | **unverified_minimal_probe** | 见探针 P3 | 中 |
| H6 | 目标类目 5 项必填属性可由历史值/字典值/人工选择补齐 | **unverified_high_risk** | 见探针 P3（选类目后取 `is_required` 逐项确认来源） | 高 |
| H7 | 币种自动跟随账户（CNY）可正常提交 | verified（证伪 RUB） | `/v1/seller/info` 实测 CNY；预检填充 | 低 |
| H8 | 磁盘 11G 够支撑图片与数据 | **unverified_minimal_probe** | 见探针 P4（估算 + 清理策略） | 中 |
| H9 | 本机 → 服务器 scp + inbox ingest 通道可用 | **unverified_minimal_probe** | 见探针 P5 | 中 |
| H10 | 部署不影响现有站点与服务 | **unverified_minimal_probe** | 见探针 P6（部署前后对比） | 中 |
| H11 | 不传 `barcode` 可提交（FBP 未定） | **unverified_high_risk** | 单件试跑看平台是否强制 | 中 |
| H12 | `offer_id` 为幂等键，重复提交是更新 | verified_in_literature | 官方方法描述支持，本项目未复现 | 低 |
| H13 | nginx 主配置 include 了可放置新 server block 的目录（宝塔环境） | **unverified_minimal_probe** | 见探针 P7 | 中 |
| H14 | 页面访问方式 | **verified（用户拍板）** | 2026-12-12：公网可访问 + 口令（覆盖 v1.1 的 SSH 隧道方案） | — |
| H18 | 口令走明文 HTTP 的可接受性 | **unverified_high_risk** | 见探针 P8；缓解：强随机口令 + `limit_req` + 建议上 HTTPS | 中 |
| H15 | SQLite WAL 下 api 与 publisher 双进程并发写不冲突 | verified_in_literature | 1–10 件规模 + `busy_timeout`；高并发非本次目标 | 低 |
| H16 | `/v3/product/info/list` 详情含真实类目与属性值（可作历史选项来源） | **unverified_minimal_probe** | 见探针 P3 | 中 |
| H17 | systemd `Restart=always` + journald 足以覆盖崩溃自愈与日志留存 | verified_in_literature | Debian 12 systemd 252 | 低 |

### 最小探针计划

**P1（图片可达 + 端口）**：把一张测试图放进 `/srv/lotmi/uploads/`，无认证 `curl -I http://<SERVER_IP>:8090/uploads/<file>`（200 + `image/*` + 字节>0）→ 单件真实提交 → 查 `import/info` 是否 `all_image_failed`。成本 <30 分钟。成功=`status=imported` 且后台可见主图；失败=先换 80 端口路径方案，再评估 HTTPS/域名。

**P2（白名单）**：用户后台把 `<SERVER_IP>` 加入 API 密钥「允许网络」→ 服务器上跑一次只读 `POST /v1/seller/info`。成本 <10 分钟。成功=200 且无 `Api-Key is restricted to specific IP addresses`；失败=白名单未生效/需审核。

**P3（选项来源）**：服务器上只读拉 `/v3/product/list`（分页 `last_id`）+ `/v3/product/info/list` 取现有 42 件商品的 `description_category_id`/`type_id`/属性值；与类目树、目标类目 `is_required` 列表比对。成本 ≤20 分钟。成功=能凑出类目下拉 + 5 项必填属性的候选；失败=必填属性无来源 → 扩前端为必填手填。

**P4（容量）**：统计单件图片平均体积 × 预期件数 + 保留期，核对 11G 余量；定清理策略（已发布且超过 N 天的图片归档/删除）。成本 <10 分钟。

**P5（上传通道）**：本机 scp 一条草稿 + 一张图到 inbox → ingest 入库 → 页面可见。成本 <20 分钟。成功=草稿与图片 URL 正确；失败=编码/权限/半截文件问题（用 `.tmp` + rename 规避）。

**P6（隔离）**：部署前后各跑一次 `ss -tlnp`、`systemctl --failed`、现有站点 `curl -s -o /dev/null -w '%{http_code}' https://wantong.shop/ https://staging.wantong.shop/ http://<SERVER_IP>/`，对比一致。成本 <10 分钟。

**P7（nginx 落点）**：`nginx -T | grep -E 'include|server'` 确认可放置新 server block 的目录（宝塔为 `/www/server/panel/vhost/nginx/`）；`nginx -t` 通过后再 reload。成本 <10 分钟。

**P8（口令与传输）**：生成强随机口令写入服务器 `/etc/lotmi/htpasswd`（`htpasswd -B`）；用 `curl -u` 验证未授权返回 401、授权返回 200、`/uploads/` 免认证 200；连续错误口令触发 `limit_req` 限流。成本 <15 分钟。成功=401/200/200 三态正确且限流生效；失败=调整 `limit_req_zone` 或改应用层登录。

**P9（写端点实测，H1）**：`PUBLISH_MODE=real` 下单件提交（不传 `barcode`）→ 拿 `task_id` → 轮询 `/v1/product/import/info`。成本 <5 分钟。成功=返回 `result.task_id` 且轮询到 `status=imported`、后台可见商品；失败=按 `rpcStatus` 或 `errors[].code` 定位（`all_image_failed` 归 P1，`name_too_long` 等归 payload），**失败不重试**。

---

## 8. 影响文件范围

**服务器新增**（部署到 `/srv/lotmi/`，仓库内对应 `server/`）：
- `server/app/{main,store,ingest,lotmi_client,options,payload,preflight,publisher}.py`
- `server/app/static/index.html`
- `server/tests/{test_payload,test_preflight,test_publisher,test_ingest,test_options,test_api}.py`
- `server/deploy/{lotmi-api.service,lotmi-publisher.service,nginx-lotmi.conf,install.sh,rollback.sh}`
- `server/requirements.txt`（fastapi、uvicorn、httpx、pydantic、python-multipart）

**本机新增**：
- `client/push_draft.py` — 打包草稿 + 图片并 scp 到 inbox

**本机修改**：无（`lotmi-auto/` 冻结；145 测试基线不变）

**服务器不改动**：现有 nginx vhost、wantong.shop / staging 站点、宝塔面板、redis、java、VNC 等全部既有服务

---

## 9. 实施步骤

0. [ ] **Step 0（人类，阻塞）**：把 `<SERVER_IP>` 加入 Lotmi API 密钥白名单；生成强随机口令写入服务器 `/etc/lotmi/htpasswd`（P8）
1. [ ] Step 1：服务器建 `/srv/lotmi/{app,data,uploads,inbox,logs,venv}`，建 venv 装依赖；`nginx -T` 确认落点（P7）；**先只装 nginx 图片 server block（8090）**，`nginx -t` + reload，跑 P6 基线快照
2. [ ] Step 2：`store.py` 建表（WAL）；`lotmi_client.py`（错误保真 + 限流）；`/healthz`；跑 P2 确认白名单
3. [ ] Step 3：`ingest.py` + 本机 `push_draft.py`；跑 P5 打通上传。**ingest 由 `lotmi-publisher` 循环每轮先 `scan_inbox` 驱动（v1.2.1），不新增第三个 systemd 单元**；另留 `python -m server.app.ingest` 手动补扫
4. [ ] Step 4：`options.py` 三类选项 + 缓存；跑 P3 确认选项来源可用（尤其 5 项必填属性）
5. [ ] Step 5：前端（沿用交互语义 + 类目/属性联动下拉）+ 草稿 CRUD/confirm/publish 接口
6. [ ] Step 6：`payload.py` + `preflight.py`；`publisher.py` 以 `PUBLISH_MODE=dry_run` 跑通（预检 + 打印将要发送的 body，**零真实写**）
7. [ ] Step 7：装两个 systemd 单元；杀进程验证自愈；再跑一次 P6 证明未影响现有站点
8. [ ] Step 8：`PUBLISH_MODE=real` **单件真实提交**（不传 barcode），轮询到 `imported`，后台可见商品与主图；记录 P1/H11 结论
9. [ ] Step 9：人工制造一次失败（故意改错类目）验证「失败可定位且不重试」；然后放开到 10 件

---

## 10. 风险与回滚方案

| 风险 | 概率 | 影响 | 缓解/回滚 |
|------|------|------|----------|
| 服务器 IP 未加白名单 | 高（待用户操作） | 高 | Step 0 阻塞；worker 启动自检 `/v1/seller/info`，失败即拒绝发布并写明原因 |
| 图片不可达 / 端口不被接受 | 中 | 高 | P1 先自检；失败则改 80 端口路径方案（需备份 staging vhost）或上 HTTPS/域名 |
| 类目/属性错误导致商品建错 | 中 | 高 | 预检硬拦截（类目存在性 + 必填属性齐备）；先 1 件后 10 件；建错由后台人工下架 |
| 币种不符导致 400 | 低（已闭合） | 中 | 预检读账户币种填充 `currency_code` |
| 公网页面被他人访问 → 触发真实上架 | **中（用户选择公网暴露）** | **高** | nginx Basic Auth 强随机口令 + `limit_req` 限流 + 应用只监听 127.0.0.1 由 nginx 反代；**建议尽快上 HTTPS**（H18）；口令泄漏时立即改 `htpasswd` |
| 影响现有站点/服务 | 中 | 高 | 独立端口 + 独立目录 + 独立单元；P6 前后对比；`rollback.sh` 一键停单元 + 移除 server block |
| 磁盘 11G 写满 | 中 | 中 | P4 估算 + 清理策略；上传大小限制（`client_max_body_size`） |
| 写超时后重复提交 | 低 | 中 | 写不重试；`offer_id` 幂等 |
| 失败记录被无限重试 | 低 | 高 | 成功/失败/异常三路径都写 DONE 标记（历史踩坑） |
| 密钥 3 个月到期 | 低 | 高 | 预检调 `/v1/roles` 查 `expires_at`，临期在页面与日志告警 |
| Lotmi 限流 429 | 低 | 中 | 尊重 `Item-Retry-After`；1–10 件规模远低于 50 QPS |

**回滚**：`systemctl stop lotmi-publisher lotmi-api` → 零真实写；`rollback.sh` 移除 nginx server block 并 reload；本地 `lotmi-auto` 未改动，回滚到 watcher 即恢复原状。线上已建商品需在 Lotmi 后台人工下架（API 侧删除不在本次范围）。

---

## 11. 测试策略

- **单元（零真实 HTTP）**：`httpx.MockTransport` 覆盖 `lotmi_client`（200 / 400 rpcStatus / 429 / 鉴权错误文本）；`payload` 断言必填 14 项齐备、无顶层 `brand`、`currency_code` 跟随账户、`price/vat` 为 string、尺寸重量为正整数、`name` ≤255；`preflight` 六类阻塞原因各一条；`publisher` 状态机（预检拦截 / submitted / imported / failed）与「三路径都写 DONE」；`ingest` 半截文件与重复 offer_id 幂等。
- **集成（不发写）**：`PUBLISH_MODE=dry_run` 全链路演练，断言 `write_calls == 0` 且预检生效。
- **回归**：本地 `pytest -q` 保持 **145 全绿**（本地代码零改动）。
- **验收（真实）**：单件提交 → `import/info` 到 `imported` → 后台可见商品与主图 → 页面显示 task_id 与逐项结果 → 状态 PUBLISHED；随后人工制造一次失败验证可定位且不重试。

---

## 12. 验收标准

- [ ] 架构覆盖任务卡 scope_in 全部 6 项
- [ ] 每个模块有明确输入输出契约（§4/§5）
- [ ] 门禁 A：诊断来源 9 项非空且含本次实测与服务器勘察
- [ ] 门禁 B：18 条假设全部标记状态；未验证项均附最小探针计划（P1–P8）
- [ ] 写端点契约以官方 swagger 核实，payload 差异逐字段列出
- [ ] 页面公网可访问但强制 Basic Auth + 限流；图片路径免认证只读；应用不直接监听公网
- [ ] 服务器现有站点与服务未受影响（有 P6 证据）
- [ ] 本地 145 测试基线不破
- [ ] Step 0 未完成前不得声称可发布

---

## 变更日志

| 时间 | 版本 | 修改者 | 变更摘要 |
|------|------|--------|---------|
| 2026-12-12 | v1.0 | architect | 初版（本机守护进程 + WorkBuddy 草稿表）；写端点 swagger 契约核对与 6 项只读实测 |
| 2026-12-12 | v1.1 | architect（PM 代行） | 按用户决策改为**服务器整链路**：自建存储 + 服务器前端 + 服务器发布 worker；公网仅暴露只读图片路径；上传走 SSH；服务器侧重写 payload 构建；新增服务器侧假设 H13–H17 与探针 P1–P7 |
| 2026-12-12 | v1.2 | architect（PM 代行） | 用户批准 v1.1 为基线，并定向修订：页面访问方式由 SSH 隧道改为**公网可访问 + nginx Basic Auth + 限流**；新增 H18（明文 HTTP 口令风险）与探针 P8；风险表与验收标准同步修订 |
| 2026-12-12 | **v1.2.1（补丁，不改基线结构）** | architect（PM 代行） | 依据独立审查 `RR-LOTMI-PUBLISH-DIRECT-001-impl-01`：① 明确 ingest 的**运行时驱动方**——由 `lotmi-publisher` 循环每轮先 `scan_inbox` + 手动 CLI，**不新增第三个 systemd 单元**（§4/§6/§9 Step 3）；② 门禁 B 枚举订正：H1 → `unverified_minimal_probe`（新增探针 P9），H12 → `verified_in_literature`（原 `verified_in_schema` 非法枚举）；③ §2 swagger 体积订正为 1,452,652 字节。**未改技术栈、模块边界与暴露面** |
