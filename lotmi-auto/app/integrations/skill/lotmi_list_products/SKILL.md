---
name: lotmi-list-products
description: 分页读取 Lotmi 商品列表，支持状态筛选（只读）；内部调用统一 FastAPI 领域接口。
---

# lotmi.list_products

## 参数 schema

```json
{
  "type": "object",
  "properties": {
    "cursor": { "type": "string", "description": "分页游标，首页留空" },
    "limit": { "type": "integer", "minimum": 1, "maximum": 200, "default": 50 },
    "status": { "type": "string", "enum": ["active", "inactive", "draft"] }
  },
  "additionalProperties": false
}
```

## 调用说明

- 内部接口：`GET /api/products?cursor=&limit=&status=`。
- 输出统一信封：`data = {items: ProductDTO[], cursor, has_more}`。
- 时间统一 ISO8601/UTC，金额含 currency，状态已归一化。
- 演示数据必须标注「演示数据/Mock」。
