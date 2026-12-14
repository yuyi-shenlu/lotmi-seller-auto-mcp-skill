"""Lotmi 上品草稿箱发布请求监听进程（LOTMI-LISTING-001）。

轮询 WorkBuddy 草稿表，发现「发布请求」字段非空且未处理（非 DONE 前缀）的记录，
自动执行发布流程：表格校验 → 草稿确认 → Mock 图床 → 闸门 prepare → commit（未解锁则拒绝）
→ 提交器 dry-run，并把结果回写「发布结果」字段。

安全约束：ALLOW_REAL_WRITE 固定 false、ApprovalVerifier fail-closed，
真实写零调用（write_calls 计数断言）。真实提交待阶段 5 批准后解锁。

用法：
  python deploy/listing_publish_watcher.py --once            # 单轮
  python deploy/listing_publish_watcher.py --interval 15     # 常驻轮询（秒）
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

TRIAL_DIR = PROJECT_ROOT / "data" / "trial"
PUBLISH_DIR = PROJECT_ROOT / "data" / "publish"
PUBLISH_DIR.mkdir(parents=True, exist_ok=True)

from app.api.client import SellerApiClient  # noqa: E402
from app.api.errors import AppError  # noqa: E402
from app.config import Settings  # noqa: E402

settings_global = Settings(db_path=str(PUBLISH_DIR / "publish_gate.db"),
                           confirm_signing_key="watcher-demo-key-not-for-real-0001",
                           allow_real_write=False)

WB_DB_SCRIPTS = Path(r"C:/Program Files/WorkBuddy/versions/5.13.1/resources/app.asar.unpacked"
                     r"/resources/plugins/workbuddy-builtin/skills/workbuddy-html/scripts/database")
DATABASE_ID = "jtshVF4CP3e9wodUdO8b5P"
PY = "python3"

LOG_PATH = PUBLISH_DIR / "watcher.log"


def log(msg: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def wb_script(name: str, payload: dict | None = None, args: list[str] | None = None) -> dict:
    """调用 WorkBuddy database 脚本（stdin JSON 或命令行参数），返回解析后的 JSON。"""
    cmd = [PY, str(WB_DB_SCRIPTS / name)] + (args or [])
    if payload is not None:
        cmd.append("--stdin")
    proc = subprocess.run(cmd, input=json.dumps(payload, ensure_ascii=False) if payload else None,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    out = (proc.stdout or "").strip()
    if not out:
        raise RuntimeError(f"{name} 无输出: {proc.stderr[:200]}")
    data = json.loads(out)
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(f"{name} 返回错误: {data['error']}")
    return data


def query_drafts() -> list[dict]:
    data = wb_script("query_database_record.py", None,
                     ["--database-id", DATABASE_ID, "--page-size", "200"])
    results = data.get("results", []) if isinstance(data, dict) else data
    out, cursor, guard = list(results), data.get("next_cursor"), 0
    while isinstance(data, dict) and data.get("has_more") and cursor and guard < 50:
        data = wb_script("query_database_record.py", None,
                         ["--database-id", DATABASE_ID, "--page-size", "200",
                          "--start-cursor", cursor])
        out += data.get("results", [])
        cursor = data.get("next_cursor")
        guard += 1
    return out


def update_record(record_id: str, props: dict) -> None:
    wb_script("batch_update_database_records.py",
              {"database_id": DATABASE_ID,
               "records": [{"record_id": record_id, "properties": props}]})


def _num_str(v) -> str:
    """记录里的数字可能带小数（300.0）；整数则去小数点。"""
    n = _num(v)
    return str(int(n)) if n == int(n) else str(n)


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def process_publish(rec: dict) -> str:
    """对单条发布请求执行 dry-run 发布链路，返回结果摘要。"""
    from app.listing.drafting.draft_schema import parse_draft_json
    from app.listing.drafting.review import confirm_item, resolve_needs_review
    from app.listing.image_host.factory import create_image_host
    from app.listing.orchestration.batch_builder import build_batch, slice_batches
    from app.listing.orchestration.batch_gate import BatchGate
    from app.listing.orchestration.submitter import BatchSubmitter
    from app.listing.table_import.validator import load_and_validate

    offer_id = rec.get("offer_id") or ""
    # ① 表格行（用记录里的真实演示值）
    image_name = (rec.get("商品图片") or "jacket-1.png").strip()
    image_path = TRIAL_DIR / image_name
    if not image_path.exists():
        image_path = TRIAL_DIR / "jacket-1.png"
    row = {
        "offer_id": offer_id,
        "description_category_id": (rec.get("类目ID") or "").strip(),
        "type_id": (rec.get("类型ID") or "").strip(),
        "depth": _num_str(rec.get("长mm")), "width": _num_str(rec.get("宽mm")),
        "height": _num_str(rec.get("高mm")), "dimension_unit": "mm",
        "weight": _num_str(rec.get("重量g")), "weight_unit": "g",
        "price": _num_str(rec.get("价格")), "vat": (rec.get("VAT") or "0.1").strip(),
        "image_paths": str(image_path),
    }
    csv_path = PUBLISH_DIR / f"row_{rec['record_id']}.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys()))
        w.writeheader()
        w.writerow(row)
    rows = load_and_validate(csv_path, strict=True)

    # ② 草稿（从记录字段构建 → 确认）
    desc = rec.get("商品描述") or ""
    image_name = (rec.get("商品图片") or "jacket-1.png").strip()
    draft = {
        "batch_id": f"PUB-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "source_template": "listing_publish_watcher",
        "items": [{
            "offer_id": offer_id,
            "name_ru": rec.get("俄语标题") or "",
            "title_source": rec.get("标题来源") or "manual",
            "title_candidates": json.loads(rec["候选标题"]) if rec.get("候选标题") else [],
            "description_attribute": {"id": 4191, "complex_id": 0,
                                      "values": [{"dictionary_value_id": 0, "value": desc}]},
            "images": [{"local_path": str(TRIAL_DIR / image_name), "upload_status": "ok"}],
            "review_status": "DRAFT",
            "needs_review": [],
        }],
    }
    draft_path = PUBLISH_DIR / f"draft_{rec['record_id']}.json"
    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    batch = parse_draft_json(draft_path.read_text(encoding="utf-8"))
    item = batch.items[0]
    item.offer_id = rows[0].offer_id
    host = create_image_host(settings_global)
    urls = [host.upload(str(image_path))]
    for img, url in zip(item.images, urls):
        img.public_url = url
        img.upload_status = "ok"
    for tag in list(item.needs_review):
        resolve_needs_review(item, tag)
    confirm_item(item)

    # ③ 拼批 + 闸门
    payload_items = build_batch([(item, rows[0])])
    gate = BatchGate(settings_global, approval_verifier=_FailClosedVerifier())
    prepared = gate.prepare_batch(batch.batch_id, payload_items, actor="publish-watcher")
    commit_state = "unlocked-ok"
    try:
        gate.commit_batch(batch.batch_id, payload_items, prepared["confirm_token"],
                          "confirmer-watcher", "second-cred-watcher", approval_ref="NONE")
    except AppError as e:
        commit_state = f"rejected:{e.code.value}"
    client = _WriteCountingClient()
    submitter = BatchSubmitter(client)
    result = submitter.submit(slice_batches(payload_items)[0], unlocked=False)
    writes = len(client.write_calls)
    assert writes == 0, "real HTTP writes detected!"

    return (f"[{datetime.now().strftime('%m-%d %H:%M')}] dry-run 完成 | offer_id={offer_id} | "
            f"类目/类型={row['description_category_id']}/{row['type_id']} | "
            f"digest={prepared['canonical_digest'][:12]}… | commit={commit_state} | "
            f"提交器 dry_run={result['dry_run']} | 真实HTTP写={writes}")


class _FailClosedVerifier:
    def verify(self, approval_ref: str) -> bool:
        return False  # 真实写解锁前恒 fail-closed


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
        raise AppError(-1, "locked")


def scan_once() -> int:
    """处理一轮待发布请求，返回处理条数。"""
    pending = []
    for rec in query_drafts():
        req = (rec.get("发布请求") or "").strip()
        if req and not req.startswith("DONE"):
            pending.append(rec)
    for rec in pending:
        rid = rec["record_id"]
        log(f"发现发布请求: {rec.get('offer_id')} ({rid})")
        try:
            summary = process_publish(rec)
            update_record(rid, {"发布结果": {"text": summary},
                                "发布请求": {"text": "DONE " + rec["发布请求"]}})
            log(f"处理完成: {summary}")
        except Exception as e:  # 单条失败不影响其他
            err = f"处理失败: {type(e).__name__}: {e}"
            log(err + "\n" + traceback.format_exc())
            update_record(rid, {"发布结果": {"text": f"[{datetime.now().strftime('%m-%d %H:%M')}] "
                                            f"❌ {err}"},
                                "发布请求": {"text": "DONE " + rec["发布请求"]}})
    return len(pending)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=15)
    args = parser.parse_args()
    log(f"watcher 启动（mode={'once' if args.once else f'loop/{args.interval}s'}）")
    if args.once:
        n = scan_once()
        log(f"单轮完成，处理 {n} 条")
        return
    while True:
        try:
            scan_once()
        except Exception as e:
            log(f"轮询异常: {type(e).__name__}: {e}")
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    main()
