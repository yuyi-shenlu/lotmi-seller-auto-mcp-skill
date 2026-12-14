# 交接文档：LOTMI-PUBLISH-DIRECT-001

- **doc_id**: `HO-LOTMI-PUBLISH-DIRECT-001-20261212`
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **updated_at**: 2026-12-12 GMT+8
- **架构基线**: v1.2.1（`knowledge/requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`，APPROVED）
- **工作流状态**: 复审 02 PASS → 2026-12-12 17:05 dry_run 部署 → 2026-12-14 09:12 白名单解除（新 Key）→ 09:39 dry_run 全链路演练（`write_calls=0`）→ **10:25 用户批准 real 单件上线成功**：`PUBLISHED`、task_id `<TASK_ID>`、product_id `7355522981`，Lotmi 成功下载服务器图片（H2/H3 通过），见 `real-publish-20261214.md`。**当前 `PUBLISH_MODE=real`，之后网页点发布均为真实写。**
- **retry_count**: 2（已达自动返工上限；本轮 PASS，无需第 3 轮返工；若部署后 P1–P9 暴露真实缺陷，升级人类决策而非自动返工）
- **责任人**: product_manager（部署已完成；待用户处理白名单阻塞后再跑 real 单件试跑）

---

## 1. 一句话现状

服务器侧「草稿入库 + 网页确认 + 直连 Lotmi 真实发布」代码已完成、两套测试全绿（server 130 / lotmi-auto 145）、独立复审 02 verdict=PASS。2026-12-12 17:05 完成 dry_run 部署并健康运行。2026-12-14 用户换用新 Key（`68ad57...ccc8`）后，**白名单硬阻塞解除**：服务器调用 `/v1/seller/info` 返回 200，`healthz.lotmi_reachable=true`。同日以同款历史商品 `YP-202` 的真实类目/实物值构建草稿 `AI-REHEARSAL-001`，**dry_run 全链路演练通过**：确认 200、预检全 200、图片公网 200、`write_calls=0`、零真实写。**real 单件试跑需用户书面批准后才能执行。**

---

## 2. 时间线（已完成）

| 阶段 | 结果 |
|------|------|
| 需求决策（用户） | 整条链路迁公司服务器；关项目安全闸门（真实写解锁）；属性全下拉并批准改前端；币种自动跟随；FBP 先不传 barcode；草稿生成留本地；公网访问 + 口令 |
| 架构 | v1.0（本机）→ v1.1/v1.2（服务器整链路，PM 代行架构师，独立架构师子代理 403 额度耗尽）→ **v1.2.1 补丁**（明确 ingest 由 publisher 循环驱动；门禁 B 枚举订正；swagger 体积订正） |
| 实现第 1 轮 | server 90 测试全绿；PM 核验发现 `desc_ru` 未作为 attribute 4191 提交 → 退回 |
| 返工第 1 轮 | `payload.py` 补 4191；server 95 / 本地 145 全绿 |
| **独立审查 01** | `review-report-LOTMI-PUBLISH-DIRECT-001-impl.md` → **REJECT**：门禁 A 通过、门禁 B 基本通过；HIGH×1（ingest 无运行时触发）、MEDIUM×5、LOW×6、INFO×5；亲自重跑 95/145 exit 0 |
| **返工第 2 轮** | H1/M1/M2/M3/M4/M5/L4 全修（详见 §4）；**server 130 passed / lotmi-auto 145 passed，均 exit 0（PM 已亲自复跑）** |
| 复审 02 | **已完成，verdict=PASS**（2026-12-12，子代理 `execution_reviewer_02`）。产物 `review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md`；CRITICAL/HIGH/MEDIUM/LOW 全 0、INFO×6；门禁 A/B/C 通过；H1+M1–M5+L4 逐条验证通过；亲测 server 130 / lotmi-auto 145 均 exit 0。实现阶段验收通过，状态转 WAITING_APPROVAL |

---

## 3. 下一步（按顺序）

1. ~~派独立复审~~ **已完成**：复审 02 verdict=**PASS**，产物 `knowledge/execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md`（2026-12-12）。实现阶段验收通过。
2. **用户决策若干件事**（见 §7 / 复审报告 D1–D5）：件数上限、HTTPS、nginx 落点、以及是否批准部署。
3. ~~人类 Step 0：Lotmi 卖家后台把 `<SERVER_IP>/32` 加入 API 密钥「允许网络」~~ **2026-12-14 已完成**（用户换用新 Key 后服务器读接口 200）。
4. ~~部署 + dry_run 真草稿跑通（断言 `write_calls=0`）~~ **2026-12-14 已完成**（见 §11）。
5. **下一步：用户书面批准 real 单件试跑** → 满足架构 §10 六条件 → 切 `PUBLISH_MODE=real` → 单件提交（不传 barcode）→ 轮询 `imported` → 后台可见商品与主图（P1/P9）。
6. 补跑探针 P1–P9（架构 §7）中尚未记录的项，尤其是 P1（图片真实下载）只能在 real 时验证。

---

## 4. 第 2 轮返工改了什么（审计要点）

| 审查项 | 修法 | 位置 |
|--------|------|------|
| H1 ingest 无运行时触发 | `Publisher.run_once()`：每轮先 `scan_inbox()` 再 `process_pending()`；`run_forever` 改调 `run_once`；ingest 单文件异常放宽到 `Exception` 并继续；新增 `python -m server.app.ingest` 手动补扫。**未新增第三个 systemd 单元/timer/cron**（架构 v1.2.1 定） | `server/app/publisher.py:526-546`、`server/app/ingest.py:211/239/255` |
| M1 崩溃窗口重复提交 | 发写请求前先落 `state=submitting` 写意图；拿到 `task_id` 立即落盘；重启后命中未收口运行 → **拒绝自动重发**：有 task_id 只续轮询，无 task_id 转 `unknown`（页面可见「结果未知，需人工复核」）；`_finish` 先写 DONE；`list_drafts_with_open_runs` 做崩溃恢复扫描 | `server/app/publisher.py:33/40/126/161/260/310/440/520` |
| M2 SUBMITTED 卡死 | 新增 `POST /api/v1/drafts/{id}/requery`（只轮询、绝不重发）与 `/recover`（无 task_id 时人工填理由重新发布，理由写入 `publish_runs` 审计）；前端 SUBMITTED 卡片加两个按钮 | `server/app/main.py:221-240`、`static/index.html` |
| M3 公网基址默认回环 | `is_non_public_host()` + `image_base_not_public`：real 模式阻塞 127.0.0.1/localhost/10./172.16-31./192.168./::1，dry_run 仅告警；`install.sh` 同校（只校验不打印值） | `server/app/preflight.py:283-349`、`server/deploy/install.sh:28-71` |
| M4 保存清空非必填属性 | `update_draft` 的 attrs 改为**合并**（ingest 带入的可选属性含显式 4191 不丢）；前端清空仍生效 | `server/app/main.py:165-169` |
| M5 报告不如实 | 实现报告补「第 2 轮返工」章节；L3 措辞订正；I5 演练重跑（attributes 4→5 含 4191、item 15 字段、`write_calls=0`） | `implementation-report-LOTMI-PUBLISH-DIRECT-001.md` |
| L4 push_draft 原子性 | 远端路径 `shlex.quote`；**先 rename 图片、最后 rename 草稿 JSON** | `client/push_draft.py:119-124` |
| L1/L2 | 架构 v1.2.1 订正：H1→`unverified_minimal_probe`（+探针 P9）、H12→`verified_in_literature`；swagger 体积 1,452,652 字节 | 架构文档 |

未修（有意）：**L5**（`/healthz` 每次请求都打上游）记为已知问题；**件数上限**未加（安全敏感，等用户决定）。

---

## 5. 代码资产

**服务器侧（仓库 `server/`，部署目标 `/srv/lotmi/`）**
- `app/main.py` — FastAPI（仅 127.0.0.1:8000）；路由：`/healthz`、草稿 CRUD `/api/v1/drafts*`、`confirm`/`unconfirm`/`publish`/`requery`/`recover`、`/api/v1/options/{categories,attributes,history}`、`/` 托管前端
- `app/store.py` — SQLite WAL（drafts/images/publish_runs/option_cache/ingest_log）
- `app/ingest.py` — 扫 inbox：校验、移图、生成公网 URL、失败留痕、done/failed 归档；CLI 入口
- `app/payload.py` — 官方 `v3ImportProductsRequestItem` 构建（14 必填、无顶层 brand、price/vat 字符串、描述走 4191、不传 barcode）
- `app/preflight.py` — 账户币种、类目、必填属性、额度、密钥有效期、公网图片基址、图片探活
- `app/publisher.py` — 发布 worker：scan_inbox → 预检 → 写意图 → `POST /v3/product/import`（**不重试**）→ 轮询 `/v1/product/import/info` → 回写；状态机 `preflight_blocked/submitting/submitted/imported/failed/error/dry_run/unknown/manual_recovery`
- `app/lotmi_client.py` — 双 Header、限流、429 退避、错误保真（`rpcStatus`）；`max_attempts = 1 if is_write`
- `app/options.py` — 类目树/类目属性/属性字典/历史商品选项 + TTL 缓存
- `app/config.py` — 全 env；`PUBLISH_MODE` 默认 `dry_run`，仅字面量 `real` 放行
- `app/static/index.html` — 在线确认前端（选项卡、字段展开、候选标题、标记已确认校验、发布按钮反馈、俄语内容中文注释、类目/属性下拉）
- `deploy/` — `lotmi-api.service`、`lotmi-publisher.service`（均 `User=www-data`、`EnvironmentFile=/etc/lotmi/lotmi.env`、`Restart=always`）、`nginx-lotmi.conf`（8090；仅 `/uploads/` 免认证只读，其余 Basic Auth + limit_req）、`install.sh`、`rollback.sh`
- `tests/` — 130 个用例（payload/preflight/publisher/ingest/options/api/push_draft）

**本机侧**
- `client/push_draft.py` — 草稿 + 图片 scp 到 `/srv/lotmi/inbox`（先 `.tmp` 后 rename）
- `lotmi-auto/` — **冻结零改动**，145 测试基线

**知识库文档**
- 任务卡：`requirements_design/task-card-LOTMI-PUBLISH-DIRECT-001.md`
- 架构：`requirements_design/architecture-LOTMI-PUBLISH-DIRECT-001-v1.2.md`（v1.2.1）
- 审查 01：`execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl.md`（REJECT，已返工）
- 审查 02：`execution_records/review-report-LOTMI-PUBLISH-DIRECT-001-impl-02.md`（**PASS，实现阶段验收通过**）
- 实现报告：`execution_records/implementation-report-LOTMI-PUBLISH-DIRECT-001.md`
- 基线证据：`execution_records/diagnostic-h1h2h3-probe-20261212.md`、`execution_records/trial-listing-first-dryrun-20261212.md`、`requirements_design/lotmi-api-console-facts.md`、`88676207/lotmi-swagger-parsed.json`、根目录 `HANDOVER.md`

---

## 6. 部署步骤（**每一步都需用户先单独确认**）

前置：用户已完成 Lotmi 白名单 `<SERVER_IP>/32`；已人工生成服务器 `/etc/lotmi/lotmi.env`（`LOTMI_CLIENT_ID`/`LOTMI_API_KEY`/`LOTMI_PUBLIC_BASE_URL=http://<SERVER_IP>:8090`/`PUBLISH_MODE=dry_run`）与 `/etc/lotmi/htpasswd`（`htpasswd -B`）。**凭证只进服务器 env，不进仓库/日志/前端。**

1. 勘察复核：`ss -tlnp` 确认 8090、**8000（应用默认端口，勘察未确认是否空闲）**、`systemctl --failed`、现有站点状态码 → 存基线快照（探针 P6）
2. `nginx -T` 确认落点（宝塔在 `/www/server/panel/vhost/nginx/`；`install.sh` 默认 `/etc/nginx/conf.d`，可 `NGINX_CONF_DIR=` 覆盖）→ 确认 `limit_req_zone` 所在文件已 include 进 `http{}`（P7）
3. `sudo bash server/deploy/install.sh`（建 `/srv/lotmi/*`、venv + 依赖、两个 systemd 单元、nginx server block；**只拷 `app/` 与 `requirements.txt`，不拷测试**）
4. `nginx -t && systemctl reload nginx`；`systemctl enable --now lotmi-api lotmi-publisher`
5. 验证（探针 P8）：未授权 401 / 授权 200 / `/uploads/` 免认证 200 / 连续错口令触发限流
6. `scp` 一条真草稿 + 图 → 页面可见（P5）→ 确认 → `dry_run` 发布，断言 `write_calls=0`
7. 切 `PUBLISH_MODE=real`，**单件**提交（不传 barcode）→ 拿 `task_id` → 轮询到 `imported` → 后台可见商品与主图（P1/P9）
8. 制造一次失败，验证可定位、不重试、不静默
9. 部署前后对比：`ss -tlnp`、`systemctl --failed`、wantong.shop / staging.wantong.shop / `http://<SERVER_IP>/` 状态码一致（P6）

回滚：`server/deploy/rollback.sh`（停/禁单元、移除 nginx conf、reload）；数据目录 `/srv/lotmi/{data,uploads}` 保留。

---

## 7. 待用户决定 / 人类阻塞项

1. ~~**Lotmi 后台加白** `<SERVER_IP>/32`~~ **2026-12-14 已解除**（新 Key 生效；旧 Key 尾号 9249 即使加白仍 403，已弃用）
2. **真实写件数上限**：`process_pending` 会处理全部已确认草稿，代码无上限，而授权只 1–10 件。是否加配置上限（如单次/单日 ≤10），还是纯人工把关？
3. **HTTPS**：8090 目前是明文 HTTP + Basic Auth（H18），建议尽快上（自签或域名 + Let's Encrypt）
4. **nginx 落点**：宝塔目录 vs `/etc/nginx/conf.d`；以及 `limit_req_zone` 的 include 位置
5. **正式部署本身**：属影响外部系统的动作，需用户明确确认后才执行
6. **服务器上重跑测试**：`install.sh` 不部署 tests，需手工拷 `server/tests` 并装 pytest（L3）
7. **磁盘**：仅剩 11G，代码无清理逻辑（P4 估算 + 定清理策略）
8. 8090 端口与图片 URL 形态（http + 非标准端口）能否被 Lotmi 下载 → H2/H3，只能真跑验证

---

## 8. 已知问题 / 风险

- 复审已 PASS，但**Step 0（服务器 IP 加白）完成前仍不得声称可发布**（架构 §1 末句 + 复审 02 §10）
- `/healthz` 每次请求都打上游（L5，已知，未修；外部监控别高频探）
- 前端 JS 无自动化测试；nginx/systemd/install/rollback 无自动化验证——只能靠部署后探针
- `offer_id` 是幂等键（create-or-update）：重复提交不会多建商品，但会覆盖线上数据，所以 M1 做了"重启不重发"
- 图片 URL 依赖 `LOTMI_PUBLIC_BASE_URL` 正确；real 模式已阻塞回环/私有段，但**公网可达性只能部署后验证**
- 服务器共享生产环境（wantong.shop / staging / 宝塔 / redis / java / VNC），禁止动现有站点与 80 端口 vhost

---

## 9. 工程注意事项（踩坑）

- 测试命令（Windows Git Bash）：`cd C:/Users/admin/Lotmi && ./lotmi-auto/.venv/Scripts/python.exe -m pytest server/tests`；本地：`cd lotmi-auto && ./.venv/Scripts/python.exe -m pytest`。**不要叠 `-q`**：`server/pytest.ini` 与 `lotmi-auto/pyproject.toml` 都带 `addopts=-q`，叠加成 `-qq` 会吞掉汇总行。
- venv 路径是 `lotmi-auto/.venv`（不是仓库根的 `.lotmi-auto`）。
- 凭证文件在项目根（`api-key.env`、`公司服-root.env`），**不得打印、不得入库、不得拷到服务器**；服务器凭证走 `/etc/lotmi/lotmi.env`。
- 写请求传输失败/超时**绝不自动重试**；结果未知一律进 `unknown` 交人工。
- ingest 现在由 `lotmi-publisher` 循环驱动；若 publisher 没跑，草稿不会入库（排查第一步看 `systemctl status lotmi-publisher` 与 journalctl）。
- 本机 `lotmi-auto/` 已冻结：任何改动都会破 145 基线。
- 审查子代理额度此前出现过 403 耗尽；派发失败属流程偏差，需在任务卡记录，不要伪造审查结论。

---

## 10. 部署执行记录（2026-12-12 17:00–17:10，用户确认部署后）

**结论**：dry_run 部署完成、服务健康；**唯一硬阻塞 = Lotmi 白名单未生效**。全程零真实写请求。

### 用户部署前决策（本次会话）
- 应用端口：8000→**8100→最终 18100**（见下）；nginx 落点：**宝塔目录** `/www/server/panel/vhost/nginx/`；件数上限：**暂不决定，先 dry_run**。

### 部署中发现的现场差异（与基线/勘察不同，已处置）
| 项 | 基线/勘察 | 现场实测 | 处置 |
|----|----------|---------|------|
| 应用端口 8000 | 任务卡称空闲 | 被 SillyTavern（node，`/opt/SillyTavern`，运行4天）占用 | 改 8100 |
| 端口 8100 | 上次勘察空闲 | 部署时被 astrbot 的 `/opt/cbc-openai/gateway.py` 抢占（动态网关，导致 uvicorn `Errno 98` crash-loop） | 改 **18100**（高位冷门，三确认 FREE） |
| nginx 管理 | 假设 systemd `systemctl reload nginx` | 宝塔 nginx 无 systemd 单元，用 `/etc/init.d/nginx`（PID 存在） | install.sh / rollback.sh 改为按可用性选 reload 方式（systemd→init.d→`nginx -s`） |
| nginx worker 用户 | 假设 www-data | 宝塔为 `www`；htpasswd 设 root:www-data + /etc/lotmi 700 导致 `www` 读不到 → Basic Auth 500 | install.sh 加自动探测 worker 用户并设 chgrp/chmod；当场修为 /etc/lotmi 750 root:www、htpasswd 640 root:www |
| 脚本换行 | — | Windows 上传的 .sh 为 CRLF，`set -euo pipefail\r` 报 `invalid option name` | 上传后服务器端 `sed -i 's/\r$//'` |

### 已改代码/部署件（均本地 + 服务器同步，本地 `pytest server/tests` 130 passed 复核未破基线）
- `server/app/main.py`、`server/deploy/lotmi-api.service`、`nginx-lotmi.conf`、`install.sh`、`rollback.sh`：端口 8000→18100、nginx reload 兼容、worker 用户自适应权限。
- 对外端口仍 **8090** 不变；应用仅监听 `127.0.0.1:18100`。

### 服务器前置文件（人工凭证，不入库）
- `/etc/lotmi/lotmi.env`（600 root:root，8 键）：`LOTMI_CLIENT_ID`/`LOTMI_API_KEY` 取自本地 `api-key.env`；`LOTMI_PUBLIC_BASE_URL=http://<SERVER_IP>:8090`；`PUBLISH_MODE=dry_run`。凭证经内存流式写入，未回显/未落本地中转。
- `/etc/lotmi/htpasswd`（640 root:www）：用户 `lotmi`，bcrypt 强随机口令（口令已当场交用户保存，**不记入文档**）。

### 部署后探针实测
- **P8 口令三态**：未授权 401 ✓ / 正确口令 200 ✓ / 错口令 401 ✓；`/uploads/probe.png` 免认证 200 image/png ✓、非图片 404 ✓。
- **P5 + H1 运行时触发**：草稿放入 `/srv/lotmi/inbox` 后约 10s 被 publisher 循环自动 `scan_inbox` 入库，归档 `done/`，API 可见（DRAFT_COUNT 1）✓。测试草稿已清理（remaining drafts 0）。
- **P6 隔离**：wantong.shop 200、IP 根 200（staging 从服务器本地 curl 为 000，部署前后一致，属其自身问题）；端口新增 8090/18100；failed units 仍 3 个（astrbot/rc-local/redis），未增加。
- **失败可定位**：confirm 阶段加载类目属性遇白名单 403，明确报出接口与错误码、草稿保持 DRAFT、未发写 ✓。

### 唯一硬阻塞：Lotmi API 白名单未生效（需用户处理）
- 三通道确认服务器出口 IP = `<SERVER_IP>`（ifconfig.me / api.ip.sb / socket 到 api-seller.lotmi.cn）。
- `POST /v1/seller/info` → `HTTP 403 rpcStatus{code:7, message:"Api-Key is restricted to specific IP addresses"}`。
- 与用户"D1 已过白"矛盾。可能原因：加白 IP 非此出口、CIDR 写法不符、密钥「允许网络」未保存/未生效、或加到了别的密钥上。**请用户在 Lotmi 卖家后台核对该 API 密钥的「允许网络/IP 白名单」确实包含 `<SERVER_IP>/32` 并已保存生效**，完成后回报，再继续 dry_run 全链路预检与 real 单件试跑（P9）。

### 当前服务状态
- `lotmi-api.service` active（uvicorn 127.0.0.1:18100）、`lotmi-publisher.service` active；`healthz` = `{"ok":true,"db":true,"lotmi_reachable":false,"lotmi_error":"...403...","publish_mode":"dry_run"}`。
- 页面：公网 `http://<SERVER_IP>:8090/`，Basic Auth 用户 `lotmi`（口令见用户保存记录）。
- 回滚：`cd /srv/lotmi/src && NGINX_CONF_DIR=/www/server/panel/vhost/nginx bash deploy/rollback.sh`（注意 rollback.sh 已从本地同步修复版，服务器 `/srv/lotmi/src/deploy/rollback.sh` 为修复后 LF 版本）。

---

## 11. 白名单解除 + 真实商品 dry-run 演练（2026-12-14 09:04–09:40）

**结论**：白名单硬阻塞已解除，dry_run 全链路演练通过，零真实写。完整记录见 `trial-listing-rehearsal-20261214.md`。

### 白名单排查要点（新会话若再遇 403 code=7）
- 服务器对 Lotmi 的真实源 IP：`<SERVER_IP>`（socket 直连 `api-seller.lotmi.cn:443` 的 `getsockname()` 为权威证据）。
- 旧 Key（API_KEY 尾号 **9249**）加白后仍 403；用户换用**新 Key**（`68ad57...ccc8`，CLIENT_ID 不变）后服务器探测 HTTP 200。结论：问题在密钥本身的允许网络配置，不在出口 IP。
- 本机公网 IP 已变为 `<LOCAL_PUBLIC_IP>`（旧记录 `<LOCAL_PUBLIC_IP>` 失效），本机探测不能作为白名单判据。
- 服务器 `/etc/lotmi/lotmi.env` 的 `LOTMI_API_KEY` 已换新并重启两个服务；本地 `api-key.env` 同步。`healthz.lotmi_reachable=true`。

### 演练结果
- 同款历史商品 `YP-202` 真值只读复用：类目 `200001520`/type `971101865`、尺寸 `380/260/50` mm、重量 `240` g、价格 `280.00` CNY、VAT `0`。
- 草稿 `AI-REHEARSAL-001`（id=2）经 SFTP 推送（先 .tmp 后 rename）→ 约 10s 自动入库 → confirm HTTP 200 → publish 请求 → publisher 预检（4 个读接口全 200、图片公网 200）→ `dry_run：预检通过，未发送写请求（write_calls=0）`。
- `publish_run.state=dry_run`、`task_id=null`、草稿保持 CONFIRMED、`publish_request` 带 `DONE` 前缀；journal 无任何 `/v3/product/import` 写调用。
- 演练草稿保留在服务器作为证据；如需清理按用户指示。

### 仍未做
- **real 单件试跑**：需用户书面批准 + 架构 §10 六条件；尚未切 `real`，未发任何真实写请求。
- 复用价格/类目是否用于正式上品，待人工确认。

## 12. 草稿箱前端新增「历史预加词卡」（2026-12-14）
- 页面 `server/app/static/index.html`（服务器版）标题/译注下方新增可点击的历史词块卡片：13 张（由 `/api/v1/options/history` 的 41 条真实标题过滤），每张带中文释义与历史出现次数；已在标题中的自动置灰，其余点一下追加到 `name_ru` 并同步 `name_zh`，≤255 校验，已提交/已发布不显示。
- **部署路径坑**：运行中的应用读 `/srv/lotmi/app/static/index.html`，源码副本在 `/srv/lotmi/src/app/static/index.html`，**两处都要同步**（本次均已更新并留 `.bak-20261214-phrasechips` 备份）。
- 校验：JS 语法 OK、server 130 测试全绿、带口令 curl 确认服务返回新版；内置浏览器需用户自行登录 Basic Auth，工具不能代填。
- **2026-12-14 二次修订（用户反馈：太笼统）**：改为单个词 + 默认折叠 + 左键多选/右键确认追加（另留触屏按钮）。`server/app/static/index.html` 已改并通过 node --check、130 测试、词块逻辑验证；已同步 `src` 与 `app` 两处静态目录，带口令 curl 确认服务返回 40140 字节且含新交互代码。中途一度 SSH 在 KEXINIT 限流，稍后自恢复——避免短时间密集 SSH 连接。
