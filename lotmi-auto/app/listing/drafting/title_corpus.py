"""③ AI 草稿层：历史标题语料分词与词块匹配（架构 v1.2 §2/§5③ 增补）。

铁律（架构 §5③ 边界）：代码只做**统计与匹配**，不做最终组题决策——
词块组合成候选标题由 WorkBuddy AI 按图片特征选择，或人工兜底。

- `tokenize_titles`：俄语标题规范化分词 → 词频统计 + 2–3 词 n-gram 词块
  统计（俄语长标题是关键词堆叠，词块比单词更有用）；每词块附示例标题
  （≤3 条）；语料标题先去重。
- `match_tokens`：按图片识别出的关键词匹配词块（含词频、示例），供组题参考。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 每词块/词最多保留的示例标题数
EXAMPLE_LIMIT = 3
# n-gram 词块窗口（架构 v1.2：2–3 词词块）
NGRAM_SIZES: tuple[int, ...] = (2, 3)

# 规范化分隔符：字母/数字以外（含下划线）一律视为分隔。
# \w 覆盖西里尔字母，俄语词无需额外字符表。
_SPLIT_RE = re.compile(r"[\W_]+", re.UNICODE)


def _split_normalized(title: str) -> list[str]:
    """规范化切词：去首尾、标点/空白归一为分隔符；返回原始形态词序列。"""
    return [p for p in _SPLIT_RE.split(title.strip()) if p]


@dataclass
class TokenStat:
    """单个词或词块的统计。key 恒为小写规范化形式；display 保留原形。"""

    key: str
    display: str
    count: int = 0
    gram_size: int = 1  # 1=单词, 2=bigram, 3=trigram
    examples: list[str] = field(default_factory=list)

    def record(self, display: str, example: str) -> None:
        self.count += 1
        if len(self.examples) < EXAMPLE_LIMIT and example not in self.examples:
            self.examples.append(example)


@dataclass
class TokenVocab:
    """语料词表：单词与 2–3 词词块统计（key → TokenStat）。"""

    unigrams: dict[str, TokenStat] = field(default_factory=dict)
    bigrams: dict[str, TokenStat] = field(default_factory=dict)
    trigrams: dict[str, TokenStat] = field(default_factory=dict)
    title_count: int = 0  # 去重后的语料标题数

    def stats_by_size(self, gram_size: int) -> dict[str, TokenStat]:
        return {1: self.unigrams, 2: self.bigrams, 3: self.trigrams}[gram_size]


@dataclass
class MatchedToken:
    """关键词命中词块结果（含词频、示例），供 WorkBuddy AI 组题参考。"""

    key: str
    display: str
    count: int
    gram_size: int
    examples: list[str]
    matched_keyword: str


def _vocab_record(vocab: TokenVocab, gram_size: int, key: str, display: str,
                  example: str) -> None:
    table = vocab.stats_by_size(gram_size)
    stat = table.get(key)
    if stat is None:
        stat = TokenStat(key=key, display=display, gram_size=gram_size)
        table[key] = stat
    stat.record(display, example)


def tokenize_titles(titles: list[str]) -> TokenVocab:
    """俄语标题语料分词：去重 → 规范化切词 → 词频 + 2–3 词 n-gram 统计。

    - key 一律小写规范化；display 保留首次出现的原形；
    - 每词块/词附 ≤3 条示例标题；
    - 相同标题只统计一次（去重，保持首现顺序）。
    """
    vocab = TokenVocab()
    seen_titles: set[str] = set()
    for title in titles:
        text = str(title).strip()
        if not text or text in seen_titles:
            continue
        seen_titles.add(text)
        vocab.title_count += 1

        words = _split_normalized(text)
        lowered = [w.lower() for w in words]
        for idx, word in enumerate(words):
            _vocab_record(vocab, 1, lowered[idx], word, text)
        for size in NGRAM_SIZES:
            for idx in range(0, len(words) - size + 1):
                key = " ".join(lowered[idx:idx + size])
                display = " ".join(words[idx:idx + size])
                _vocab_record(vocab, size, key, display, text)
    return vocab


def match_tokens(vocab: TokenVocab, keywords: list[str]) -> list[MatchedToken]:
    """按图片识别关键词匹配词块（含词频、示例）。

    匹配规则（确定性，无网络、无模型）：关键词与词块 key 同样规范化后，
    词块 key 包含关键词（子串命中，覆盖俄语词首截断如 кружк→кружка）；
    多词关键词先拼接再匹配（命中 2/3 词词块）。结果按词频降序、词块长度
    升序、key 升序稳定排序；同一词块只返回一次（首个命中关键词）。
    """
    # 关键词规范化为 key 形式（多词拼空格），去重保序
    keyword_keys: list[str] = []
    seen_kw: set[str] = set()
    for kw in keywords:
        parts = _split_normalized(str(kw))
        if not parts:
            continue
        key = " ".join(p.lower() for p in parts)
        if key not in seen_kw:
            seen_kw.add(key)
            keyword_keys.append(key)

    results: list[MatchedToken] = []
    seen_tokens: set[tuple[str, int]] = set()
    for gram_size in (1, 2, 3):
        for key, stat in vocab.stats_by_size(gram_size).items():
            hit = next((kw for kw in keyword_keys if kw in key), None)
            if hit is None:
                continue
            token_id = (key, gram_size)
            if token_id in seen_tokens:
                continue
            seen_tokens.add(token_id)
            results.append(MatchedToken(
                key=stat.key,
                display=stat.display,
                count=stat.count,
                gram_size=stat.gram_size,
                examples=list(stat.examples),
                matched_keyword=hit,
            ))
    results.sort(key=lambda m: (-m.count, m.gram_size, m.key))
    return results
