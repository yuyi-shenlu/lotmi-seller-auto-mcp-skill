# 执行记录：真实商品 dry-run 全链路演练（2026-12-14）

- **record_id**: TRIAL-20261214-REHEARSAL-001
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **日期**: 2026-12-14 09:04–09:40 GMT+8
- **性质**: 只读历史数据复用 + dry_run 全链路，**零真实写**（`write_calls=0`，journal 无 `/v3/product/import` 调用）

## 一、前置阻塞解除（Lotmi API 白名单）

- 旧 Key（API_KEY 尾号 9249）从服务器调用 `/v1/seller/info` 持续返回 `403 code=7 "Api-Key is restricted to specific IP addresses"`。
- 三通道确认服务器对 Lotmi 的真实源 IP = `<SERVER_IP>`（ifconfig.me / api.ip.sb / 直连 `api-seller.lotmi.cn:443` 的 `getsockname()`）。
- 本机公网 IP 已由文档记录的 `<LOCAL_PUBLIC_IP>` 变为 `<LOCAL_PUBLIC_IP>`，故本机对照探测同样 403，不能作为白名单判据。
- 用户提供**新 Key**（`68ad57...ccc8`，CLIENT_ID 不变）；从服务器直连探测 `/v1/seller/info` → **HTTP 200**，返回店铺 `Wild path` / CNY。
- 处置：服务器 `/etc/lotmi/lotmi.env` 的 `LOTMI_API_KEY` 换新（600 root:root），`systemctl restart lotmi-api lotmi-publisher`，本地 `api-key.env` 同步；`healthz` = `{"ok":true,"db":true,"lotmi_reachable":true,"lotmi_error":null,"publish_mode":"dry_run"}`。应用层 `options/categories` 返回 200 + 约 2MB 真实类目数据。

## 二、同款历史真值只读复用（不猜实物数据）

通过 `POST /v3/product/list` + `/v3/product/info/list` + `/v4/product/info/attributes` 只读拉取，命中完全同款 `YP-202`（粉色豹纹女式马术夹克）：

| 字段 | 历史真值 |
|---|---|
| description_category_id / type_id | `200001520` / `971101865` |
| depth / width / height / weight | `380` / `260` / `50` mm；`240` g |
| price / vat / currency | `280.00` / `0.00`（提交时归一为 `0`）/ CNY |
| 必填属性 | 31 品牌、4295 俄码、9163 性别、10096 颜色（8229 由 type_id 覆盖） |
| 可选属性 | 4495 冬季、4496 面料、4604 成分、4613 拉链、9437 动物纹、4389 产地等 |

标题：历史标题原样复用 + 图片可确认新词（`скрытые карманы` / `приталенный силуэт`），`title_source=history_reuse`，147 字符；每条俄语内容带中文翻译。描述挂 `attribute 4191`。

## 三、演练步骤与结果

| 步骤 | 结果 |
|---|---|
| 草稿 `AI-REHEARSAL-001` SFTP 入 `/srv/lotmi/inbox`（先 .tmp 后 rename） | ✓；约 10s 后 ingest 自动入库，id=2，状态 DRAFT |
| 入库字段核对 | 类目/类型/尺寸/重量/价格/VAT/11 属性/1 图全部正确 |
| `POST /api/v1/drafts/2/confirm` | **HTTP 200**，必填属性 4 项通过，状态转 CONFIRMED |
| `POST /api/v1/drafts/2/publish` | 返回 `REQUESTED ...`，publisher 循环拾取 |
| 预检 | seller/info 200、product/info/limit 200、roles 200、图片公网 GET 200 |
| 提交 | **dry_run 拦截，未发写请求** |
| 结果回写 | `publish_result = "dry_run：预检通过，未发送写请求（write_calls=0）"`；`publish_run.state=dry_run`，`task_id=null`；草稿保持 CONFIRMED，`publish_request` 加 `DONE` 前缀 |
| journal 证据 | 09:39:20–09:39:21 仅有读接口日志；`publish_mode=dry_run`；无任何 `POST /v3/product/import` |

## 四、结论与边界

- 白名单硬阻塞已解除；服务器链路（入库 → 网页确认 → 预检 → dry_run 提交 → 结果回写）全通。
- 全程 **zero real write**；`PUBLISH_MODE` 仍为 `dry_run`。
- **real 单件试跑尚未执行**，需用户书面批准后才切 `real`（架构 §10 六条件仍需逐项满足）。
- 演练草稿 `AI-REHEARSAL-001`（id=2）保留在服务器作为证据；如需清理可按用户指示删除。
- 待人工确认：复用价格 `280 CNY` 与类目 `200001520/971101865` 是否用于正式上品（`needs_review` 已标注）。
