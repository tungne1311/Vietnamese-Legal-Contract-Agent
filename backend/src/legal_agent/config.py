"""Cấu hình ứng dụng, đọc từ biến môi trường (tiền tố LCA_) hoặc file .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/legal_agent/config.py → parents[3] là thư mục gốc của repo
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LCA_", env_file=REPO_ROOT / "backend" / ".env", extra="ignore"
    )

    data_dir: Path = REPO_ROOT / "data"
    user_agent: str = "LegalContractAgent/0.1 (student research project; polite crawler)"
    request_delay_seconds: float = 2.0
    request_timeout_seconds: float = 60.0
    max_retries: int = 3
    sitemap_max_age_days: int = 7

    # Mô hình nhúng vector — chạy trên máy, không gửi văn bản ra ngoài.
    # Ghim commit cụ thể để kết quả lặp lại được (mô hình trên Hugging Face có thể bị cập nhật).
    embedding_model: str = "AITeamVN/Vietnamese_Embedding"
    embedding_revision: str | None = "dea33aa1ab339f38d66ae0a40e6c40e0a9249568"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 16
    embedding_max_seq_length: int = 2048

    # Qdrant: Docker trên máy khi phát triển; Qdrant Cloud thì đổi URL + API key
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "legal_chunks"

    # Nhận ra bên nào là X trong hợp đồng upload: mã số thuế của các pháp nhân thuộc X,
    # hoặc tên có chữ "X" đứng riêng (vd "CÔNG TY TNHH X LOGISTICS") — dữ liệu giả định
    x_tax_codes: list[str] = ["0100000001", "0100000002", "0100000003", "0100000004"]
    x_name_pattern: str = r"(?<!\w)X(?!\w)"

    # Google Document AI — CHỈ dùng OCR cho PDF scan / ảnh (nội dung gửi lên Google Cloud).
    # Bỏ trống project/processor = tắt OCR. Hướng dẫn: docs/contract-reader.md
    docai_project_id: str | None = None
    docai_location: str = "us"
    docai_processor_id: str | None = None
    docai_credentials_file: Path | None = None  # file khóa service account; trống = ADC

    @property
    def models_dir(self) -> Path:
        """Nơi lưu trọng số mô hình tải về (~2,3 GB) — không đưa lên git."""
        return self.data_dir / "models"

    @property
    def knowledge_dir(self) -> Path:
        return self.data_dir / "knowledge"

    @property
    def contracts_dir(self) -> Path:
        """Hợp đồng mẫu + hợp đồng thử có nhãn (YAML, do người soạn) — CÓ trong git."""
        return self.data_dir / "contracts"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"


@lru_cache
def get_settings() -> Settings:
    return Settings()
