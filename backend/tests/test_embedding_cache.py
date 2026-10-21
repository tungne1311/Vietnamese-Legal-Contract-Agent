"""Bộ nhớ đệm vector: chỉ chạy mô hình cho văn bản mới."""

import numpy as np
from fake_retrieval import FakeEmbedder

from legal_agent.retrieval import EmbeddingCache, embed_with_cache


def test_embeds_each_new_text_once_and_keeps_input_order(tmp_path):
    embedder = FakeEmbedder()
    cache = EmbeddingCache(tmp_path / "v.npz", embedder.fingerprint)
    texts = ["phạt vi phạm", "bồi thường", "phạt vi phạm"]

    vectors = embed_with_cache(texts, embedder, cache)

    assert vectors.shape == (3, embedder.dimension)
    assert embedder.calls == [["bồi thường", "phạt vi phạm"]]  # bỏ trùng, ngắn trước
    np.testing.assert_array_equal(vectors[0], vectors[2])
    np.testing.assert_array_equal(vectors[1], embedder.embed(["bồi thường"])[0])


def test_saved_cache_is_reused_by_a_later_run(tmp_path):
    path = tmp_path / "v.npz"
    first = embed_with_cache(["a", "b"], FakeEmbedder(), EmbeddingCache(path, "fake/v1"))

    embedder = FakeEmbedder()
    again = embed_with_cache(["b", "a", "c"], embedder, EmbeddingCache(path, "fake/v1"))

    assert embedder.calls == [["c"]]  # chỉ văn bản mới
    np.testing.assert_array_equal(again[:2], first[::-1])


def test_cache_from_another_model_is_ignored(tmp_path):
    path = tmp_path / "v.npz"
    embed_with_cache(["a"], FakeEmbedder(), EmbeddingCache(path, "fake/v1"))
    assert len(EmbeddingCache(path, "model-khac/v2")) == 0


def test_saves_after_every_batch_so_an_interrupted_run_keeps_its_work(tmp_path):
    path = tmp_path / "v.npz"
    seen = []
    embed_with_cache(
        ["a", "bb", "ccc"],
        FakeEmbedder(),
        EmbeddingCache(path, "fake/v1"),
        save_every=2,
        on_progress=lambda n: seen.append((n, len(EmbeddingCache(path, "fake/v1")))),
    )
    assert seen == [(2, 2), (1, 3)]
