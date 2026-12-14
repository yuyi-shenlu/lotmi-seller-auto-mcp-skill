#!/usr/bin/env python3
"""Lotmi 俄语标题生成器 — 语料桥接脚本（只读，零写操作，零密钥输出）。

桥接 lotmi-auto 已验收代码（title_corpus.py / workbuddy_bridge.py）：
  export : 只读导出本店历史标题语料 → 文本缓存（一行一个标题）
           列表接口 name 若全为货号（F-108 等）自动回退 /v3/product/info/list 详情接口
  match  : 语料分词 + 图片关键词词块匹配 → JSON（词频降序）

用法（必须用 lotmi-auto 的 venv 解释器）：
  C:/Users/admin/Lotmi/lotmi-auto/.venv/Scripts/python.exe corpus_export.py export \
      --out C:/Users/admin/Lotmi/lotmi-auto/data/corpus/titles.txt
  C:/Users/admin/Lotmi/lotmi-auto/.venv/Scripts/python.exe corpus_export.py match \
      --corpus C:/Users/admin/Lotmi/lotmi-auto/data/corpus/titles.txt \
      --keywords "куртка,женская,флис" --out matched.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_PROJECT = Path(r"C:/Users/admin/Lotmi/lotmi-auto")


def _setup_project(project: str | Path) -> None:
    project = Path(project)
    if not project.exists():
        sys.exit(f"!! lotmi-auto 项目不存在: {project}（用 --project 指定）")
    sys.path.insert(0, str(project))


def cmd_export(args: argparse.Namespace) -> None:
    _setup_project(args.project)
    from app.api.factory import build_client  # noqa: E402
    from app.config import ApiProvider, Settings  # noqa: E402
    from app.listing.drafting.workbuddy_bridge import export_title_corpus  # noqa: E402

    settings = Settings(api_provider=ApiProvider.OZON_COMPAT)
    client = build_client(settings)
    corpus = export_title_corpus(client, max_products=args.max)

    # 货号检测回退：列表接口拿不到真实俄语标题 → /v3/product/info/list 详情（只读）
    looks_like_sku = bool(corpus) and all(
        (not re.search(r"[А-Яа-яёЁ]", t)) and len(t.strip()) <= 16 and " " not in t.strip()
        for t in corpus
    )
    fallback_used = False
    if looks_like_sku:
        print(f"[corpus] 列表接口 name 全为货号（{len(corpus)} 条）→ 回退 /v3/product/info/list 详情接口")
        import httpx  # lotmi-auto 既有依赖

        items = client.list_products(limit=100).get("items") or []
        pids = []
        for it in items:
            pid = it.get("product_id") or it.get("id")
            if pid:
                pids.append(int(pid))
        headers = {
            "Client-Id": settings.client_id.get_secret_value(),
            "Api-Key": settings.api_key.get_secret_value(),
            "Content-Type": "application/json",
        }
        resp = httpx.post(settings.base_url + "/v3/product/info/list",
                          headers=headers, json={"product_id": pids}, timeout=30)
        resp.raise_for_status()
        corpus = []
        seen: set[str] = set()
        for it in resp.json().get("items", []):
            name = (it.get("name") or "").strip()
            if name and re.search(r"[А-Яа-яёЁ]", name) and name not in seen:
                seen.add(name)
                corpus.append(name)
        fallback_used = True

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(corpus), encoding="utf-8")
    print(f"[corpus] 历史俄语标题 {len(corpus)} 条（去重后）"
          + ("（经详情接口回退）" if fallback_used else ""))
    for t in corpus[:10]:
        print(f"  - {t[:100]}")
    print(f"[saved] {out_path}")


def cmd_match(args: argparse.Namespace) -> None:
    _setup_project(args.project)
    from app.listing.drafting.title_corpus import match_tokens, tokenize_titles  # noqa: E402

    corpus_path = Path(args.corpus)
    if not corpus_path.exists():
        sys.exit(f"!! 语料文件不存在: {corpus_path}（先跑 export 子命令）")
    titles = [ln.strip() for ln in corpus_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    keywords = [kw.strip() for kw in args.keywords.split(",") if kw.strip()]
    if not keywords:
        sys.exit("!! --keywords 为空（俄语关键词，逗号分隔）")

    vocab = tokenize_titles(titles)
    matched = match_tokens(vocab, keywords)
    result = {
        "corpus_titles": len(titles),
        "keywords": keywords,
        "vocab_sizes": {"uni": len(vocab.unigrams), "bi": len(vocab.bigrams), "tri": len(vocab.trigrams)},
        "matched": [
            {"token": m.display, "freq": m.count, "gram": m.gram_size,
             "matched_keyword": m.matched_keyword, "examples": m.examples}
            for m in matched
        ],
    }
    out_path = Path(args.out) if args.out else corpus_path.parent / "matched.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[match] 语料 {len(titles)} 条，关键词 {len(keywords)} 个 → 命中 {len(matched)} 个词块")
    for m in matched[:30]:
        print(f"  · {m.display}  freq={m.count}  gram={m.gram_size}  kw={m.matched_keyword}")
    print(f"[saved] {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lotmi 语料桥接（只读）")
    parser.add_argument("--project", default=str(DEFAULT_PROJECT),
                        help="lotmi-auto 项目根目录（默认 C:/Users/admin/Lotmi/lotmi-auto）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_export = sub.add_parser("export", help="只读导出历史标题语料")
    p_export.add_argument("--out", required=True, help="输出文本文件（一行一个标题）")
    p_export.add_argument("--max", type=int, default=1000, help="最多导出条数")
    p_export.set_defaults(func=cmd_export)

    p_match = sub.add_parser("match", help="语料分词 + 关键词词块匹配")
    p_match.add_argument("--corpus", required=True, help="语料文本文件（export 的输出）")
    p_match.add_argument("--keywords", required=True, help="俄语关键词，逗号分隔")
    p_match.add_argument("--out", default=None, help="输出 JSON 路径（默认与语料同目录 matched.json）")
    p_match.set_defaults(func=cmd_match)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
