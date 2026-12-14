---
name: lotmi-get-seller-info
description: 读取 Lotmi 店铺的卖家信息（只读）；内部调用统一 FastAPI 领域接口，不持有密钥。
---

# lotmi.get_seller_info

## 参数 schema

```json
{ "type": "object", "properties": {}, "additionalProperties": false }
```

## 调用说明

- 内部接口：`GET /api/seller-info`（本机 FastAPI 服务，默认 `http://127.0.0.1:8000`）。
- 领域服务：`DashboardService.get_seller_info()`；不直连 Seller API。
- 输出统一信封：`{ok, data: SellerDTO, error?, request_id}`。
- 演示模式下 `data` 为 Mock 示例数据，必须标注「演示数据/Mock」，不得用于经营决策。
