# 试跑记录：快速上品首单 dry-run（LOTMI-LISTING-001）

- **record_id**: TRIAL-20261212-LISTING-001
- **日期**: 2026-12-12 11:15–11:20 GMT+8
- **执行人**: team-lead（WorkBuddy），使用已验收实现（145 测试基线）
- **输入**: 用户商品图 `微信图片_20261207113831_12_1487.png`（粉色豹纹女式马术骑行夹克，立领/拉绒内里/隐形口袋/-10°C）；实物数据由用户指示"先编一个"
- **性质**: 只读 + dry-run，**零真实写**（result_dryrun.json: real_http_writes=0）

## 一、图床语料重大发现

1. **列表接口 `/v3/product/list` 的 name 全为货号**（F-108/Y-121 等 41 条），不是商品标题 → `export_title_corpus` 拿到的语料无效。
2. **回退 `/v3/product/info/list` 详情接口（只读探针）成功**：HTTP 200，提取真实俄语标题 3 条。
3. **历史标题直接命中同款**：`Куртка для верховой езды женская, утепленная флисовая, леопардовый принт, розовая, на молнии, стойкий воротник`（马术骑行女式夹克/加绒/豹纹/粉色/拉链/立领）——与用户图片几乎完全对应，「复用以往标题数据」策略成立。
4. **工程遗留（待小增量）**：`/v3/product/info/list` 不在 `EndpointContract`；`export_title_corpus` 需升级为"列表拿 product_id → 详情拿标题"两跳路径。已在本试跑以探针方式验证可行性。

## 二、AI 组题（语料词块 + 图片新词）

主标题（title_source=history_reuse，118 字符）：
> Куртка для верховой езды женская, утепленная флисовая, леопардовый принт, розовая, на молнии, стойкий воротник

候选（title_candidates）：
1. 原题整条复用（同款）
2. +图片新词：скрытый карман（隐形口袋）/ приталенный силуэт（收腰）
3. 重组变体：молния до воротника / комфорт при -10°C

分词匹配：20 词块命中（unigram/bigram/trigram，词块如 «утепленная флисовая» «леопардовый принт»）。

## 三、编造实物表（演示值，真实提交前必须替换）

| 字段 | 值 | 备注 |
|---|---|---|
| depth/width/height | 300/250/80 mm | 发货盒尺寸（编造） |
| weight | 520 g | 女式软壳估重（编造） |
| price / vat | 3490 RUB / 0.1 | 编造 |
| 类目/type_id | 17036735 / 97672 | **占位**，沿用 e2e 夹具，真实提交前须按类目树人工确认 |
| offer_id | AI-TRIAL-001 | 自动生成 |

## 四、dry-run 全链路证据

| 步骤 | 结果 |
|---|---|
| 宽松导入 strict=False | 1 行，offer_id/类目/type_id → pending_selection |
| 图床（Mock） | `https://mock.invalid/<sha256>` 确定性 URL |
| 草稿确认 | needs_review 三项 demo 复核 → CONFIRMED |
| 提交闸门拦截 | 未补齐行被 `ListingValidationError` 正确拦截（宽松未绕过闸门）✅ |
| build_batch | 14 字段拼装 OK，1 件 1 批 |
| prepare | dry_run=true，canonical_digest=a2972a0f83c6f4cf… |
| commit（未解锁） | 被拒（fail-closed；观察：错误码为 E_AUTH=二次凭据校验先触发，非 E_DRY_RUN，语义可后续核对，不阻塞） |
| submitter | dry_run=true，submitted=0 |
| **真实 HTTP 写** | **0** ✅ |

## 五、下一步（真实上品需用户决策）

1. 确认候选标题 + 替换真实实物数据（尺寸/重量/价格）+ 按类目树确认类目/type_id
2. 提供 COS 凭证（env）→ 图床切真实 → **H1 探针**（1 件测试商品验证 Lotmi 能下载 COS 图片）
3. 书面批准 + `ALLOW_REAL_WRITE=true` + 独立二次凭据 → 阶段 5 真实提交
4. 小工程项：`/v3/product/info/list` 进契约 + export_title_corpus 两跳化 + commit 未解锁错误码语义核对
