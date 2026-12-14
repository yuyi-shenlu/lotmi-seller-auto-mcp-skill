# Lotmi API 控制台事实核对

- **doc_id**: lotmi-api-console-facts
- **purpose**: 为 LOTMI-AUTO-001 真实联调提供 API 基址、IP 白名单、鉴权、列表接口、鉴权失败错误码的事实基线
- **verified_at**: 2026-12-12（浏览器实查）
- **sources**:
  - S1 = API 文档站 `https://docs.lotmi.cn/api/seller/zh/`（Redoc，OpenAPI 3.0，`info.version = 2.1`，标题「Lotmi Seller API 文件」）
  - S2 = 文档站规范文件 `https://docs.lotmi.cn/api/seller/zh/swagger.json`（2.35 MB，285 个 path / 285 个 operation）
  - S3 = 卖家知识库 `https://help.lotmi.cn/zh/api/intro?region=CHN`（「使用API」）
- **coverage**: S1 渲染正文 444,865 字符、285 个接口全部渲染（与 S2 的 285 条一致），无懒加载截断
- **not_covered**: 卖家后台 `seller.lotmi.cn` / `seller.lotmi-market.com` 未登录（登录需手机号验证），后台界面内容一律记为「未见/需确认」
- **secret_policy**: 任何 Client-Id / Api-Key 值一律 `<已脱敏>`；本次核对未读取 `api-key.env`，未接触任何真实凭据

## 1. API 基址 / 域名

| 项 | 结论 | 来源 |
| --- | --- | --- |
| OpenAPI `servers` | `//api-seller.lotmi.cn`（协议相对 URL；文档站为 https，故实际为 `https://api-seller.lotmi.cn`） | S2 |
| 文档「工作环境」章节 | `工作环境: api-seller.lotmi.cn` | S1 |
| 文档「询问格式」示例 | `Host: api-seller.lotmi.cn` | S1 |
| 是否仍为 `api-seller.ozon.ru` | **否**。S1 全文与 S2 全文均未出现 `api-seller.ozon.ru` | S1 / S2 |
| 是否另有新地址 | **未见**。S1/S2 中除 `api-seller.lotmi.cn` 外无第二个 API 主机；出现的 `ozon.ru` 域名仅 `rich-content.ozon.ru/sandbox`、`table-constructor.ozon.ru/visual-editor`、`table-constructor.ozon.ru/schema`，均非 API 基址 | S1 / S2 |
| 沙箱 / 测试环境 | 未见/需确认（S1/S2 未提供任何测试或沙箱 API 地址） | S1 / S2 |

文档「询问格式」原文示例（凭据已脱敏）：

```http
GET / HTTP/1.1
Host: api-seller.lotmi.cn
Client-Id: <已脱敏>
Api-Key: <已脱敏>
Content-Type: application/json
```

同章节的其他约束（均出自 S1）：

- 工作环境即卖家的商店；除信息请求外，所有请求都可能修改个人中心与 Lotmi 网站上的数据。
- 创建的商品前台链接格式：`https://www.lotmi.cn/context/detail/id/SKU`（用创建商品时的值替换 SKU）。
- **自 2025 年 5 月 16 日起，Seller API 仅支持后端到后端调用**，浏览器直接请求被禁止，会因 CORS 策略返回错误。
- Seller API 按 **UTC** 工作。
- 文档站顶部提示：正在更新 GlobalSign 根 TLS/SSL 证书，将改用 HARICA。

## 2. IP 白名单

| 项 | 结论 | 来源 |
| --- | --- | --- |
| 配置入口（文档站口径） | 个人中心 → **设置 → 卖家 API**，链接 `https://seller.lotmi.cn/settings/api-keys` | S1 |
| 配置入口（知识库口径） | **设置 → 卖家 API**，链接 `https://seller.lotmi-market.com/app/settings/api-keys` | S3 |
| 进入编辑的方式 | 文档站：在 API 密钥列表中选择所需密钥，点击编辑图标，改完点击「更新」。知识库：点击三点菜单（⋮）→ **编辑** | S1 / S3 |
| 填写位置 | 密钥编辑页的 **「允许网络」** 模块 → 点击「添加网络」 | S3 |
| 填写格式 | 需输入**网络名称**；「地址」字段以 **CIDR 表示法**填写地址范围 | S3 |
| 单个 IP（不写 CIDR）是否可直接填 | 未见/需确认（S1/S3 只提到 CIDR，未说明是否接受裸 IP） | — |
| 是否需审核后生效 | **未见/需确认**。S1/S3 只写「保存更改」/「点击更新」，均未提及审核或生效延迟 | — |
| 白名单生效的表现 | 错误文本 `Api-Key is restricted to specific IP addresses`（API 密钥仅允许特定 IP 地址访问），说明非允许来源的请求会被拒绝 | S1 / S2 |
| 后台实际界面（字段、占位符、提示文案） | 未见/需确认（后台未登录） | — |

> 备注：S1 与 S3 给出的后台域名不同（`seller.lotmi.cn` vs `seller.lotmi-market.com`）。未登录状态下 `https://seller.lotmi.cn/settings/api-keys` 与 `/signin` 均返回 404 并落到落地页，`https://seller.lotmi.cn/app/settings/api-keys` 为空白 SPA；`seller.lotmi-market.com/app/settings/api-keys` 触发反爬挑战页。真实可用的后台域名与路径需登录后确认。

## 3. 鉴权方式

### 3.1 必需 Header

S2 中 `components/parameters` 定义了两个 header 参数，每个方法的 `parameters` 都引用它们：

| Header | 类型 | required | 文档描述 |
| --- | --- | --- | --- |
| `Client-Id` | string | true | 用户识别号 |
| `Api-Key` | string | true | API-密钥 |

- 询问格式示例中另有 `Content-Type: application/json`（S1）。
- S2 **没有** `components.securitySchemes`，也没有 `security` 字段；未见 Bearer / Authorization / OAuth token 机制。
- 全部 285 个接口中 284 个为 POST，唯一 GET 为 `/v1/actions`（活动清单）。
- 与鉴权相关的接口只有 `POST /v1/roles`（用 API 密钥获取角色和方式列表）。

### 3.2 密钥生命周期（S1「授权」章节）

- 密钥在个人中心隐藏存储，**仅在创建时显示一次**；未保存的密钥无法恢复，只能新建。
- **密钥有效期 3 个月**，到期需在个人中心重新生成；可通过 `POST /v1/roles` 响应中的 `expires_at` 查询到期时间。
- 创建流程：设置 → 卖家 API → 「生成密钥」→ 命名并选择访问级别（角色）→ 选择用途（个人使用；或用于外部服务/应用，需填写服务名称）→ 「生成」。
- 可创建多个密钥；每个密钥只能按所选角色使用特定方法。
- Lotmi 检测到可疑活动或系统负载过高时可能撤销密钥。
- 密钥泄露处理：设置 → 卖家 API → 删除当前密钥并创建新密钥。

### 3.3 限额（S1「限额」章节）

- 超出限额返回 `429 Too Many Requests`。
- 响应头：`Ratelimit-Remaining`（出现 429 前还可发的请求数）、`Retry-After`（需等待秒数，仅 429 时返回）。
- 方法描述未单独注明限额时，**同一 Client ID 每秒最多 50 个请求**；部分方法有单独限额。
- 「如果以您的名义出现了很多相同的或错误的请求，我们可以在没有提醒的情况下限制访问 Seller API」。

## 4. 商品 / 订单 / 仓库列表接口

所有接口均为 `POST`，请求体 `application/json`（S2）。错误响应体统一为 `rpcStatus`。

### 4.1 商品

| 方法 | 路径 | 摘要 | operationId | 请求体 schema | requestBody.required | 响应状态码 |
| --- | --- | --- | --- | --- | --- | --- |
| POST | `/v3/product/list` | 品列表的（获取所有商品列表） | `ProductAPI_GetProductList` | `productv3GetProductListRequest` | true | 200, 400, 403, 404, 409, 500 |
| POST | `/v3/product/info/list` | 根据标识符获取商品信息 | `ProductAPI_GetProductInfoList` | `v3GetProductInfoListRequest` | true | 200, 400, 403, 404, 409, 500 |

`/v3/product/list` 请求体字段（schema 无必填字段）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `filter` | object | 见下 |
| `filter.offer_id` | array | 基于 `offer_id` 过滤，可提交列表 |
| `filter.product_id` | array | 基于 `product_id` 过滤，可提交列表 |
| `filter.skus` | array | 基于 `sku` 过滤，可提交列表 |
| `filter.visibility` | string（枚举） | 默认 `ALL`；取值含 `ALL` / `VISIBLE` / `INVISIBLE` / `EMPTY_STOCK` / `NOT_MODERATED` / `MODERATED` / `DISABLED` / `STATE_FAILED` / `READY_TO_SUPPLY` / `VALIDATION_STATE_PENDING` / `VALIDATION_STATE_FAIL` / `VALIDATION_STATE_SUCCESS` / `TO_SUPPLY` / `IN_SALE` / `REMOVED_FROM_SALE` / `OVERPRICED` / `CRITICALLY_OVERPRICED` / `EMPTY_BARCODE` / `BARCODE_EXISTS` / `QUARANTINE` / `ARCHIVED` / `OVERPRICED_WITH_STOCK` / `PARTIAL_APPROVED` / `AUTO_ARCHIVED` / `MANUAL_ARCHIVED` / `SEASONAL_AUTO_ARCHIVED` / `VISIBLE_WITH_FBO_STOCK` / `SHOWCASE_SELECT_ACTIVE` |
| `last_id` | string | 上一页最后一个值的 ID；首次查询留空，后续用上一次响应的 `last_id` |
| `limit` | integer(int64) | 返回数量，默认 1，最大 1000 |

`/v3/product/list` 文档示例请求体：

```json
{
  "filter": {
    "offer_id": ["136748"],
    "product_id": ["223681945"],
    "skus": ["179737222"],
    "visibility": "ALL"
  },
  "last_id": "",
  "limit": 100
}
```

`/v3/product/list` 文档注意事项（S1）：

- 使用 `offer_id` 或 `product_id` 筛选时无需填其他参数，返回所有指定标识符的商品（不论是否可见）；每次请求只能用一组标识符，商品数不超过 1000。
- 不使用标识符时，后续请求需指定 `limit` 与 `last_id`。
- 响应返回 `offer_id` 与 `product_id` 一对值，几乎所有后续请求都需要。
- **2026 年 12 月 7 日将关闭响应中的 `result.total`，改用 `result.total_items`**（文档站 warning）。

`/v3/product/info/list` 示例请求体：`{"offer_id": ["2026113PDF"], "product_id": ["3339791176800"], "sku": ["33373353831"]}`。

相关（非列表）接口，一并记录动词：

| 方法 | 路径 | 摘要 |
| --- | --- | --- |
| POST | `/v2/product/info/stocks-by-warehouse/fbs` | 获取卖家仓库库存信息 |
| POST | `/v4/product/info/stocks` | 关于商品数量的信息 |
| POST | `/v5/product/info/prices` | 获取商品价格信息 |

### 4.2 订单（货件）

| 方法 | 路径 | 摘要 | operationId | 请求体 schema | 必填字段 | 响应状态码 |
| --- | --- | --- | --- | --- | --- | --- |
| POST | `/v4/posting/fbs/list` | 获取货件列表 | `PostingFbsList` | `posting.v4.PostingFbsListRequest` | `filter`、`limit`（schema 层）；`filter` 内必填 `since`、`to` | 200, 400, 403, 404, 409, 500 |
| POST | `/v4/posting/fbs/unfulfilled/list` | 获取未处理货件列表 | `PostingFbsUnfulfilledList` | `posting.v4.PostingFbsUnfulfilledListRequest` | schema 无必填字段 | 200, 400, 403, 404, 409, 500 |
| POST | `/v3/posting/fbs/list` | 货件列表（旧版） | `PostingAPI_GetFbsPostingListV3` | `postingv3GetFbsPostingListRequest` | 未核对（未展开该 schema） | 200, 400, 403, 404, 409, 500 |

`/v4/posting/fbs/list` 请求体字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `filter` | object | **必填** |
| `filter.since` | string | 周期开始日期，**必填** |
| `filter.to` | string | 周期结束日期，**必填** |
| `filter.order_numbers` | array | 货件所属订单的订单号 |
| `filter.order_id` | integer | 订单标识符 |
| `filter.delivery_method_ids` | array | 配送方式标识符（文档指向 `/v1/delivery-method/list` 查询） |
| `filter.provider_ids` | array | 配送服务标识符（文档指向 `/v1/delivery-method/list` 查询） |
| `filter.warehouse_ids` | array | 仓库标识符（文档指向 `/v1/warehouse/list` 查询） |
| `filter.statuses` | array of string | 货件状态，示例含 `awaiting_packaging` / `awaiting_deliver` / `delivering` / `delivered` |
| `filter.integration_type_flow` | array | `aggregator`（外部配送服务）/ `non_integrated`（卖家自行配送）等 |
| `filter.is_blr_traceable` | boolean | `true` 表示商品可追溯 |
| `filter.last_changed_status_date` | object | 含 `from` / `to` |
| `limit` | integer(int64) | 返回数量，**必填** |
| `cursor` | string | 选择下一批数据的指针 |
| `sort_dir` | string 枚举 | `ASC`（升序）/ `DESC`（降序） |
| `translit` | boolean | `true` 时把地址从西里尔字母转写为拉丁字母 |
| `with` | object | `analytics_data` / `barcodes` / `financial_data` / `legal_info`，均为 boolean |

`/v4/posting/fbs/list` 文档示例请求体：

```json
{
  "sort_dir": "asc",
  "filter": {
    "order_numbers": ["12345-1"],
    "delivery_method_ids": [123456789],
    "integration_type_flow": ["aggregator"],
    "is_blr_traceable": false,
    "last_changed_status_date": {
      "from": "2026-04-01T19:47:39.878Z",
      "to": "2026-04-02T11:47:39.878Z"
    },
    "order_id": 123456,
    "since": "2026-04-01T19:47:39.878Z",
    "to": "2026-04-02T11:47:39.878Z",
    "statuses": ["awaiting_packaging", "awaiting_deliver", "delivering", "delivered"],
    "provider_ids": [123],
    "warehouse_ids": [3092889984]
  },
  "limit": 100,
  "cursor": "",
  "with": {
    "analytics_data": true,
    "barcodes": true,
    "financial_data": true,
    "legal_info": true,
    "translit": true
  }
}
```

`/v4/posting/fbs/unfulfilled/list` 请求体字段：`cursor`、`filter`（含 `cutoff_from` / `cutoff_to` / `delivery_method_ids` / `statuses` / `warehouse_ids` / `provider_ids` / `last_change_status_date`）、`limit`、`sort_dir`、`translit`、`with`（`barcodes` / `analytics_data` / `financial_data` / `legal_info`）；schema 无必填字段。

### 4.3 仓库

| 方法 | 路径 | 摘要 | operationId | 请求体 schema | 必填字段 | 响应状态码 |
| --- | --- | --- | --- | --- | --- | --- |
| POST | `/v2/warehouse/list` | 仓库列表 | `WarehouseListV2` | `v2WarehouseListV2Request` | schema 必填 `limit`；`requestBody.required` 未标注 | 200, default |
| POST | `/v1/warehouse/list` | 仓库清单 | `WarehouseAPI_WarehouseList` | `v1WarehouseListRequest` | schema 必填 `limit`；`requestBody.required = true` | 200, 400, 403, 404, 409, 500 |
| POST | `/v2/delivery-method/list` | realFBS 仓库的配送方式列表 | `WarehouseAPI_DeliveryMethodListV2` | `v2DeliveryMethodListV2Request` | `requestBody.required = true`（schema 必填未展开核对） | 200, 400, 403, 404, 409, 500 |
| POST | `/v1/delivery-method/list` | 仓库物流方式清单 | — | — | `requestBody.required = true` | 200, 400, 403, 404, 409, 500 |

`/v2/warehouse/list` 请求体字段：`limit`（integer，必填，返回数量）、`cursor`（string，后续数据选择标志）、`warehouse_ids`（array，仓库识别符）。示例：`{"cursor": "string", "limit": 0, "warehouse_ids": [20605650762000]}`。

`/v1/warehouse/list` 请求体字段：`limit`（int64，必填）、`offset`（int64，跳过数量，如 `offset = 10` 则从第 11 项开始）、`with`（含 `able_to_set_price` boolean）。示例：`{"limit": 1, "offset": 1, "with": {"able_to_set_price": true}}`。

`/v2/delivery-method/list` 示例请求体：`{"cursor": "string", "filter": {"delivery_method_ids": ["string"], "provider_ids": ["string"], "status": ["NEW"], "warehouse_ids": ["string"]}, "limit": 1, "sort_dir": "ASC"}`。

## 5. 鉴权失败的错误码

### 5.1 文档实际给出的形式：错误文本（非数字码）

S1「错误」章节「所有方法」表只列**错误文本**，未列数字错误码：

| 错误文本 | 文档描述 | 是否与鉴权相关 |
| --- | --- | --- |
| `Invalid Api-Key, please check the key and try again` | 无效的 API 密钥：请检查密钥并重试 | 是 |
| `Api-key is deactivated, use another one or generate a new one` | API 密钥已被禁用：请使用其他密钥或生成新的密钥 | 是 |
| `Api-Key is missing a required role for a method` | API 密钥缺少执行该方法所需的权限 | 是 |
| `Api-Key is restricted to specific IP addresses` | API 密钥仅允许特定 IP 地址访问 | 是（IP 白名单） |
| `You have reached request rate limit per second` | 已超出请求限制：同一 Client ID 每秒最多 50 次请求，还需遵循各方法限制 | 限额 |
| `method is not allowed` | 方法不存在。请检查请求类型并重试 | 间接 |
| `Circle is open` | 大量查询时系统封锁该方法，几分钟后恢复 | 否 |
| `Internal error` | 服务器还没来得及处理请求 | 否 |

### 5.2 HTTP 状态码

- 方法级响应中声明 `403`（描述「拒绝访问」）、`400`（参数有误）、`404`（未找到答复）、`409`（请求冲突）、`500`（内部服务器出错）；`/v2/warehouse/list`、`/v4/product/info/stocks`、`/v1/roles` 只声明 `200` + `default`（错误）。
- 限额超限为 `429 Too Many Requests`（S1「限额」）。

### 5.3 错误响应体结构（S2 `components.schemas.rpcStatus`）

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| `code` | integer(int32) | 错误代码 |
| `message` | string | 错误描述 |
| `details` | array of `protobufAny` | 有关错误的补充信息 |

### 5.4 未见 / 需确认

- **鉴权失败的具体数字 `code` 取值：未见/需确认**。S1/S2 均未列举任何数字错误码，403 响应也未给 example。
- 缺少 `Client-Id`（而非 Api-Key 错误）时的错误文本与状态码：未见/需确认。
- `Client-Id` 与 `Api-Key` 不匹配时的错误文本：未见/需确认。
- IP 不在白名单时返回的 HTTP 状态码（403 还是其他）：未见/需确认。

## 6. 未见 / 需确认汇总

1. 后台可用的实际域名与路径（`seller.lotmi.cn` vs `seller.lotmi-market.com`；`/settings/api-keys` vs `/app/settings/api-keys`）——需登录后确认。
2. 后台「允许网络」界面的字段、占位符、校验规则、是否接受裸 IP。
3. IP 白名单保存后是否需要审核 / 生效延迟。
4. 是否有沙箱或测试 API 环境。
5. 鉴权失败对应的数字错误码（`rpcStatus.code` 取值）与各鉴权失败场景的 HTTP 状态码。
6. `POST /v3/posting/fbs/list`、`POST /v2/delivery-method/list` 请求体的 schema 级必填字段（本次未展开核对）。
7. Performance API（知识库 `help.lotmi.cn/zh/api/perfomance-api`）的基址与鉴权方式——知识库仅说明在「设置 → API 密钥」中选择 Performance API、每天最多 10 万次请求，未给出基址与 Header。
