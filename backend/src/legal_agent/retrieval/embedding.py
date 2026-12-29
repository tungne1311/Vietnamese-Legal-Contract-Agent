"""Nhúng vector (embedding) bằng mô hình chạy trên máy + bộ nhớ đệm vector.

Mô hình mặc định: AITeamVN/Vietnamese_Embedding — bge-m3 huấn luyện thêm cho tiếng Việt
(Apache 2.0, 1024 chiều, đọc tối đa 2048 token). Chạy trên máy nên nội dung hợp đồng dùng để
tìm kiếm không rời khỏi hệ thống.

Nhúng cả kho luật trên CPU mất hàng chục phút → vector được lưu đệm theo nội dung văn bản:
dừng giữa chừng không mất phần đã làm; nạp lại Qdrant (vd chuyển sang Qdrant Cloud) không phải
chạy mô hình lại; văn bản sửa thì chỉ nhúng lại phần đã sửa.
"""

import hashlib
import os
from collections.abc import Callable, Sequence
from itertools import batched
from pathlib import Path
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    # Đổi mô hình / phiên bản / cấu hình → vector khác → bộ nhớ đệm cũ không dùng lại được
    fingerprint: str
    dimension: int

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Ma trận (số văn bản × dimension), mỗi vector có độ dài 1."""
        ...


class MemoEmbedder:
    """Nhớ vector đã nhúng trong bộ nhớ — cho lệnh chấm xếp loại lại cùng một đoạn nhiều lần
    (vd `review eval-mixed`: mỗi ca trộn khoản đọc lại cả hợp đồng). Không ghi ra đĩa."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self.fingerprint = embedder.fingerprint
        self.dimension = embedder.dimension
        self._seen: dict[str, np.ndarray] = {}

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        missing = [t for t in dict.fromkeys(texts) if t not in self._seen]
        if missing:
            self._seen.update(zip(missing, self._embedder.embed(missing), strict=True))
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        return np.stack([self._seen[t] for t in texts])


class SentenceTransformerEmbedder:
    def __init__(
        self,
        model_name: str,
        *,
        revision: str | None = None,
        cache_dir: Path | None = None,
        device: str = "cpu",
        max_seq_length: int = 2048,
        batch_size: int = 16,
    ) -> None:
        # torch nặng (vài giây để nạp) → chỉ import khi thật sự cần nhúng
        from sentence_transformers import SentenceTransformer

        options = {
            "revision": revision,
            "cache_folder": str(cache_dir) if cache_dir else None,
            "device": device,
        }
        try:  # đã tải → dùng bản trên máy, không gọi mạng (chạy được cả khi offline)
            self._model = SentenceTransformer(model_name, local_files_only=True, **options)
        except OSError:  # lần đầu: tải từ Hugging Face (~2,3 GB)
            self._model = SentenceTransformer(model_name, **options)
        self._model.max_seq_length = max_seq_length
        self._batch_size = batch_size
        self.fingerprint = f"{model_name}@{revision or 'latest'}/max{max_seq_length}"
        self.dimension = self._model.get_embedding_dimension()

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


class EmbeddingCache:
    """Vector đã nhúng, tra theo hash nội dung văn bản; lưu một file .npz."""

    def __init__(self, path: Path, fingerprint: str) -> None:
        self.path = path
        self.fingerprint = fingerprint
        self._vectors: dict[str, np.ndarray] = {}
        if path.exists():
            with np.load(path) as data:
                if str(data["fingerprint"]) == fingerprint:  # khác mô hình → bỏ, nhúng lại
                    self._vectors = dict(zip(data["keys"].tolist(), data["vectors"], strict=True))

    def __len__(self) -> int:
        return len(self._vectors)

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def get(self, text: str) -> np.ndarray | None:
        return self._vectors.get(self.key(text))

    def put(self, text: str, vector: np.ndarray) -> None:
        self._vectors[self.key(text)] = vector

    def missing(self, texts: Sequence[str]) -> list[str]:
        """Văn bản chưa có vector (bỏ trùng), xếp theo độ dài để mỗi lô dài gần bằng nhau."""
        return sorted({t for t in texts if self.key(t) not in self._vectors}, key=len)

    def save(self) -> None:
        if not self._vectors:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".part")
        with tmp.open("wb") as f:
            np.savez(
                f,
                fingerprint=np.array(self.fingerprint),
                keys=np.array(list(self._vectors)),
                vectors=np.stack(list(self._vectors.values())),
            )
        os.replace(tmp, self.path)  # ghi xong mới thay file cũ → không bao giờ còn file dở


def embed_with_cache(
    texts: Sequence[str],
    embedder: Embedder,
    cache: EmbeddingCache,
    *,
    save_every: int = 64,
    on_progress: Callable[[int], None] | None = None,
) -> np.ndarray:
    """Vector cho từng văn bản (đúng thứ tự); chỉ chạy mô hình cho văn bản chưa có trong đệm."""
    for batch in batched(cache.missing(texts), save_every):
        for text, vector in zip(batch, embedder.embed(batch), strict=True):
            cache.put(text, vector)
        cache.save()
        if on_progress:
            on_progress(len(batch))
    return np.stack([cache.get(t) for t in texts]) if texts else np.empty((0, embedder.dimension))
