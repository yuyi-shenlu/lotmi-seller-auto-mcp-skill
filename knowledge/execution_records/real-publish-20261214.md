# 执行记录：真实上线单件（2026-12-14）

- **record_id**: REAL-20261214-001
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **日期**: 2026-12-14 10:24–10:26 GMT+8
- **授权**: 用户明确指令「现在改为真实上线」（单件）
- **模式**: `PUBLISH_MODE=dry_run` → `real`（`/etc/lotmi/lotmi.env`，重启两服务后 `healthz.publish_mode=real`）

## 一、发布结果

| 项 | 值 |
|---|---|
| 草稿 | `AI-REHEARSAL-001`（id=2） |
| 发布请求 | `REQUESTED 2026-12-14T02:24:48+00:00` |
| task_id | `<TASK_ID>` |
| 草稿状态 | **PUBLISHED** |
| publish_run.state | `imported` |
| publish_result | `发布成功 task_id=<TASK_ID>` |
| 写请求 | `POST /v3/product/import` HTTP 200（journal 10:24:55），随后 `/v1/product/import/info` 轮询至 imported，**未重试** |

## 二、后台只读核对（`/v3/product/info/list` + `/v1/product/import/info`）

- `product_id = 7355522981`，`offer_id = AI-REHEARSAL-001`
- `name = Куртка для верховой езды женская, утепленная флисовая, леопардовый принт, розовая, на молнии, стойкий воротник, скрытые карманы, приталенный силуэт, Женские, Одежда`
- `price = 280.00 CNY`，`vat = 0.00`
- **`images = 1`** → Lotmi 成功下载了 `http://<SERVER_IP>:8090/uploads/<sha>.png`，**H2/H3 实测通过**（明文 HTTP + 非标端口 8090 可被 Lotmi 拉取）
- `validation_status = success`，`import/info.errors = []`
- `status_name = Не продаётся`（未开卖）——符合 scope_out（库存开卖不在一期范围），需人工在卖家后台补库存/上架
- `primary_image = 0`：导入请求未指定 primary_image，后台当前无主图标记，建议人工在后台设置

## 三、注意点

- 标题尾部 `Женские, Одежда` 是发布前由词卡追加的两个通用历史词（非错误品类，但冗余）；如需修正，用**同一 offer_id** 再提交一次即为更新（不会新建商品），但属第二次真实写，须用户决定。
- 当前服务仍是 `PUBLISH_MODE=real`：之后在网页点「发布」都会真实上架。是否切回 `dry_run` 由用户决定。
- 图片公网可达性已验证；HTTPS（H18）仍是遗留风险。
