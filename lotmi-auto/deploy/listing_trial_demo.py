"""一次性试跑演示（LOTMI-LISTING-001 首单 dry-run）。

两阶段：
  python deploy/listing_trial_demo.py corpus            # 阶段A：只读拉历史标题 → 分词 → 关键词匹配
  python deploy/listing_trial_demo.py dryrun <draft>    # 阶段B：表格→草稿→闸门→commit(未解锁)→dry-run

只读 + dry-run：零真实写、零密钥输出。演示用类别ID为占位，真实提交前须按类目树人工确认。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

TRIAL_DIR = PROJECT_ROOT / "data" / "trial"
TRIAL_DIR.mkdir(parents=True, exist_ok=True)

from app.api.client import SellerApiClient  # noqa: E402  (_WriteCountingClient 基类)

IMG_KEYWORDS = [  # 图片识别关键词（俄语），由 WorkBuddy 看图得出
    "куртка", "женская", "флис", "зимняя", "розовый",
    "леопард", "принт", "верховая", "спорт", "мягкая",
]

# 演示占位类目/类型（沿用 e2e 夹具数值；真实提交前必须按 /v1/description-category/tree 人工确认）
DEMO_CATEGORY_ID = "17036735"
DEMO_TYPE_ID = "97672"


def phase_corpus() -> None:
    """只读导出语料。列表接口 name 若为货号（无空格/无西里尔），回退 /v3/product/info/list 详情拿真实标题。"""
    import re

    import httpx

    from app.api.factory import build_client
    from app.config import ApiProvider, Settings
    from app.listing.drafting.title_corpus import match_tokens, tokenize_titles
    from app.listing.drafting.workbuddy_bridge import export_title_corpus

    settings = Settings(api_provider=ApiProvider.OZON_COMPAT)
    client = build_client(settings)
    corpus = export_title_corpus(client)
    looks_like_sku = corpus and all(
        (not re.search(r"[А-Яа-яёЁ]", t)) and len(t) <= 16 and " " not in t.strip()
        for t in corpus)
    if looks_like_sku:
        print("[corpus] 列表接口 name 全为货号（F-108 等）→ 回退 /v3/product/info/list 详情接口（只读探针）")
        # 归一化响应为顶层 items（无 result 包裹层）
        items = client.list_products(limit=100).get("items") or []
        pids = []
        for it in items:
            pid = it.get("product_id") or it.get("id")
            if pid:
                pids.append(int(pid))
        print(f"[corpus] product_id 数={len(pids)}")
        headers = {
            "Client-Id": settings.client_id.get_secret_value(),
            "Api-Key": settings.api_key.get_secret_value(),
            "Content-Type": "application/json",
        }
        resp = httpx.post(settings.base_url + "/v3/product/info/list",
                          headers=headers, json={"product_id": pids},
                          timeout=30)
        print(f"[probe] /v3/product/info/list → HTTP {resp.status_code}")
        resp.raise_for_status()
        info_items = resp.json().get("items", [])
        corpus = []
        for it in info_items:
            name = (it.get("name") or "").strip()
            if name and re.search(r"[А-Яа-яёЁ]", name):
                corpus.append(name)
        seen: set[str] = set()
        corpus = [t for t in corpus if not (t in seen or seen.add(t))]
        print(f"[corpus] 详情接口提取真实俄语标题 {len(corpus)} 条")
    print(f"[corpus] 历史标题 {len(corpus)} 条（去重后）")
    for t in corpus[:10]:
        print(f"  - {t[:100]}")
    vocab = tokenize_titles(corpus)
    total = len(vocab.unigrams) + len(vocab.bigrams) + len(vocab.trigrams)
    print(f"[vocab] 词块总数={total}（uni={len(vocab.unigrams)} bi={len(vocab.bigrams)} tri={len(vocab.trigrams)}）")
    matched = match_tokens(vocab, IMG_KEYWORDS)
    print(f"[match] 命中 {len(matched)} 个词块：")
    for m in matched[:30]:
        print(f"  · {m.display}  freq={m.count}  gram={m.gram_size}  ex={m.examples[:2]}")
    (TRIAL_DIR / "corpus_tokens.json").write_text(
        json.dumps({"corpus": corpus, "matched": [
            {"token": m.display, "freq": m.count, "gram": m.gram_size,
             "examples": m.examples} for m in matched]},
            ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[saved] {TRIAL_DIR / 'corpus_tokens.json'}")


def _write_trial_csv(path: Path, *, lenient: bool) -> None:
    import csv
    row = {
        "offer_id": "" if lenient else "AI-TRIAL-001",
        "description_category_id": "" if lenient else DEMO_CATEGORY_ID,
        "type_id": "" if lenient else DEMO_TYPE_ID,
        "depth": "300", "width": "250", "height": "80",  # 发货盒尺寸（编造演示值）
        "dimension_unit": "mm",
        "weight": "520", "weight_unit": "g",             # 女式软壳夹克估重（编造演示值）
        "price": "3490", "vat": "0.1",
        "image_paths": str(TRIAL_DIR / "jacket-1.png"),
    }
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys()))
        w.writeheader()
        w.writerow(row)


def phase_dryrun(draft_path: str) -> None:
    from app.api.errors import AppError
    from app.listing.table_import.schema import ListingValidationError
    from app.config import Settings
    from app.listing.drafting.draft_schema import parse_draft_json
    from app.listing.drafting.review import assert_all_confirmed, confirm_item, resolve_needs_review
    from app.listing.drafting.workbuddy_bridge import export_title_corpus
    from app.listing.image_host.factory import create_image_host
    from app.listing.orchestration.batch_builder import build_batch, slice_batches
    from app.listing.orchestration.batch_gate import BatchGate
    from app.listing.orchestration.submitter import BatchSubmitter
    from app.listing.table_import.schema import fill_auto_offer_ids
    from app.listing.table_import.validator import load_and_validate

    settings = Settings(db_path=str(TRIAL_DIR / "trial_gate.db"),
                        confirm_signing_key="trial-demo-key-not-for-real-0001",
                        allow_real_write=False)

    # ① 宽松导入（一图流：offer_id/类目/type_id 留空）
    csv_lenient = TRIAL_DIR / "trial_lenient.csv"
    _write_trial_csv(csv_lenient, lenient=True)
    rows = load_and_validate(csv_lenient, strict=False)
    print(f"[table] 宽松导入 {len(rows)} 行；offer_id/类目/type_id → pending_selection")
    assigned = fill_auto_offer_ids(rows, "TRIAL")
    print(f"[table] 自动 offer_id: {assigned}")

    # ② 图床（Mock 演示；真实提交前切 COS 并跑 H1 探针）
    host = create_image_host(settings)
    urls = [host.upload(str(TRIAL_DIR / "jacket-1.png"))]
    print(f"[image] mock URL: {urls[0][:60]}...")

    # ③ 草稿（WorkBuddy 组题 JSON，阶段A语料匹配输出已供组题）
    batch = parse_draft_json(Path(draft_path).read_text(encoding="utf-8"))
    item = batch.items[0]
    item.offer_id = rows[0].offer_id  # 与自动 offer_id 对齐
    for img, url in zip(item.images, urls):
        img.public_url = url
        img.upload_status = "ok"
    # 演示：needs_review 全部标记为已复核（真实提交前由用户终审）
    for tag in list(item.needs_review):
        resolve_needs_review(item, tag)
    confirm_item(item)
    assert_all_confirmed(batch.items)
    print(f"[draft] title={item.name_ru[:60]}... source={item.title_source} confirmed")

    # ④ 提交前硬闸门演示：pending 行未补齐 → build_batch 必须拦截
    try:
        build_batch([(item, rows[0])])
        raise SystemExit("!! 缺陷：pending 行未被拦截（不应到达此处）")
    except (AppError, ListingValidationError) as e:
        print(f"[gate] 未补齐行被正确拦截: {getattr(e, 'code', type(e).__name__)}")

    # ⑤ 用户选择类目（演示占位）后补齐 → strict 重导 → build_batch 通过
    csv_full = TRIAL_DIR / "trial_filled.csv"
    _write_trial_csv(csv_full, lenient=False)
    rows_full = load_and_validate(csv_full, strict=True)
    rows_full[0].offer_id = rows[0].offer_id
    payload_items = build_batch([(item, rows_full[0])])
    assert len(payload_items[0]) >= 14
    print(f"[batch] 14字段拼装 OK（{len(payload_items)} 件，1 批）")
    print(f"[batch] demo类目={DEMO_CATEGORY_ID}/type={DEMO_TYPE_ID}（占位，真实提交前须按类目树确认）")

    # ⑥ 闸门 prepare（复用 ConfirmationGate）
    gate = BatchGate(settings, approval_verifier=_FailClosedVerifier())
    prepared = gate.prepare_batch(batch.batch_id, payload_items, actor="workbuddy-trial")
    print(f"[gate] prepare OK: dry_run={prepared['dry_run']} digest={prepared['canonical_digest'][:16]}...")

    # ⑦ commit（未解锁：fail-closed + ALLOW_REAL_WRITE=false）→ 必须拒绝
    try:
        gate.commit_batch(batch.batch_id, payload_items, prepared["confirm_token"],
                          "confirmer-demo", "second-cred-12345", approval_ref="NONE")
        raise SystemExit("!! 缺陷：未解锁 commit 竟然通过（不应到达此处）")
    except AppError as e:
        print(f"[gate] 未解锁 commit 被正确拒绝: {e.code.value}")

    # ⑧ 提交器 dry-run
    client = _WriteCountingClient()
    submitter = BatchSubmitter(client)
    result = submitter.submit(slice_batches(payload_items)[0], unlocked=False)
    print(f"[submit] dry_run={result['dry_run']} submitted={result['submitted']}")
    assert client.write_calls == []

    out = TRIAL_DIR / "result_dryrun.json"
    out.write_text(json.dumps({
        "batch_id": batch.batch_id, "offer_id": rows[0].offer_id,
        "title": item.name_ru, "title_source": item.title_source,
        "candidates": item.title_candidates, "images": urls,
        "prepare": {"dry_run": prepared["dry_run"],
                     "canonical_digest": prepared["canonical_digest"],
                     "expires_at": str(prepared["expires_at"])},
        "commit_unlocked": False, "submit": result,
        "real_http_writes": len(client.write_calls),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[saved] {out}")
    print("RESULT: 全链路 dry-run 完成，真实 HTTP 写 = 0")


class _FailClosedVerifier:
    def verify(self, approval_ref: str) -> bool:
        return False  # 试跑阶段 fail-closed


class _WriteCountingClient(SellerApiClient):
    def __init__(self) -> None:
        self.read_calls: list[str] = []
        self.write_calls: list[str] = []

    def get_seller_info(self, *, request_id=None):
        return {}

    def list_warehouses(self, *, request_id=None):
        return {}

    def list_products(self, *, cursor=None, limit=50, status=None, request_id=None):
        return {}

    def list_orders(self, *, cursor=None, limit=50, status_from=None, status_to=None, request_id=None):
        return {}

    def create_product(self, *, items, request_id=None):
        self.write_calls.append("create_product")
        raise AppError(-1, "locked")  # pragma: no cover


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "corpus":
        phase_corpus()
    elif len(sys.argv) >= 3 and sys.argv[1] == "dryrun":
        phase_dryrun(sys.argv[2])
    else:
        print(__doc__)
