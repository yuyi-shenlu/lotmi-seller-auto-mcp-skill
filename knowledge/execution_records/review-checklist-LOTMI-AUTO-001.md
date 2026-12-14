# 执行审查检查清单（LOTMI-AUTO-001）

供执行审查 Agent 在架构审查与实现审查两个阶段使用。审查结论写入 `review-report-LOTMI-AUTO-001.md`。

## 阶段一：架构审查（ARCHITECTURE_REVIEW）
- [ ] 门禁 A：任务卡 `baseline_diagnosis_refs` 非空，且架构文档第 3 章引用了具体依据
- [ ] 门禁 B：每个核心假设都有合法验证状态（`verified` / `verified_in_literature` / `unverified_minimal_probe` / `unverified_high_risk`）
- [ ] 门禁 B：每个未验证假设都附最小探针计划（描述 / 成本 / 成功失败标准）
- [ ] 架构文档 13 章节齐全
- [ ] 四大域模块边界清晰，且一期 MVP 范围明确、理由充分
- [ ] 接口切换抽象层已设计（应对 2027-02/03 老接口关停）
- [ ] 密钥管理：从 env 读取、不落日志/文档
- [ ] dry-run / 人工确认闸门 / 审计日志已设计
- [ ] AI 自动决策一期限定为「建议 + 人工确认」，并列明升级前提
- [ ] Skill / MCP / WorkBuddy 工具有契约草案与权限级别
- [ ] 风险与回滚方案、测试策略覆盖任务卡验收标准

## 阶段二：实现审查（EXECUTION_REVIEW）
- [ ] 实现与已批准架构基线一致，未擅自改技术栈或扩范围
- [ ] 代码未硬编码密钥，日志未输出密钥
- [ ] 单元测试 / 集成测试真实执行，有证据（命令与输出摘要）
- [ ] dry-run 与人工确认闸门实际可用
- [ ] 错误码归一化、限流退避有测试覆盖
- [ ] 实现报告字段完整（task_id / baseline_version / changed_files / tests_executed / test_results / known_issues / deviations / remaining_work）
- [ ] 未做未经批准的生产写操作或部署

## 严重级别定义
CRITICAL / HIGH / MEDIUM / LOW / INFO

## 结论选项
PASS / REJECT / HUMAN_DECISION_REQUIRED
