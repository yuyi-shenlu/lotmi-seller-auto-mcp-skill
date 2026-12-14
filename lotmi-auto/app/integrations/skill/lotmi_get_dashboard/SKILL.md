---
name: lotmi-get-dashboard
description: 聚合读取店铺概览、商品、订单与关键指标（只读）；内部调用统一 FastAPI 领域接口。
---

# lotmi.get_dashboard

## 参数 schema

```json
{
  "type": "object",
  "properties": {
    "range": { "type": "string", "description": "时间范围占位；一期忽略" },
    "limit": { "type": "integer", "minimum": 1, "maximum": 200, "default": 50 }
  },
  "additionalProperties": false
}
```

## 调用说明

- 内部接口：`GET /api/dashboard?limit=`。
- 输出 `DashboardDTO`：`seller`、`warehouses`、`products`、`orders`、`metrics`、`data_mode`、`generated_at`。
- 关键指标：在售 SKU 数、待处理订单数、已送达订单数、低库存 SKU 数、估算销售额。
- `data_mode=mock` 时必须标注「演示数据/Mock」。
