"""Kho vector Qdrant: nạp, tìm theo 3 cách, lọc — chạy Qdrant trong bộ nhớ, không cần Docker."""

import uuid

import pytest
from fake_retrieval import CHUNKS, FakeEmbedder
from qdrant_client import QdrantClient

from legal_agent.retrieval import KeywordEncoder, LegalIndex, LegalRetriever
from legal_agent.retrieval.index import point_id


@pytest.fixture
def retriever() -> LegalRetriever:
    embedder = FakeEmbedder()
    index = LegalIndex(QdrantClient(":memory:"), "test")
    texts = [c.text for c in CHUNKS]
    keywords = KeywordEncoder.fit(texts)
    index.recreate(embedder.dimension)
    index.upsert(CHUNKS, embedder.embed(texts), [keywords.encode_document(t) for t in texts])
    return LegalRetriever(index, embedder)


def _ids(hits) -> list[str]:
    return [h.chunk.id for h in hits]


@pytest.mark.parametrize("mode", ["dense", "keywords", "hybrid"])
def test_every_mode_finds_the_penalty_article_first(retriever, mode):
    hits = retriever.search("mức phạt vi phạm hợp đồng 8%", mode=mode, limit=3)
    assert _ids(hits)[0] == "LTM#D301"


def test_hits_carry_the_verbatim_chunk(retriever):
    hit = retriever.search("phạt 8%", limit=1)[0]
    assert hit.chunk == CHUNKS[0]


def test_keyword_search_only_returns_chunks_sharing_a_term(retriever):
    assert _ids(retriever.search("kết hôn", mode="keywords")) == ["BLLD#D21.1-2"]


def test_filters_by_contract_type_and_document_code(retriever):
    query = "hợp đồng"
    assert _ids(retriever.search(query, contract_types=["lao_dong"])) == ["BLLD#D21.1-2"]
    assert set(_ids(retriever.search(query, codes=["LTM"]))) == {"LTM#D301", "LTM#D302"}
    assert retriever.search(query, contract_types=["lao_dong"], codes=["LTM"]) == []


def test_keyword_mode_works_without_a_model_but_dense_mode_needs_one(retriever):
    no_model = LegalRetriever(retriever.index, embedder=None)
    assert _ids(no_model.search("8%", mode="keywords"))[0] == "LTM#D301"
    with pytest.raises(ValueError):
        no_model.search("8%", mode="dense")


def test_query_without_any_keyword_returns_nothing_instead_of_failing(retriever):
    assert retriever.search("...", mode="keywords") == []


def test_recreate_empties_the_collection(retriever):
    assert retriever.index.count() == len(CHUNKS)
    retriever.index.recreate(FakeEmbedder.dimension)
    assert retriever.index.count() == 0


def test_point_id_is_a_stable_uuid():
    assert point_id("LTM#D301") == point_id("LTM#D301") != point_id("LTM#D302")
    uuid.UUID(point_id("LTM#D301"))
