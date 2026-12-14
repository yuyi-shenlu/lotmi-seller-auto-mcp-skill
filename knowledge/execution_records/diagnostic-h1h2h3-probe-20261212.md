# 阶段 4 只读联调探针执行记录 H1/H2/H3（2026-12-12）

- **记录 ID**: DIAG-PROBE-20261212-001
- **执行脚本**: `lotmi-auto/deploy/probe_readonly.py`
- **执行人**: team-lead（本机 Windows，Python 3.13.14，httpx）
- **凭证状态**: CLIENT_ID=SET(7位纯数字)、API_KEY=SET(36位UUID)，结构合法（未读取/输出明文）

## 探针设计（架构 v2.1 §8）
- 仅发只读请求：GET `/v1/warehouse/list` 判通道，POST `/v1/warehouse/list`（双 Header + `{}`）判 H1/H2。无写操作、无配置改动、无适配器切换。
- 双通道对比：`trust_env=False`（等价 `curl --noproxy '*'`）vs `trust_env=True`（系统代理）。
- 404 双语义：纯文本→`E_ADAPTER_PATH`（未抵达网关/探针无效，不判 H1=false、不触发切换）；JSON code=5+Invalid Api-Key→`E_AUTH`；405→抵达网关。

## 实测结果
| 通道 | GET /v1/warehouse/list | POST /v1/warehouse/list（双Header） | body |
| --- | --- | --- | --- |
| noproxy（直连） | 404 | 404 | `404 page not found`（纯文本） |
| system-proxy（系统代理） | 404 | 404 | `404 page not found`（纯文本） |

## 结论
1. **两个通道、两种动词均返回同一 `404 page not found` 纯文本**——Go net/http 默认 NotFound 特征，说明请求**未抵达 Ozon/Lotmi API 网关**，`api-seller.ozon.ru` 对该客户端返回的是出口层/上游代理的默认 404 页面，而非 API 的 JSON 信封。
2. **不是鉴权失败**：若为有效端点 + 错误密钥，应返回 `404 + JSON {code:5,"Invalid Api-Key"}`（E_AUTH）。本次无 JSON 信封，故排除密钥问题。
3. **排除“缺 Client-Id”假设**：12-11 的探针在缺 Client-Id 时即为此现象；本次补齐合法 Client-Id 后现象完全一致 → 根因与凭证无关，在网络出口/代理/网关路由。
4. 按架构判据：判 `E_ADAPTER_PATH`，**H1/H2/H3 均不可证伪（探针无效）**，保持 `API_PROVIDER=mock`，**不得切换真实适配器、不得冻结真实 LKG**。
5. 按用户网络约束：双通道一次完整探针已覆盖，不再反复重试。需用户确认网络/服务器/代理状态后再继续。

## 根因锁定：卖家网络 IP 白名单（用户提供，2026-12-12 09:08）
- 用户提供官方文档入口 `https://docs.lotmi.cn/api/seller/zh/`，并明确指出：**Lotmi 对卖家的 API 请求有网络白名单限制，需将店铺允许的 IP 网段加入白名单后才能调用**。
- 该信息与探针现象完全吻合：出口 IP 不在白名单 → 网关在 API 路由前拦截 → 返回 Go net/http 默认 `404 page not found` 纯文本（而非 API 的 JSON 信封）→ 判 E_ADAPTER_PATH，与凭证无关。
- 文档站抓取：`docs.lotmi.cn/api/seller/zh/` 返回 Antibot Challenge Page；命令行重试一次见 307 → `?__rr=N` 递增循环重定向（`help.lotmi.cn` 同样现象），正文无法抓取，按用户网络规则停止重试。需用户在浏览器登录态查看文档正文。
- 本机出口公网 IP 实测：`<LOCAL_PUBLIC_IP>`（来源 ipinfo.io，2026-12-12）。**此为动态 IP 可能性，跨网络/重启后需复核**。

## 加白名单后复测（2026-12-12 09:13）
- 用户已将出口 IP（CIDR `<LOCAL_PUBLIC_IP>/32`）加入后台白名单后复跑探针。
- 首跑出现网络抖动：直连 ConnectError / 系统代理 ProxyError；按规则重试一次后恢复为 404 纯文本（与加白名单前一致）。
- **结论：加白名单后现象未变，仍为 404 page not found 纯文本（E_ADAPTER_PATH）。**
- **新线索（重要）**：`nslookup api-seller.ozon.ru` → 别名 `edge-lb-g6.ozon.ru`，IP 185.73.193.82 / 185.73.194.107 —— 仍是 Ozon 旧边缘负载均衡节点。怀疑 Lotmi 升级后使用独立 API 域名，若 base_url 仍指向 Ozon 旧域名，则 Lotmi 后台白名单不会作用于该请求。需以浏览器查看的官方文档/后台显示的真实 API 基址为准。
- 另需确认：白名单是否需审核/生效等待时间。

## 根因确认 + 网关放行（2026-12-12 09:21，浏览器 agent 实查 + 新基址探针）
- 浏览器 agent 实查官方文档（S1 docs Redoc / S2 swagger.json 285 path，报告 `knowledge/requirements_design/lotmi-api-console-facts.md`）：**官方基址为 `//api-seller.lotmi.cn`，全文无 `api-seller.ozon.ru`** → 此前 404 纯文本根因确认：一直打的是错误的老域名。
- **新基址探针结果（真实双 Header + 白名单 IP）**：
  - `POST https://api-seller.lotmi.cn/v3/product/list {"limit":1,"last_id":""}` → **HTTP 400 `{"code":3,"message":"Request validation error: invalid GetProductListRequest.Filter: value is required"}`**（直连与代理一致）——返回 Lotmi 真实 JSON 信封，证明请求**已抵达网关且鉴权通过**（否则会返回 `Invalid Api-Key` / `restricted to specific IP` 文本）。白名单生效、凭证有效。
  - `POST /v1/warehouse/list {"limit":10}` → 404 纯文本（该路径在新版疑似失效/无权限，非主线，商品接口已通）。
- 结论：**H1（Ozon 兼容）证伪——应为 Lotmi 原生接口；H2（凭证有效）通过；H3（网络白名单）通过**。阶段 4 真实联调前置条件已满足（需先按新基址/端点/错误码更新代码，见下）。
- 新事实需落入代码：基址 lotmi.cn；端点升级 `/v3/product/list`(filter必填)、`/v4/posting/fbs/list`(filter+limit必填,since/to)、`/v2/warehouse/list`(limit必填)；鉴权失败是**错误文本**（`Invalid Api-Key, please check the key and try again` / `Api-Key is restricted to specific IP addresses` / `Api-key is deactivated...` / `Api-Key is missing a required role...`）而非数字码；错误信封 `rpcStatus{code,message,details}`；限流 429 + Ratelimit-Remaining/Retry-After，默认每秒 50；密钥有效期 3 个月。

## 仍需人工确认（阻塞真实联调）
1. 在卖家后台（设置 → API 集成/Seller API）找到 **IP 白名单配置入口**，将出口 IP `<LOCAL_PUBLIC_IP>`（或店铺要求的 CIDR 网段）加入白名单。
2. 加入白名单后**重跑** `deploy/probe_readonly.py` 验证：若 GET 得 405 / POST 得 200 JSON 或 JSON code=5，即证明请求已抵达网关（白名单生效）。
3. 若白名单后仍 404 纯文本，再从浏览器登录态的官方文档核对**真实 API 基址**（旧 `api-seller.ozon.ru` 是否已改路由）与端点路径。
4. 确认出口 IP 是否为固定 IP；若动态，需评估固定 IP / 代理方案。

## 影响
- 阶段 4（真实联调）**阻塞**，系统继续以 Mock 模式运行（只读看板可正常演示）。
- 阶段 4.5（LotmiNativeAdapter）/ 阶段 5（写能力）仍按立项另行批准，不受本次探针影响。
