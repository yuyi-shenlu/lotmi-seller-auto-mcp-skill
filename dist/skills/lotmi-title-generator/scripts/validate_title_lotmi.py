#!/usr/bin/env python3
"""Lotmi 俄语标题校验器（纯标准库，无依赖，任意 python3 可运行）。

校验项：
  - 长度 ≤255（保守上限，平台错误文案口径）
  - 过短提示（<50 字符：关键词堆叠风格下覆盖不足）
  - 重复词根（规范化后重复出现）
  - 俄语违禁/风险词（极限词、促销词、虚假功效、引流信息）
  - 西里尔字母占比（标题应以俄语为主）
  - emoji / 无关符号

用法：
  python validate_title_lotmi.py "标题内容"
  python validate_title_lotmi.py "标题内容" --json
可 import：from validate_title_lotmi import validate_title_lotmi
"""

from __future__ import annotations

import argparse
import json
import re
import sys

MAX_LENGTH = 255
MIN_LENGTH_SOFT = 50
CYRILLIC_MIN_RATIO = 0.5

_SPLIT_RE = re.compile(r"[\W_]+", re.UNICODE)
EMOJI_SYMBOL_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
FORBIDDEN_SYMBOLS = set("★☆|/{}<>@#")

FORBIDDEN_WORDS = [
    # 极限/绝对化
    "лучший", "самый", "уникальный", "идеальный", "непревзойденный",
    "номер 1", "№1", "no.1", "топовый", "элитный", "первоклассный",
    "вечный", "абсолютный", "гарантированный результат", "100%",
    # 促销承诺（价格信息属表格字段，不进标题）
    "скидка", "акция", "распродажа", "дешевый", "дешёвый", "бесплатно",
    "подарок", "супер цена", "выгодн",
    # 虚假功效
    "лечебный", "лечит", "профилактика заболеваний", "терапевтический",
    "омолаживающий эффект", "антицеллюлитный эффект 100%",
    # 引流/站外
    "whatsapp", "telegram", "t.me", "http", "www.", ".ru ", ".com",
    "телефон:", "тел:",
]


def _cyrillic_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    cyr = [c for c in letters if "\u0400" <= c <= "\u04FF"]
    return len(cyr) / len(letters)


def _find_duplicates(title: str) -> list[str]:
    words = [w.lower() for w in _SPLIT_RE.split(title) if len(w) > 2]
    counts: dict[str, int] = {}
    for w in words:
        counts[w] = counts.get(w, 0) + 1
    return [w for w, c in counts.items() if c > 1]


def _find_forbidden(title: str) -> list[str]:
    lower = title.lower()
    return [w for w in FORBIDDEN_WORDS if w in lower]


def validate_title_lotmi(title: str) -> dict:
    title = title.strip()
    issues: list[dict] = []
    suggestions: list[str] = []

    length = len(title)
    if length == 0:
        issues.append({"type": "empty", "message": "标题为空。"})
    elif length > MAX_LENGTH:
        issues.append({
            "type": "length_exceeded",
            "message": f"标题长度 {length} 字符，超过保守上限 {MAX_LENGTH}。",
        })
        suggestions.append("精简至 255 字符内，优先保留品类词与高词频属性词块。")
    elif length < MIN_LENGTH_SOFT:
        suggestions.append(
            f"标题仅 {length}/{MAX_LENGTH} 字符，关键词堆叠风格下建议补属性词/场景词。")

    forbidden = _find_forbidden(title)
    if forbidden:
        issues.append({
            "type": "forbidden_word",
            "words": forbidden,
            "message": "检测到违禁/风险词：" + "、".join(forbidden),
        })
        suggestions.append("替换为中性描述（如 самый теплый → утепленный），价格/促销信息不进标题。")

    duplicates = _find_duplicates(title)
    if duplicates:
        issues.append({
            "type": "duplicate_word",
            "words": duplicates,
            "message": "检测到重复词根：" + "、".join(duplicates),
        })
        suggestions.append("同一词根只出现一次，避免关键词堆砌。")

    ratio = _cyrillic_ratio(title)
    if length > 0 and ratio < CYRILLIC_MIN_RATIO:
        issues.append({
            "type": "low_cyrillic_ratio",
            "message": f"西里尔字母占比 {ratio:.0%}（<50%），标题应以俄语为主。",
        })
        suggestions.append("仅品牌名/型号可保留拉丁字母，其余改写为俄语。")

    if EMOJI_SYMBOL_RE.search(title):
        issues.append({"type": "emoji_symbol", "message": "标题含 emoji/特殊符号。"})
        suggestions.append("删除 emoji 与符号。")
    bad_symbols = sorted({c for c in title if c in FORBIDDEN_SYMBOLS})
    if bad_symbols:
        issues.append({
            "type": "forbidden_symbol",
            "symbols": bad_symbols,
            "message": "标题含无关符号：" + " ".join(bad_symbols),
        })
        suggestions.append("改用逗号+空格分隔短语。")

    return {
        "title": title,
        "char_count": length,
        "limit": MAX_LENGTH,
        "cyrillic_ratio": round(ratio, 2),
        "valid": len(issues) == 0,
        "issues": issues,
        "suggestions": suggestions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Lotmi 俄语标题校验")
    parser.add_argument("title", help="待校验标题")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    result = validate_title_lotmi(args.title)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if result["valid"] else "FAIL"
        print(f"[{status}] {result['char_count']}/{result['limit']} chars, cyrillic={result['cyrillic_ratio']:.0%}")
        print(result["title"])
        for issue in result["issues"]:
            print(f"  ! {issue['message']}")
        for sug in result["suggestions"]:
            print(f"  * {sug}")
    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    main()
