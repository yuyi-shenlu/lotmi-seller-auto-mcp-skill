# 审查报告：LOTMI-PUBLISH-DIRECT-001 实现阶段（第 2 轮复审）

## 元信息

- **review_report_id**: `RR-LOTMI-PUBLISH-DIRECT-001-impl-02`
- **task_id**: LOTMI-PUBLISH-DIRECT-001
- **review_stage**: implementation（第 2 轮返工后独立复审）
- **关联上一轮**: `RR-LOTMI-PUBLISH-DIRECT-001-impl-01`（REJECT）
- **审查时间**: 2026-12-12T17:30:00+08:00
- **审查 Agent**: execution_reviewer（未改任何源码/配置/文档）
- **架构基线**: v1.2.1
- **方式**: 只读代码核验 + 官方 swagger 交叉核对 + 亲测两套测试；零 Lotmi 请求、未联网/SSH/部署、未回显凭证

## 结论

**verdict**: **PASS**

上一轮 H1 + M1–M5 + L4 共 7 项已逐条核到真实改动，**H1 与 M1 实质成立**，回归项未破。亲测 server **130 passed / exit 0**、lotmi-auto **145 passed / exit 0**。剩 3 项 LOW（文档端口、`/recover` 状态前置、CGNAT 段）属非阻塞加固，无 CRITICAL/HIGH/MEDIUM，不构成第 3 轮返工理由（`retry_count` 已 2）。依架构 §1，白名单未打通前不得声称"可发布"。

## 发现列表

### CRITICAL / HIGH / MEDIUM

无。

### LOW（本轮新增）

| # | 问题 | 证据 | 影响 / 重测标准 |
|---|------|------|----------------|
| L6 | 端口文档不一致：报告 `:100/:121/:123/:152` 与架构 `§5.2:118` 写 8000，代码 `main.py:286`、`lotmi-api.service:12`、`nginx:38`、`rollback.sh:33` 均 18100，且未列入"偏离" | 同上 | 运维找错端口，运行无影响；报告改 18100 或补偏离条目 |
| L7 | `/recover` 无状态前置：`main.py:230-240`、`publisher.py:430-472` 只校 reason 与"无 task_id"，可在 DRAFT 上直接置 `CONFIRMED`+`REQUESTED`，绕过 `_missing_fields`（`main.py:173-188`） | 同上 | 已认证单人可跳过确认闸；预检仍拦核心缺项；加 `status=='SUBMITTED'` 前置 + 400 用例 |
| L8 | `is_non_public_host` 未拦 100.64.0.0/10：实测 `100.64.0.1 -> False`（`preflight.py:283-303`）；IPv6 与 0.0.0.0/169.254/198.18/192.0.0.1 已拦 | 同上 | 仅人工把基址设为 CGNAT 时误放行；补判定与参数化用例 |

### INFO

- **I7** unknown 后人工 `recover` 会再发一次写（设计如此，有审计）；建议前端文案强调"先到后台核对"。
- **I8** `images.sha256` 全表唯一（`store.py:50`）：同图不能复用到两个草稿，批量复用同图时第 2 件 ingest 会 failed（响亮失败）。
- **I9** `/healthz` 每次打上游（L5，按要求记已知问题 #6）。
- **I10** 崩溃恢复会把"DONE 已落盘、run 未收口"再收口为 unknown（`publisher.py:497-500`，报告已知问题 10 已披露），方向保守。
- **I11** 门禁 C 留痕：无独立调研子代理、架构师 PM 代行，任务卡已记录。
- **I12** `api-key.env`、`公司服-root.env` 仅核存在性，shipped code 无引用。

## 上一轮发现逐条修复结论

| 项 | 结论 | 证据 |
|---|------|------|
| **H1** | **已修复（成立）** | `publisher.py:526-538` `run_once()` 先 `scan_inbox`；`:540-546` `run_forever` 调 `run_once`（单元 `python -m app.publisher` 链到 `main()`）；`:528-532` 扫描异常不退出；`ingest.py:211-221` 单文件 `Exception`+`continue`；`:239-256` `main()`/`__main__` CLI；`server/deploy/` 仅 2 个 `.service`，`crontab|OnCalendar|.timer` 为空。用例 `test_run_forever_scans_inbox`（`:310`）在 sleep 抛哨兵跳出后断言草稿已入库，属运行时断言非自证 |
| **M1** | **已修复（成立）** | 写前意图 `:253-255` 先于 `import_products:256`；task_id 立即落盘 `:267-269`；重启命中 `OPEN_STATES=(submitting,submitted)`（`:46`）：有 task_id 只 `_resume_poll`（`:344`），无则 `_mark_unknown`（`:310`）**先写 DONE**（`:325`）再置 unknown；unknown 不在 OPEN_STATES、DONE 又被 `store.py:303-315` 排除 → 下一轮为空，**不会被当待处理重发**。`_finish:499` 先 DONE 后 `update_run:500`。`test_crash_after_write_sent_is_never_resent`（`:350`，`BaseException` 模拟被杀）重启后 `write_calls==0`、`/v3/product/import` 不在调用列、再下一轮空（`:383`）；`test_crash_during_poll_resumes_without_resend` 验证只续轮询 |
| **M2** | **已修复（残留 L7）** | `requery` 只轮询、无 task_id 400（`publisher.py:418-428`、`main.py:221-228`）；`recover` 理由必填并写 `publish_runs(state=manual_recovery, actor=human)`（`:430-472`）；均无需改库；均在 nginx `location /` 的 Basic Auth+limit_req 后（`nginx:34-38`），免认证仅 `/uploads/`（`:20-32`）；前端按钮仅 SUBMITTED（`index.html:420-437`），按 `publish_run.task_id` 互斥禁用 |
| **M3** | **已修复（残留 L8）** | `preflight.py:283-329`（`blocking=(mode==REAL)`）+`:349`；`publisher.py:218-224` 传模式；`install.sh:29-73` 同判定、只校验不打印值、失败中止。real 阻塞用例 `publisher:538` 断言 `write_calls==0`；dry_run 仅告警 `:557` |
| **M4** | **已修复** | `main.py:164-169` 合并、`index.html:300-320` 空值也提交、`payload.normalize_attrs:49-89` 丢脏键；`test_update_merges_attrs_and_keeps_unrendered_optional`、`test_update_can_clear_a_rendered_attr` 通过 |
| **M5** | **已修复（残留 L6）** | 「第 2 轮返工」`:26-93` 与代码一致；L3 措辞 `:179`（未改 install.sh 部署内容）；I5 演练 `:140` 已重跑，我复算 15 字段、attributes 5 条（31/4295/9163/10096/4191）、`write_calls=0` |
| **L4** | **已修复** | `push_draft.py:116-127` 先图片后 JSON、单条 ssh 顺序 `mv`、`:119` `shlex.quote`；ingest 只 glob `*.draft.json`（`ingest.py:200`）→ 看不到半套 |
| **L1** | 已修复 | 架构 §7 `:170` H1=`unverified_minimal_probe`+P9、`:181` H12=`verified_in_literature` |
| **L2** | 已修复 | §2 `:36` 1,452,652 字节，与 swagger 实测一致 |
| **L3** | 已修复 | 报告 `:179` 明示需人工拷 tests + 装 pytest |
| **L5** | 未修（按任务要求） | 报告 `:180` 记 known_issue #6 |
| **I5** | 已修复 | 演练数字已重跑替换，非标注旧结果 |

## 门禁 A/B 核验结论

- **A：通过。** 9 条来源非空且可读（`diagnostic-h1h2h3-probe-20261212.md`、`trial-listing-first-dryrun-20261212.md`、`lotmi-api-console-facts.md`、swagger、`architecture-…-v1.md`、`HANDOVER.md` §5/§6/§8 均存在）；第 6/7/9 条为实测/代码事实，无独立文件（INFO）。
- **B：通过。** H1–H18 全带状态且均在四值内；H1/P9、H12 已订正；P1–P9 均含成本与判定标准；§4 `:88`、§6 `:154`、§9 `:234` 与实现一致（publisher 循环驱动 + CLI，无第三单元）。
- **C：通过（留痕）**：架构师 PM 代行、无独立调研子代理，已记录，不伪造。

## 测试执行证据（亲测）

| 命令 | 真实输出 | 退出码 |
|------|---------|--------|
| `cd C:/Users/admin/Lotmi && ./lotmi-auto/.venv/Scripts/python.exe -m pytest server/tests --basetemp=…/srv2` | `130 passed, 1 warning in 24.97s` | **0** |
| `cd C:/Users/admin/Lotmi/lotmi-auto && ./.venv/Scripts/python.exe -m pytest --basetemp=…/auto2` | `145 passed, 1 warning in 4.87s` | **0** |

未叠 `-q`；唯一告警为 starlette/httpx 弃用提示；全走 `httpx.MockTransport`。另核 `lotmi-auto` 自 15:45 无源码改动（find 空）。

**假覆盖排查**：H1/M1/M2/M3/M4/L4 均断言到运行时行为与库内终态。空档：① 前端 744 行 JS 无自动化；② nginx 对新端点的 Basic Auth、`/uploads/` 三态、systemd、install/rollback 无自动化（靠 P6/P8）；③ `run_forever` 只测一轮；④ 无 `fc00::`/`fe80::`/CGNAT 用例；⑤ L7 前置缺失故无用例。

## 验收标准逐条判定

| # | 标准 | 判定 |
|---|------|------|
| 1 | 上传后可见/可编辑/可确认 | 已满足（代码层），P5 待实测 |
| 2 | 类目/类型与 5 项必填属性下拉 | 部分满足，P3 待实测（字典型才有下拉；历史商无属性取值） |
| 3 | 真实写并含 task_id 与逐项状态 | 需部署后验证（P9） |
| 4 | 不经过项目安全闸门 | 已满足（grep 无引用） |
| 5 | 图片公网可达、无图片错误 | 需部署后验证（P1/H2/H3） |
| 6 | 币种与账户一致 | 已满足（预检注入 CNY） |
| 7 | 失败可定位、不静默、不无限重试、成功回写 PUBLISHED | 已满足（三路径 DONE + 不重发 + 可恢复） |
| 8 | 现有站点与服务未受影响 | 需部署后验证（P6） |
| 9 | 独立审查通过 | 已满足（本报告 PASS） |

## 部署前人类阻塞项

1. Lotmi 后台把 `<SERVER_IP>/32` 加入 API 密钥白名单（H4/P2）。
2. 正式部署需用户单独确认（`install.sh` 需 root；本次未执行、未 SSH）。
3. 真实写授权 1–10 件，代码无件数上限（`process_pending` 处理全部待处理）——人工把关或用户决定加上限（已知问题 7）。
4. 人工生成 `/etc/lotmi/htpasswd`（`htpasswd -B`）与 `/etc/lotmi/lotmi.env`（公网基址、`PUBLISH_MODE=dry_run`）；脚本不生成、不打印值。
5. 确认 nginx 落点（P7：`nginx -T`，宝塔为 `/www/server/panel/vhost/nginx/`，可用 `NGINX_CONF_DIR`）且 `limit_req_zone` 所在文件被 include 进 `http{}`。
6. 端口复核：架构记 8000 已占用、实现用 18100，需 `ss -tlnp` 确认 8090/18100 空闲（P6/P7）。
7. 跑 P4（磁盘仅 11G、无清理逻辑）、P6（部署前后对比）、P8（401/200/200 + 限流）。
8. 建议尽快为 8090 上 HTTPS（H18，用户已接受明文风险）。
9. 服务器 Python 3.11.2 重跑测试需手工拷 `server/tests/`+`pytest.ini` 并装 pytest（L3）。
10. 先 `dry_run` 跑真草稿确认 `write_calls=0` 与 P5，再切 `real` 单件试跑（不传 barcode，记录 H2/H3/H11）。

## 责任 Agent 与后续

- **responsible_agent**: engineer（仅 L6/L7/L8 非阻塞加固，可并入下次常规变更；L6 亦可由 PM 改文档）。
- **required_changes**: 无（PASS）。**不得自动第 3 轮返工**（`retry_count=2` 已满）；部署后若 P1–P9 暴露真实缺陷，升级人类决策。
- **下一步**: PM 推进 D1–D2 人类项；PASS ≠ 可发布，白名单/部署确认完成前不得对外声称可发布。
