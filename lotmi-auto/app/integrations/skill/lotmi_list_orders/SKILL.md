---
name: lotmi-list-orders
description: 分页读取 Lotmi 订单/货件列表（只读）；内部调用统一 FastAPI 领域接口。
---

# lotmi.list_orders

## 参数 schema

```json
{
  "type": "object",
  "properties": {
    "cursor": { "type": "string" },
    "limit": { "type": "integer", "minimum": 1, "maximum": 200, "default": 50 },
    "status_from": { "type": "string", "description": "起始时间或状态（演示环境）" },
    "status_to": { "type": "string", "description": "结束时间或状态（演示环境）" }
  },
  "additionalProperties": false
}
```

## 调用说明

- 内部接口：`GET /api/orders?cursor=&limit=&status_from=&status_to=`。
- 输出统一信封：`data = {items: OrderDTO[], cursor, has_more}`。
- GRS/FBS/FBP 差异在订单域 DTO 中归一化；一期只做只读。
