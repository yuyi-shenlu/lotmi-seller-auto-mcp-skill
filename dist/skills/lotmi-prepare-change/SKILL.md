---
name: lotmi-prepare-change
description: 为写操作生成 dry-run 提议与确认令牌；不调用写接口（写:dry-run）。
---

# lotmi.prepare_change

## 参数 schema

```json
{
  "type": "object",
  "properties": {
    "op": { "type": "string" },
    "target": { "type": "string" },
    "payload": { "type": "object" },
    "actor": { "type": "string", "description": "提议人身份" },
    "ttl_seconds": { "type": "integer", "default": 300 }
  },
  "required": ["op", "target", "actor"],
  "additionalProperties": false
}
```

## 调用说明

- 内部接口：`POST /api/changes/prepare`。
- 摘要覆盖 `op/target/payload/actor/expires_at`，由独立 `CONFIRM_SIGNING_KEY` 签名，**不使用 Api-Key**。
- 服务端仅存 token 哈希与摘要，状态 `prepared`；返回 `confirm_token` 给调用方。
- 该 Skill 仅 dry-run，不执行写操作；真实写能力须阶段 5 单独立项 + 人工批准。
