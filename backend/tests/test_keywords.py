"""Tìm theo từ khóa (BM25): tách từ khóa tiếng Việt + vector thưa."""

import unicodedata

from legal_agent.retrieval.keywords import KeywordEncoder, token_index, tokenize


def _weight(vector, token: str) -> float:
    return vector.values[vector.indices.index(token_index(token))]


def test_tokens_keep_exact_legal_terms():
    tokens = tokenize("Phạt 8% theo Luật 59/2020/QH14, trả 1.500.000 đồng.")
    assert {"8%", "59/2020/qh14", "1.500.000"} <= set(tokens)


def test_syllable_pairs_stand_in_for_words_but_not_across_sentences():
    tokens = tokenize("Hợp đồng chấm dứt. Bên mua trả tiền")
    assert {"hợp đồng", "đồng chấm", "bên mua"} <= set(tokens)
    assert "dứt bên" not in tokens


def test_same_text_in_different_unicode_forms_gives_same_tokens():
    # File Word đôi khi lưu "ợ" thành "o" + dấu móc + dấu nặng (dạng NFD)
    text = "Hợp đồng"
    assert tokenize(unicodedata.normalize("NFD", text)) == tokenize(text)


def test_document_weight_grows_with_repetition_but_saturates():
    encoder = KeywordEncoder(avg_doc_tokens=10)
    once = _weight(encoder.encode_document("phạt"), "phạt")
    four_times = _weight(encoder.encode_document("phạt phạt phạt phạt"), "phạt")
    assert once < four_times < 4 * once
    assert four_times < encoder.k1 + 1  # trần của BM25


def test_longer_documents_weigh_each_occurrence_less():
    encoder = KeywordEncoder(avg_doc_tokens=10)
    short = _weight(encoder.encode_document("phạt vi phạm"), "phạt")
    long = _weight(encoder.encode_document("phạt " + "nội dung khác " * 20), "phạt")
    assert long < short


def test_query_vector_has_unique_sorted_indices_with_unit_weights():
    vector = KeywordEncoder().encode_query("phạt phạt vi phạm")
    assert vector.indices == sorted(set(vector.indices))
    assert set(vector.values) == {1.0}


def test_fit_measures_average_document_length():
    encoder = KeywordEncoder.fit(["a b", "a b c d"])  # 3 và 7 từ khóa (kể cả cặp)
    assert encoder.avg_doc_tokens == 5
