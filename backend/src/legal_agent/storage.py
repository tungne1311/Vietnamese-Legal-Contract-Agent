"""Lưu file hợp đồng gốc (việc 2.3): thư mục trên máy khi phát triển, Cloud Storage trên cloud.

Khóa (key) do server sinh (`contracts/<uuid>.docx`), không bao giờ lấy từ tên file người dùng gửi
lên — tên đó chỉ lưu trong cơ sở dữ liệu để hiển thị.
"""

import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Protocol

from legal_agent.config import Settings

_KEY_RE = re.compile(r"^[a-z0-9_-]+(/[a-z0-9_-]+)*\.[a-z0-9]+$")


class StorageError(Exception):
    """Không lưu / đọc được file (mất kết nối, sai quyền, không tồn tại…)."""


class Storage(Protocol):
    def save(self, key: str, data: bytes, content_type: str) -> None: ...

    def load(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


def new_contract_key(extension: str) -> str:
    """Khóa mới cho một file hợp đồng: `contracts/<uuid>.<đuôi>`."""
    return f"contracts/{uuid.uuid4().hex}.{extension.lstrip('.').lower()}"


def _check_key(key: str) -> str:
    # Chặn "..", đường dẫn tuyệt đối, ký tự lạ — phòng khi khóa bị truyền sai từ đâu đó
    if not _KEY_RE.fullmatch(key):
        raise StorageError(f"Khóa không hợp lệ: {key!r}")
    return key


class LocalStorage:
    """Thư mục trên máy (mặc định data/private/uploads — nằm trong .gitignore)."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / _check_key(key)

    def save(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        if path.exists():
            raise StorageError(f"Đã có file {key}")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Ghi ra file tạm rồi đổi tên: không bao giờ để lại file ghi dở
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def load(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as exc:
            raise StorageError(f"Không có file {key}") from exc

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class GcsStorage:
    """Bucket Cloud Storage riêng tư. Google mã hóa dữ liệu lưu trữ mặc định."""

    def __init__(self, bucket: str, *, client: Any = None) -> None:
        if client is None:
            from google.cloud import storage  # nặng → chỉ import khi dùng

            client = storage.Client()
        self._bucket = client.bucket(bucket)

    def save(self, key: str, data: bytes, content_type: str) -> None:
        blob = self._bucket.blob(_check_key(key))
        try:
            # if_generation_match=0: chỉ tạo mới, không ghi đè file đã có
            blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
        except Exception as exc:  # lỗi mạng / quyền / đã tồn tại có nhiều kiểu
            raise StorageError(f"Không lưu được {key} lên Cloud Storage: {exc}") from exc

    def load(self, key: str) -> bytes:
        try:
            return self._bucket.blob(_check_key(key)).download_as_bytes()
        except Exception as exc:
            raise StorageError(f"Không đọc được {key} từ Cloud Storage: {exc}") from exc

    def delete(self, key: str) -> None:
        try:
            self._bucket.blob(_check_key(key)).delete()
        except Exception as exc:
            if type(exc).__name__ == "NotFound":
                return
            raise StorageError(f"Không xóa được {key} trên Cloud Storage: {exc}") from exc


def storage_from_settings(settings: Settings) -> Storage:
    if settings.storage_backend == "gcs":
        if not settings.gcs_bucket:
            raise StorageError("LCA_STORAGE_BACKEND=gcs nhưng chưa đặt LCA_GCS_BUCKET")
        return GcsStorage(settings.gcs_bucket)
    return LocalStorage(settings.uploads_dir)
