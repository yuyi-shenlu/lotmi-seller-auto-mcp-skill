# 诊断记录：help.lotmi.cn 反爬循环重定向

- **document_id**: DIAG-20261212-001
- **task_id**: LOTMI-AUTO-001
- **关联 finding**: REVIEW-LOTMI-AUTO-001-ARCH-V21 的 LOW 项（§10 引用缺留痕）
- **记录 Agent**: team-lead
- **日期**: 2026-12-12 GMT+8
- **用途**: 为架构 v2.1 §10 待决项「help.lotmi.cn/zh/api/intro 正文需复核」提供一手实测证据

## 实测命令与结果

### 尝试 1：WebFetch 抓取 `https://help.lotmi.cn/zh/api/intro`
- 结果：失败，`Too many redirects (>10)`

### 尝试 2（按用户网络规则，仅重试一次）：curl 追踪重定向链
```
curl -sS -I -L --max-redirs 5 --max-time 15 https://help.lotmi.cn/zh/api/intro
curl -sS -I -L --max-redirs 3 --max-time 15 https://help.lotmi.cn
```
响应摘要（仅保留状态码与 Location）：
```
HTTP/1.1 200 Connection Established      # 出口代理 CONNECT 成功
HTTP/1.1 307 Temporary Redirect
Location: https://help.lotmi.cn/zh/api/intro?__rr=1
HTTP/1.1 307 Temporary Redirect
Location: https://help.lotmi.cn/zh/api/intro?__rr=2
HTTP/1.1 307 Temporary Redirect
Location: https://help.lotmi.cn/zh/api/intro?__rr=3
... （__rr=N 递增，至 max-redirs 上限）
```
根域 `https://help.lotmi.cn` 同样返回 `?__rr=1,2,3...` 的循环重定向。

## 结论
- `help.lotmi.cn` 存在**反爬虫循环重定向**：每个请求被 307 跳到带递增 `__rr=N` 参数的同一路径，永不收敛，导致任何自动化抓取无法取得正文。
- 这是站点主动的反爬策略，不是网络不通（代理 CONNECT 返回 200）。
- 影响：无法通过 WebFetch/curl 读取官方 Seller API 文档正文；架构 v2.1 的契约事实只能依赖 apis.io artifacts 镜像与 dev.ozon.ru 角色-方法映射表（见 research-report-LOTMI-AUTO-001.md §2）。
- 按用户长期偏好「网络失败最多重试一次」，本次共 2 次尝试后停止，未反复重试。

## 消歧建议（供人工决策）
1. 由用户在**已登录卖家后台的浏览器**中打开 `https://help.lotmi.cn/zh/api/intro`，人工确认正文（浏览器带有效会话 Cookie 可能不被反爬拦截）。
2. 或由用户提供 Seller API 文档的关键页截图/导出。
3. 在获得官方正文前，架构中的 endpoint/动词/鉴权结论保持 `unverified`，不得越级为既定事实。
