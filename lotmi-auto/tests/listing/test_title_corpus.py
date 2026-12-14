"""③ 草稿层增补测试：历史标题语料分词与词块匹配（v1.2 增补）。

覆盖：俄语长标题规范化分词、词频、2–3 词 n-gram、示例截断（≤3）、
语料去重、关键词匹配（词首截断/多词）、结果去重与稳定排序。
"""

from __future__ import annotations

from app.listing.drafting.title_corpus import (
    EXAMPLE_LIMIT,
    match_tokens,
    tokenize_titles,
)

TITLES = [
    "Кружка керамическая 350 мл, синяя",
    "Кружка керамическая 350 мл, синяя",  # 重复标题 → 去重只计一次
    "Кружка керамическая 350 мл, красная",
    "Чехол для iPhone 15, чёрный",
]


def test_deduplicate_titles_before_counting():
    vocab = tokenize_titles(TITLES)
    assert vocab.title_count == 3  # 4 条去重为 3


def test_unigram_frequency_and_normalization():
    vocab = tokenize_titles(TITLES)
    # "мл," 后随逗号被规范化切分；key 小写
    assert vocab.unigrams["мл"].count == 2  # 语料去重后两条
    assert vocab.unigrams["кружка"].count == 2
    assert vocab.unigrams["чехол"].count == 1
    # 展示形式保留原形（首现），键为小写
    assert vocab.unigrams["кружка"].display == "Кружка"
    assert vocab.unigrams["кружка"].key == "кружка"


def test_bigram_and_trigram_blocks():
    vocab = tokenize_titles(TITLES)
    assert vocab.bigrams["кружка керамическая"].count == 2
    assert vocab.bigrams["керамическая 350"].count == 2
    assert vocab.trigrams["кружка керамическая 350"].count == 2
    assert vocab.trigrams["чехол для iphone"].count == 1


def test_examples_capped_and_deduped():
    vocab = tokenize_titles(TITLES)
    stat = vocab.unigrams["кружка"]
    assert 1 <= len(stat.examples) <= EXAMPLE_LIMIT
    assert len(set(stat.examples)) == len(stat.examples)
    assert "Кружка керамическая 350 мл, синяя" in stat.examples


def test_empty_and_whitespace_titles_ignored():
    vocab = tokenize_titles(["", "   ", "Кружка"])
    assert vocab.title_count == 1
    assert vocab.unigrams["кружка"].count == 1


def test_match_by_word_stem_substring():
    """关键词词首截断（кружк）应命中 кружка 及含它的词块。"""
    vocab = tokenize_titles(TITLES)
    matched = match_tokens(vocab, ["кружк"])
    keys = {(m.key, m.gram_size) for m in matched}
    assert ("кружка", 1) in keys
    assert ("кружка керамическая", 2) in keys
    assert ("кружка керамическая 350", 3) in keys
    top = matched[0]
    assert top.count >= 2  # 按词频降序，最高频 ≥2
    assert top.matched_keyword == "кружк"
    assert top.examples  # 携带示例标题


def test_match_multiword_keyword_hits_ngram():
    vocab = tokenize_titles(TITLES)
    matched = match_tokens(vocab, ["для iPhone"])
    keys = {(m.key, m.gram_size) for m in matched}
    assert ("чехол для iphone", 3) in keys
    assert ("для iphone", 2) in keys


def test_match_unknown_keyword_empty():
    vocab = tokenize_titles(TITLES)
    assert match_tokens(vocab, ["футболка"]) == []
    assert match_tokens(vocab, ["", "   "]) == []


def test_match_dedupes_tokens_across_keywords():
    """同一词块命中多个关键词时只返回一次。"""
    vocab = tokenize_titles(TITLES)
    matched = match_tokens(vocab, ["кружка", "кружк", "кружка керамическая"])
    keys = [(m.key, m.gram_size) for m in matched]
    assert len(keys) == len(set(keys))
    # 结果稳定排序：词频降序 → 词块长度升序 → key 升序
    assert matched == sorted(matched, key=lambda m: (-m.count, m.gram_size, m.key))


def test_tokenizer_is_deterministic_and_pure():
    a = tokenize_titles(TITLES)
    b = tokenize_titles(list(reversed(TITLES)))
    assert a.unigrams["кружка"].count == b.unigrams["кружка"].count
    assert set(a.bigrams) == set(b.bigrams)
