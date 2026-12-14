# Lotmi 平台上品流程调研报告（事实基线）

- **doc_id**: lotmi-listing-platform-knowledge
- **调研日期**: 2026-12-12
- **调研目的**: 为产品经理与用户对接「快速上品 ERP」需求提供事实基线——卖家如何把商品上架到 Lotmi（后台视角 + API 视角），明确可自动化环节与必须人工环节。
- **调研人**: researcher-listing（门禁 C 独立调研，不写代码、不跑真实 API）
- **来源清单**:
  - **S2** = `C:/Users/admin/Lotmi/88676207/lotmi-swagger-parsed.json`（官方 OpenAPI 3.0 解析版，285 path / 1310 schema；`info.title = Lotmi Seller API 文件`，`version = 2.1`）。引用格式：`path + operationId + schema`。
  - **S1** = `C:/Users/admin/Lotmi/88676207/lotmi-docs-text.txt`（文档站渲染正文，444,865 字符；行号以该文件为准）。引用格式：`章节名 + 行号 + 原文片段`。
  - **S1b** = `C:/Users/admin/Lotmi/88676207/lotmi-docs-ax.txt`（辅助文本，本次未从中取得新增结论）。
  - **B** = `knowledge/requirements_design/lotmi-api-console-facts.md`（已有事实报告：基址/鉴权/白名单/错误码背景，**本文不重复**）。
  - **C** = `C:/Users/admin/Lotmi/lotmi-auto/`（已实现代码库，只读查看 `app/config.py`、`app/api/endpoint_contract.py` 了解现有约定）。
- **标记约定**: `[FACT]` 原文可证 | `[推理]` 基于事实的推断 | `[未核实]` 查不到或需实测确认。所有数字均带来源，不猜测。

---

## 1. 上架流程全貌

### 1.1 API 视角（官方明确给出的操作顺序）

`[FACT]` S1「方法操作顺序」章节（行 137–212）给出完整链路，原文要点：

1. **对齐类目与属性**（行 151–157）："要使商品方法正常运作，请匹配您的类别和在 Lotmi 系统中含值的特征。如果在方法 `/v3/product/import` 中您传递的值不是来自 Lotmi 手册，商品将不会被创建或更新。" 依次调用 `/v1/description-category/tree`（取最后一级类目）、`/v1/description-category/attribute`（取特征）、`/v1/description-category/attribute/values`（取值表）。
2. **上传商品**（行 162–168）："`/v3/product/import` — 上传商品和服务…在请求中设置初始价格和商品图像…在一个请求中最多可发送100件商品。图片通过链接直接上传到云端储存。" 响应获得 `task_id`。
3. **轮询导入结果**（行 168）："`/v1/product/import/info` — 请检查您在上传商品时候收到的 task_id，方法将返回是否加载成功或导入是否出错的信息。"
4. **等待审核**（行 170）："如果响应包含商品正在审核的状态，请等待其结果并再次检查商品状态。通常审核需要不到一天的时间。"
5. **取回商品列表**（行 172–176）：`/v3/product/list` 返回 `offer_id` 与 `product_id` 一对值，"几乎所有请求都需要其识别将执行操作的商品"。
6. **图片补充/替换**（行 178–183）：`/v2/product/pictures/import` + `/v2/product/pictures/info`。
7. **更新商品**（行 186–188）：整体更新仍用 `/v3/product/import`；只更新特征用 `/v1/product/attributes/update`。
8. **查询详情**（行 191–193）：`/v3/product/info/list`（条形码、报价、类目、佣金、审核错误）、`/v4/product/info/attributes`、`/v1/product/info/description`（"获取商品名称和描述"）。
9. **设置库存才开卖**（行 200，原文）："**只有当您设置库存时，商品才会开始销售。**" 库存更新 `/v2/products/stocks`（行 208）；价格更新 `/v1/product/import/prices`（行 212）。

`[FACT]` S2 `POST /v3/product/import`（`ProductAPI_ImportProductsV3`，schema `v3ImportProductsResponse`）响应示例：`{"result": {"task_id": 172549793}}`。

**商品创建后是否直接前台可见 / 是否需审核：**
- `[FACT]` S2 `/v3/product/import` 描述原文："请在方法 `/v3/product/info/list` 的参数 `items.statuses.moderate_status` 中获取已创建或已更新商品的审核状态。" 及 "**审核后，该商品将出现在您的个人中心中，但在您将其出售之前，用户将无法看到该商品。**"
- `[FACT]` S1 行 170："通常审核需要不到一天的时间。"
- `[FACT]` S1 行 200："只有当您设置库存时，商品才会开始销售。"
- `[FACT]` S2 `POST /v1/product/visibility/set`（`ProductVisibilitySet`，Beta）描述："新增了用于设置商品在Lotmi和Select橱窗可见性的Beta方法" "该方法适用于已开通Select的卖家"；请求体 `item_placement`（必填），示例 `{"item_placement": [{"sku": 123456789, "placement": "SELECT"}]}`。
- `[FACT]` S2 `components.schemas.GetProductInfoListResponseStatuses` 字段：`moderate_status`（"审核状态"）、`status`、`validation_status`、`status_failed`、`status_tooltip` 等，**均为 string，未给枚举全集**。S1 行 2961 响应示例值为 `"moderate_status": "approved"`、`"status_tooltip": "商品已通过审核"`。
- `[推理]` 上架链路为「创建（异步任务）→ 轮询导入结果 → 平台审核 → 设置库存 → 前台销售」，其中审核与库存是两道独立门槛，缺一不可见/不可售。
- `[未核实]` `moderate_status` 的全部取值、`validation_status` 枚举、审核失败的可见性细节——S2 schema 未给枚举；需实测确认。

### 1.2 后台视角

`[未核实]` 卖家后台 `seller.lotmi.cn` / `seller.lotmi-market.com` 未登录（见 B 的 not_covered），后台「手动创建商品」的界面步骤、字段、按钮、草稿/审核提示**未见**。本次本地资料（S1/S2）均为 API 文档，不含后台操作手册。需求对接时不要把「后台手动流程」当作已知事实。

---

## 2. 商品创建接口

### 2.1 真实路径与版本

`[FACT]` S2 全部 285 path 中，商品创建/更新只有 **`POST /v3/product/import`**（`operationId = ProductAPI_ImportProductsV3`，摘要「创建或更新商品」）；**未见 `/v4/product/import`、`/v5/product/import` 或任何更高版本的 import 创建端点**。相关但用途不同的端点只有：`POST /v1/product/import-by-sku`（`ProductAPI_ImportProductsBySKU`，「通过SKU创建商品」）、`POST /v1/product/import/info`（`ProductAPI_GetImportProductsInfo`，查状态）、`POST /v1/product/import/prices`（`ProductAPI_ImportProductsPrices`，更新价格）。

`[FACT]` S1 行 162 亦明确 `/v3/product/import — 上传商品和服务`。
`[FACT]` C `app/config.py:65` 现有约定 `create_product_path: str = "/v3/product/import"`，与本结论一致。

`[FACT]` `/v1/product/import-by-sku` 描述（S2）："该方法会创建指定SKU的商品卡片副本…仅支持复制其他卖家的商品卡片，无法复制您自己的商品…如果卖家禁止复制，将无法创建卡片副本。无法通过SKU更新商品。国外卖家只能复制其他国外卖家的商品。" → `[推理]` 不适合作为自主上品主路径。

### 2.2 请求体 schema 全部字段

`[FACT]` S2 `POST /v3/product/import`，`requestBody.required = true`，`content.application/json.schema = #/components/schemas/v3ImportProductsRequest`。
`v3ImportProductsRequest`：仅 `items`（array，描述"数据组"），元素为 `v3ImportProductsRequestItem`。

**`v3ImportProductsRequestItem` 全部 25 个字段（★=schema 级必填，共 14 个）：**

| 字段 | 类型 | 必填 | 含义（schema 原文摘要） |
| --- | --- | --- | --- |
| `name` | string | ★ | "商品名称。至500字符。[商品名称规则](https://help.lotmi.cn)" |
| `offer_id` | string | ★ | "卖方系统中的商品ID — 货号。至50字符。" |
| `description_category_id` | int64 | ★ | "类别ID…用 `/v1/description-category/tree` 获取。更改类目用 `new_description_category_id`。" |
| `type_id` | int64 | ★ | "商品类型的标识符…由 `/v1/description-category/tree` 的 `type_id` 获取。填写此参数时可不在 attributes 中指定 `id:8229`，`type_id` 优先。" |
| `attributes` | array | ★ | "商品特性组。不同类别的特征不同…通过 API 获取。" 元素 `v3ImportProductsRequestAttribute` |
| `images` | array(string) | ★ | "图像组。最多30件…格式：公共云存储中图像链接的URL…JPG或PNG。" |
| `price` | string | ★ | "商品的非促销最高价格。我们不会将买家看到的价格提高到该值以上。" |
| `vat` | string | ★ | "商品增值税税率：`0` 免增值税 / `0.05` / `0.07` / `0.1` / `0.2` / `0.22`" |
| `depth` | int32 | ★ | "包装厚度。" |
| `width` | int32 | ★ | "包装宽度。" |
| `height` | int32 | ★ | "包装高度。" |
| `dimension_unit` | string | ★ | "尺寸测量单位：`mm` / `cm` / `in`。" |
| `weight` | int32 | ★ | "含包装的商品重量。限值为1000公斤或其他换算值。" |
| `weight_unit` | string | ★ | "测重单位：`g` / `kg` / `lb`。" |
| `new_description_category_id` | int64 | — | 如需更改当前商品类目则填。 |
| `barcode` | string | — | "商品条码。" |
| `primary_image` | string | — | "链接到商品主图。" |
| `color_image` | string | — | "营销色彩。格式：公共云存储中图像链接的URL。JPG。" |
| `old_price` | string | — | "买家看到的划线价。必须大于 `price`。" |
| `currency_code` | string | — | "必须与个人中心设置的货币匹配。默认 `RUB`。可能值：`RUB`/`BYN`/`KZT`/`EUR`/`USD`/`CNY`。" |
| `complex_attributes` | array | — | "具有嵌套属性的特征组。" 元素 `v3ImportProductsRequestComplexAttribute` |
| `promotions` | array | — | "促销活动。" 元素 `ImportProductRequestPromotion` |
| `geo_names` | array(string) | — | "地理限制…可选。"（服务类商品必填，见 S1 行 162） |
| `pdf_list` | array | — | "PDF-文件清单。" |
| `service_type` | string enum | — | `v3ServiceType`，默认 `IS_CODE_SERVICE`；值 `IS_CODE_SERVICE` / `IS_NO_CODE_SERVICE` |

`[FACT]` 子结构：`v3ImportProductsRequestAttribute` = `{complex_id: int64, id: int64, values: array<v3ImportProductsRequestDictionaryValue>}`；`v3ImportProductsRequestDictionaryValue` = `{dictionary_value_id: int64, value: string}`；`v3ImportProductsRequestComplexAttribute` = `{attributes: array<Attribute>}`。

**注意：`v3ImportProductsRequestItem` 没有独立的 `description`（描述）字段。** `[FACT]` S1 行 3394 官方商品 JSON 示例中长篇俄语描述放在属性 `{"id": 4191, "complex_id": 0, "values": [{"dictionary_value_id": 0, "value": "Пленка предназначена для модели Xiaomi Redmi Note 10 Pro 5G..."}]}`。`[推理]` 描述通过 attribute 承载（4191 疑似"描述"，但 schema 未显式命名，标记 `[未核实]`）。

### 2.3 官方示例

`[FACT]` S2 `POST /v3/product/import` 的 `requestBody.content.application/json.examples`：
- `withoutVideo`（"不上传视频的请求示例"）：`name:"一套X3NFC的保护膜。深色棉质"`，`description_category_id:17028922`，`type_id:91565`，`price:"1000"`，`old_price:"1100"`，`vat:"0.1"`，`currency_code:"RUB"`，`depth:10,width:150,height:250,dimension_unit:"mm"`，`weight:100,weight_unit:"g"`，`images:[]`，`attributes` 含 `id:5076 / 9048 / 8229 / 85 / 10096`。
- `withVideo`（"视频上传请求示例"）：`primary_image` + `images` 两条 URL，`attributes` 含 `id:4191` 值为 `"描述"`，`id:9048` 值为 `"iHome-5"` 等。
`[FACT]` S1 行 3250–3400 另有一份完整商品 JSON（含 `id:4191` 俄语描述长文本、`id:4180` 俄语商品名等）。

---

## 3. 图片上传机制（重点）

`[FACT]` **没有独立的二进制/文件 multipart 上传端点。** S2 全部 285 path 中与图片相关且用于商品的只有：`POST /v1/product/pictures/import`（`ProductAPI_ProductImportPictures`）、`POST /v2/product/pictures/import`（`ProductImportPicturesV2`）、`POST /v2/product/pictures/info`（`ProductAPI_ProductInfoPicturesV2`）；三者请求体均为 JSON + URL 字符串，无 `multipart/form-data`（对比 `POST /v1/chat/send/file` 才是"发送文件"，非商品图片）。

`[FACT]` S2 `/v3/product/import` 描述「加载图片」段（S1 行 1398–1411 同文）原文："若要上传，请将请求中的图像链接发至公共云存储中。链接的图像格式为JPG或PNG。" "按照网站上所需的顺序将图像放在 `images` 数组中。要加载主图请使用 `primary_image` 参数。如果没有传递 `primary_image` 值，主图将是 `images` 组中的第一张图片。"
- **数量**："对于每个商品，您最多可以上传30个图像，包括主图像。如果传递 `primary_image` 值，在 `images` 的最大图像数为——29。如果参数 `primary_image` 为空，那么在 `images` 可以传递最多30张图片。"
- **Select 主图**：检查 `/v1/description-category/attribute` 响应是否含 `result.id = 23500`，在 `id=23500` 的 `items.attributes.values.value` 传图片链接。
- **营销色图**：用 `color_image` 字段（JPG）。
- **改图/改顺序**：先 `/v3/product/info/list` 取回当前 `images`/`color_image`，修改后重新提交。

`[FACT]` S2 `POST /v2/product/pictures/import` 描述："每次调用该方法时，要传递所有应该出现在商品详情页上的图片…如果调用并上传10张，再次调用上传另一张，之前的10张都将被删除。" → **全量替换语义**。链接图片格式 JPG 或 PNG。请求体 `product.v2.ProductImportPicturesV2Request` = `{items: array<Item>}`，`Item`：`offer_id`（必填）、`primary_image`、`color_image`、`images`（array of string）。示例 `{"items":[{"offer_id":"...","primary_image":"https://…/main.jpg","color_image":"","images":[]}]}`。

`[FACT]` `POST /v1/product/pictures/import` 描述含停用警告："该方法将于2026年10月1日停用。请切换到 `/v2/product/pictures/import`。" → `[推理]` 新 ERP 应直接用 v2。

`[FACT]` S1 行 34000/34004 错误：`all_image_failed` / `all_image_unprocessed` —"通过链接下载图片失败。请检查链接无误、可公开访问且无需授权。"

`[FACT]` S2 `/v3/product/import` 描述："上传营销名字,请使用`color_image`字段。"

- `[FACT]` 限制汇总：格式 **JPG 或 PNG**；每商品最多 **30 张**（含主图）；传 `primary_image` 时 `images` 最多 **29 张**，不传时 `images` 最多 **30 张**；图片须为**公共云存储 URL、可公开访问、无需授权**。
- `[未核实]` 图片**像素尺寸、文件大小、宽高比、背景色、是否允许水印/文字、白底要求**——S1/S2 未提供，文档反复指向卖家知识库（`help.lotmi.cn`），本地资料未包含该知识库正文。
- `[推理]` 「根据产品图片生成标题并上架」方案必须包含一步「把本地/AI 生成图片先上传到公开可访问的图片托管并拿到 URL」；平台 API 本身不接收二进制图片流。

---

## 4. 类目与属性体系

`[FACT]` S2：
- `POST /v1/description-category/tree`（`DescriptionCategoryAPI_GetTree`）：请求 `v1GetTreeRequest {language: @languageLanguage}`；描述："返回商品的类别和类型的树形图。**只有在最后级别的类别中可以创建商品**…类别不会根据用户请求而创建…请慎重为商品选择类别：不同的类别会有不同的佣金。" 响应 `v1GetTreeResponse` 示例为嵌套 `children`，叶子节点含 `type_id` / `type_name` / `disabled`，上层节点含 `description_category_id` / `category_name` / `disabled`。
- `POST /v1/description-category/attribute`（`DescriptionCategoryAPI_GetAttributes`）：请求 `v1GetAttributesRequest` 必填 `description_category_id`、`type_id`，可选 `language`；示例 `{"description_category_id": 200000933, "language": "DEFAULT", "type_id": 93080}`。响应 `v1GetAttributesResponse.result[]`（`v1GetAttributesResponseAttribute`）字段含 **`is_required`（强制特征标志）**、`dictionary_id`（"如果值为 0，则该属性没有嵌套指南"）、`max_value_count`、`is_collection`、`is_aspect`、`category_dependent`、`attribute_complex_id`、`group_id/group_name`、`type`、`name`、`description`。
- `[FACT]` **必填属性判定方法**：读 `is_required == true`（S2 `v1GetAttributesResponseAttribute.is_required` 原文："强制性特征标志: true — 强制性特征, false — 可不指出特征"）。`/v3/product/import` 描述亦原文："**强制特征**: 不同类目的属性有所不同…通过方法 `/v1/description-category/attribute` 获取。"
- 取值：`POST /v1/description-category/attribute/values`（`DescriptionCategoryAPI_GetAttributeValues`，请求必填 `attribute_id/description_category_id/type_id/limit`，`limit` 最大 2000 最小 1；响应 `result[].id/value/picture`，`has_next`）；`POST /v1/description-category/attribute/values/search`（`SearchAttributeValues`，请求必填 `attribute_id/description_category_id/type_id/limit`（max 100）/value（最少2字符））。
- 依赖属性：`POST /v1/description-category/dependent-attributes`（`DescriptionCategoryDependentAttributes`）与 `.../values`；响应示例 `{"child_attribute_id": 4812, "parent_attribute_id": 8229}`。
- 类目提示：`POST /v1/description-category/tips`（`DescriptionCategoryTips`），请求 `type_id: array<string>`。
- `[FACT]` `language` 参数（各请求）仅为**回复语言**：枚举 `DEFAULT/RU/EN/TR/ZH_HANS`，"默认情况下，使用俄语"（S1 行 813–817）——**不是商品标题语言约束**。
- `[FACT]` 错误码证据（S1 行 33989–33996，`/v3/product/import` 错误表）：`description_category_invalid`（类目未找到/未填）、`description_category_has_no_description_type`（类型与类目不匹配，须用最后一级值）、`description_category_is_empty`、`description_type_is_empty`、`error_attribute_values_empty`（未填 `attributes.values`）。
- `[推理]` 类目树只能选叶子节点（S2 `/v1/description-category/tree` 描述："只有在最后级别的类别中可以创建商品"；并警告"不同的类别会有不同的佣金"）。「快速上品」可自动拉取树+属性表并按 `is_required` 生成待填清单，但**最终类目/类型选择影响佣金，宜人工确认**。

---

## 5. 商品数据模型与最小上架 JSON 示例（脱敏）

`[推理]` 依据 S2 `v3ImportProductsRequestItem` 14 个 schema 必填字段 + S1 行 3394 `id:4191` 描述属性示例 + S2 `vat`/`currency_code` 枚举构造。占位值以 `<...>` 表示，未使用真实凭据或真实链接。

```json
{
  "items": [
    {
      "offer_id": "<ERP_SKU_0001>",
      "name": "<俄语标题，≤500字符>",
      "description_category_id": <叶子类目ID>,
      "type_id": <类目下商品类型ID>,
      "attributes": [
        {
          "id": 4191,
          "complex_id": 0,
          "values": [{ "dictionary_value_id": 0, "value": "<俄语商品描述长文本>" }]
        },
        {
          "id": 85,
          "complex_id": 0,
          "values": [{ "dictionary_value_id": <品牌字典ID>, "value": "<品牌名>" }]
        }
      ],
      "images": ["https://<公开云存储域名>/<主图>.jpg"],
      "primary_image": "https://<公开云存储域名>/<主图>.jpg",
      "price": "<价格字符串，如 1000>",
      "currency_code": "RUB",
      "vat": "0.1",
      "depth": 10,
      "width": 150,
      "height": 250,
      "dimension_unit": "mm",
      "weight": 100,
      "weight_unit": "g"
    }
  ]
}
```

**「快速上品」必须填的字段**（`[FACT]` schema 必填 14 项）：`offer_id`、`name`、`description_category_id`、`type_id`、`attributes`、`images`、`price`、`vat`、`depth`、`width`、`height`、`dimension_unit`、`weight`、`weight_unit`。
`[FACT]` S2 描述额外强制："**真实体积和重量特性**: `depth`, `width`, `height`, `dimension_unit`, `weight`, `weight_unit`。请勿在请求中跳过这些参数，也不要指定0。"；"为连接两张卡片，请对每张卡片传递 `9048` 在 `attributes` 中"。
`[未核实]` 示例中的 `id:4191 = 描述`、`id:85 = 品牌` 语义来自官方示例推断，schema 未显式命名属性语义；上品前需用 `/v1/description-category/attribute` 按目标类目复核。

---

## 6. 标题与描述的约束

`[FACT]` 长度：`name` schema 原文"至500字符"（S2 `v3ImportProductsRequestItem.name`；S1 行 3134 `name string <= 500 characters`）。`offer_id` 至 50 字符（S2 同 schema）。
`[FACT]` **冲突证据**：S1 行 33998（`/v3/product/import` 错误表）`name_too_long` — "商品名称过长。最大长度为255个字符。有关商品标题的更多信息，请参阅卖家知识库"；同表行 33999 指向知识库。→ `[未核实]` 500（schema）与 255（错误文案）不一致，需实测确认实际生效上限；建议生成标题时按更保守的 255 字符控制。
`[FACT]` 描述：无独立顶层字段，通过 `attributes` 承载（见 §2.2 / §4）；S1 行 3394 官方示例为俄语长文本。
`[FACT]` HTML：S2 `/v3/product/import` 描述 "HTML标签可用于某些特征"（并非所有字段）。
`[未核实]` 标题/描述的字符黑名单、禁用词、SEO 建议、语种强制要求（是否必须俄语）——S1/S2 均未提供具体规则，只有外链 `https://help.lotmi.cn`（卖家知识库，不在本地资料内）。`language` 参数只是回复语言，与标题语言无关（见 §3）。需求对接时不可编造禁用词清单。

---

## 7. 批量上品限制

`[FACT]` **单请求上限 100 个商品**：S2 `/v3/product/import` 描述 "一次请求最多可转移100种商品。每个商品都是数组中的单独元素 `items`。"；S1 行 164 同。
`[FACT]` **异步 + 逐项状态**：响应 `task_id`（S2 `v3ImportProductsResponse` 示例 `{"result":{"task_id":172549793}}`）；`POST /v1/product/import/info`（`ProductAPI_GetImportProductsInfo`）请求体（S2 schema `productGetImportProductsInfoRequest`）按 `task_id` 查询；响应 `productGetImportProductsInfoResponse.result.items[]` 每项含 `offer_id`、`product_id`、`status`、`errors`，`status` 枚举（S2 `GetImportProductsInfoResponseResultItem.status`）：`pending`（排队中）/ `imported`（成功）/ `failed`（失败）/ `skipped`（无变更未更新）；官方响应示例 `{"result":{"items":[{"offer_id":"143210608","product_id":137285792,"status":"imported","errors":[]}],"total":1}}`。
`[FACT]` 逐项错误结构 `v1ItemError`：`code`、`message`、`state`、`level`、`description`、`field`、`attribute_id`、`attribute_name` → 可定位到具体字段/属性。
`[FACT]` **限流**：S1 行 135/144 "同一 Client ID 每秒最多 50 个请求"（详见 B，不展开）；`/v3/product/import` 另有每分钟/每日商品操作数限制，超限 HTTP `429`，错误写在 `message`，响应头 `Item-Retry-After`（距重置分钟数；每日限制指距莫斯科 03:00 的时间）、`Item-Rate-Limit-Remaining`（重置前剩余操作数）；S2 429 示例 `{"code":"RESOURCE_EXHAUSTED","message":"You have reached operation items limits. Retry after 120 seconds. Remaining 10 items"}`；超限错误码 `item_limit_exceeded`。
`[FACT]` 配额查询：`POST /v4/product/info/limit`（`ProductAPI_GetUploadQuota`，摘要"品类限制、商品的创建和更新"）响应 `v4GetUploadQuotaResponse`：`daily_create`（`limit`/`usage`/`reset_at`，`-1` 为无限）、`daily_update`（同）、`total`（`limit`/`usage`/`quota_by_category`）、`operation_limits`（`limit` 每分钟可创建商品数，`limit_type` 枚举 `UNSPECIFIED`/`RATE_LIMIT_PER_MINUTE`）。
`[FACT]` 常见导入失败码（S1 行 33974–34012，`/v3/product/import` 表）：`SPU_already_exists`（同特征商品已存在）、`product_is_not_created`（未过审不能更新库存）、`Incorrect_density`（密度=重量×1000÷(高×宽×深)，允许 0.001–13.55）、`error_attribute_values_empty`、`missing_dimension`、`EMPTY_REQUIRED`、`all_image_failed`/`all_image_unprocessed`（"通过链接下载图片失败…请检查链接无误、可公开访问且无需授权"）、`price_out_of_range`、`old_price_less_than_price`、`vat_invalid`。
`[推理]` ERP 应实现：100 件/批切片、`task_id` 轮询、`status` 分级重试（`failed` 按 `field`/`attribute_id` 修正后重提，`skipped` 跳过）、429 按 `Item-Retry-After` 退避。

---

## 8. 对「快速上品 ERP」的启示

### 8.1 可行性矩阵（独立交付物：「快速上品」可行性矩阵）

| 环节 | 可自动化程度 | 依据（来源） | 风险 / 备注 |
| --- | --- | --- | --- |
| 图片→俄语标题生成 | 高（生成）+ 需校验 | `name` 为必填文本字段（S2 `v3ImportProductsRequestItem.name`）；`name_too_long` 255/500 冲突（S1 行 33998） | 禁用词/SEO/语种规则本地未见；按 ≤255 保守生成 + 人工抽检 |
| 图片→描述生成 | 中 | 描述走 attributes（S1 行 3394 `id:4191` 俄语长文本）；`id:4180` 名称示例 | 属性 ID 语义需按目标类目复核（未核实） |
| 图片托管为公网 URL | 必须外部化 | 全部图片字段均为 URL；`all_image_failed` 要求"可公开访问且无需授权"（S1 行 34000） | **API 无二进制上传端点**；需先上传到公共云存储拿到 URL |
| 主图/图片顺序 | 高 | `images` 数组顺序即展示顺序，`primary_image` 指定主图，缺省取第一张（S2 描述） | `primary_image` 存在时 `images` 最多 29 张；总计 ≤30 |
| 类目树/类型选择 | 半自动（拉数据）+ 人工决策 | `/v1/description-category/tree` "不同类别佣金不同，请慎重选择"（S2） | 佣金/合规影响大，建议人工确认叶子类目与 type_id |
| 必填属性填充 | 高（识别）+ 人工兜底 | `is_required` 字段（S2 `v1GetAttributesResponseAttribute`）；字典值可用 `attribute/values`/`search` 匹配（S2） | 不同类目属性不同；`is_aspect` 属性交付后不可改（S2 描述） |
| 尺寸/重量 | 低（需实物） | schema 必填且"不要跳过、不要指定0"（S2）；密度校验 0.001–13.55（S1 行 33981） | 无法由图生成，需称量/测量或人工录入 |
| 价格/币种/VAT | 中 | `price`/`vat` 必填，`currency_code` 须匹配账户设置（S2） | 币种错配直接报错；VAT 需按经营主体合规设定 |
| 批量提交与状态轮询 | 高 | 100 件/请求、`task_id`、`/v1/product/import/info` 逐项状态（S2/S1 行 164–168） | 429/Item-Retry-After 退避；配额 `/v4/product/info/limit` |
| 平台审核 | 不可自动化（等待） | "通常审核需要不到一天"（S1 行 170）；`moderate_status`（S2） | 需轮询状态；失败按 `errors` 修正 |
| 设置库存开卖 | 可自动化（需前置条件） | "只有设置库存商品才开始销售"（S1 行 200）；`/v2/products/stocks`（S1 行 208） | 需仓库/库存 ID 与实物库存数据 |
| 可见性（Select） | 条件自动化 | `/v1/product/visibility/set` Beta，仅 Select 卖家（S2） | Beta + 门槛，需确认店铺是否已开通 |

### 8.2 明确结论

- `[FACT]+[推理]` **可自动化**：AI 生成俄语标题/描述、图片预处理并上传到公网拿 URL、拉取类目树与属性表、按 `is_required` 生成属性清单、字典值匹配、100 件/批提交、`task_id` 轮询与失败重试、库存/价格更新。
- `[FACT]+[推理]` **必须人工介入**：最终类目/type_id 确认（佣金差异 + 只能选叶子）、实物尺寸/重量与密度、VAT/币种/价格策略、标题禁用词与合规终审（规则在本地未见）、审核失败后的内容修正。
- `[未核实]` 需验证：图片像素/大小限制、标题 255 vs 500 上限、禁用词/SEO 规则、描述属性 ID 语义、`moderate_status` 枚举、后台手动上品界面步骤、是否有沙箱（B 已列未见）。

---

## 9. 开放问题清单

1. 图片**像素/体积/比例/背景/水印**规则？（S1/S2 只有格式 JPG/PNG 与数量 30，细则在知识库外链）→ 需取得 `help.lotmi.cn` 图片要求原文或实测。
2. `name` 长度上限到底是 500（schema）还是 255（`name_too_long` 错误文案）？→ 需沙箱/联调验证。
3. 标题/描述是否有字符黑名单、SEO 建议、强制俄语？→ S1/S2 未见，需知识库或客服确认。
4. 描述属性 `id:4191`、名称属性 `id:4180/9048`、品牌 `id:85` 的语义是否跨类目通用？→ 需用 `/v1/description-category/attribute` 按目标类目核对。
5. `moderate_status` / `validation_status` 完整枚举与失败态含义？→ S2 schema 未给枚举。
6. `/v1/product/import/info` 请求体是否按 `task_id` 查询（S1 行 168 说是，S2 请求 schema 需实测确认字段名）？
7. 后台（seller center）手动上品界面步骤与字段？→ 未登录，未见。
8. 是否有沙箱/测试环境？→ B 已记录未见，需联调确认。
9. 「图片生成标题并上架」链路中，图片托管服务选型（公网可访问、无需授权、JPG/PNG）由谁提供？→ 需求方确认。

---

## 附：本次调研未做的事

- 未写/改任何业务代码；未跑任何真实 API；未读取或输出 `api-key.env` 值。
- 未抓取文档站（反爬），全部依据本地 S1/S2/S1b/B/C。
- 调研中曾使用临时只读解析脚本提取 swagger 字段（均已删除），未修改任何现有代码或既有文档。
