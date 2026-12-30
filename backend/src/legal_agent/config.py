"""Cấu hình ứng dụng, đọc từ biến môi trường (tiền tố LCA_) hoặc file .env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr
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
    # 127.0.0.1, không dùng "localhost": trên Windows "localhost" thử IPv6 trước, mỗi request tới
    # Qdrant chậm thêm ~2 giây (đo: 10 lần tra điều khoản mẫu 20,5 giây so với 0,19 giây)
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "legal_chunks"
    # Kho điều khoản mẫu của X (việc 2.6) — docs/templates.md. "qdrant": collection dưới đây, nạp
    # bằng `legal-agent index templates`; "files": đọc thẳng data/contracts/templates (không Qdrant)
    template_source: Literal["qdrant", "files"] = "qdrant"
    qdrant_template_collection: str = "template_clauses"
    # Kho luật cho bước tìm rủi ro ngoài checklist (việc 5.5) — docs/open-issues.md. "memory":
    # dựng trong bộ nhớ từ data/processed/legal/chunks.jsonl + vector đã lưu đệm (~1,3 giây, câu
    # hỏi tra luật không rời máy chủ); "qdrant": collection qdrant_collection ở trên
    legal_source: Literal["memory", "qdrant"] = "memory"
    open_issues: bool = True  # tắt: chỉ hỏi checklist, không tìm rủi ro ngoài checklist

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

    # LLM cho bước Review/Propose — Claude qua Anthropic API. Nội dung hợp đồng ĐƯỢC GỬI RA NGOÀI
    # (đã ẩn danh hóa tên các bên, mã số, địa chỉ… nếu llm_redact). Xem docs/review.md.
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-haiku-5-5"
    # low | medium | high | xhigh | max — mức suy nghĩ của mô hình; chọn theo số đo trên bộ tune
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    llm_max_tokens: int = 16000
    llm_workers: int = 4  # số lần gọi LLM chạy song song cho một hợp đồng
    llm_redact: bool = True

    # PostgreSQL của ứng dụng (người dùng, hợp đồng, kết quả rà soát, quyết định). Mặc định:
    # container `postgres` trong docker-compose.yml, mật khẩu chỉ dùng trên máy phát triển.
    # Cloud SQL trên Cloud Run (lấy từ Secret Manager):
    #   postgresql+psycopg://USER:PASS@/DB?host=/cloudsql/PROJECT:REGION:INSTANCE
    # Dùng 127.0.0.1, không dùng "localhost": trên Windows "localhost" thử IPv6 (::1) trước, còn
    # Docker chỉ mở cổng trên 127.0.0.1 → kết nối bị treo
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://legal_agent:legal_agent_dev@127.0.0.1:5432/legal_agent"
    )

    # Đăng nhập (việc 2.2) — docs/auth.md
    session_idle_minutes: int = 30  # không thao tác quá lâu thì phải đăng nhập lại
    session_max_hours: int = 8  # phiên dài nhất: một ngày làm việc
    # Cookie chỉ gửi qua HTTPS. Chạy trên máy bằng http mà trình duyệt không nhận cookie thì đặt
    # false (Swagger dùng header Bearer nên không cần cookie)
    session_cookie_secure: bool = True
    login_max_failures: int = 5  # sai liên tiếp bấy nhiêu lần thì khóa tạm
    login_lock_minutes: int = 15
    # Một địa chỉ IP sai bấy nhiêu lần trong cửa sổ thì bị chặn đăng nhập (mọi tài khoản)
    login_ip_max_failures: int = 20
    login_ip_window_minutes: int = 15
    # Số proxy phía trước thêm IP vào X-Forwarded-For: 0 = chạy trên máy, 1 = Cloud Run.
    # Sai số này thì mọi người dùng chung một bộ đếm, hoặc kẻ tấn công tự đổi được IP
    trusted_proxy_hops: int = 0
    # Mã bí mật dùng chung với giao diện Next.js: request kèm đúng mã thì tin IP người dùng do giao
    # diện gửi (header x-lca-client-ip). Trống = không tin header đó (chạy trên máy)
    trusted_proxy_secret: Annotated[SecretStr, Field(min_length=32)] | None = None

    # File hợp đồng upload (việc 2.3) — docs/upload.md. "local": data/private/uploads (gitignore);
    # "gcs": bucket Cloud Storage riêng tư (Cloud Run)
    storage_backend: Literal["local", "gcs"] = "local"
    gcs_bucket: str | None = None
    # Bản scan dài hơn thì không gửi OCR (Document AI tính tiền theo trang)
    ocr_max_pages: int = 60

    # Rà soát qua API (việc 2.4) — docs/review-api.md. Số lần rà soát chạy cùng lúc trên một máy
    # (1 vCPU): quá thì trả 429
    review_max_concurrent: int = 2

    # Giới hạn tần suất theo tài khoản (việc 4.5) — docs/security.md. Đếm trong bộ nhớ từng máy.
    rate_requests_per_minute: int = 300  # mọi API cần đăng nhập
    rate_uploads_per_hour: int = 30
    rate_reviews_per_hour: int = 20  # mỗi lần rà soát gọi LLM — tốn tiền
    rate_ocr_per_hour: int = 10  # Document AI tính tiền theo trang
    # Trang web khác được gọi thẳng API từ trình duyệt (CORS), vd ["https://app.example"]. Trống:
    # không trang nào — trình duyệt đi qua /api của giao diện (cùng tên miền) nên không cần CORS
    cors_origins: list[str] = []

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
    def uploads_dir(self) -> Path:
        """File hợp đồng upload khi chạy trên máy — nằm trong data/private/ (gitignore)."""
        return self.data_dir / "private" / "uploads"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"


@lru_cache
def get_settings() -> Settings:
    return Settings()
