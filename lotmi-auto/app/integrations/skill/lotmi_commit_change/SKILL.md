---
name: lotmi-commit-change
description: 写操作确认提交契约占位；阶段 1-3 默认禁写，返回 E_DRY_RUN。
---

# lotmi.commit_change

## 参数 schema

```json
{
  "type": "object",
  "properties": {
    "confirm_token": { "type": "string" },
    "confirm_actor": { "type": "string", "description": "确认人身份，必须不同于提议人" },
    "confirm_credential": { "type": "string", "description": "独立二次确认凭据" }
  },
  "required": ["confirm_token", "confirm_actor", "confirm_credential"],
  "additionalProperties": false
}
```

## 调用说明

- 内部接口：`POST /api/changes/commit`（阶段 1-3 固定返回 `E_DRY_RUN`）。
- 生产契约顺序：确认人身份+二次凭据 → 摘要逐字节比对 → 未过期且 prepared → 单条 SQL 原子消费（影响行数=1）→ 执行写。
- `confirm_token` 单独泄露不足以执行写；提议人不得自批。
- 真实启用前需阶段 5 人工批准，并由独立二次凭据体系承接校验。
