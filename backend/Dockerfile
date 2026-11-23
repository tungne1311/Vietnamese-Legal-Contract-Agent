# Backend API cho Cloud Run (việc 2.0, Sprint 2).
#
# Mô hình embedding (~2,3 GB) được tải lúc build và đóng sẵn trong image: instance mới khởi động
# không phải tải lại từ Hugging Face. Không có .env, secrets/, dữ liệu hợp đồng trong image
# (xem .dockerignore); khóa bí mật được truyền lúc chạy qua Secret Manager.
#
# Build trên Cloud Build:  gcloud builds submit backend --tag <image>
# Chạy thử trên máy:       docker build -t legal-agent-api backend && docker run -p 8080:8080 legal-agent-api

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LCA_DATA_DIR=/app/data

WORKDIR /app/backend

# torch bản CPU: bản mặc định trên PyPI cho Linux kèm CUDA, nặng thêm vài GB mà Cloud Run không dùng
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.14.1"

COPY pyproject.toml ./
COPY src ./src
RUN pip install ".[api]"
# Migration cơ sở dữ liệu: `alembic upgrade head` chạy được bằng chính image này (docs/database.md)
COPY migrations ./migrations

# Tải mô hình đúng commit đã ghim trong config.py vào /app/data/models
RUN python -c "from legal_agent.api.main import _load_embedder; _load_embedder()"

# Từ đây không gọi Hugging Face nữa
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8080
# Cloud Run truyền cổng qua biến PORT (mặc định 8080); phải nghe trên 0.0.0.0
CMD ["sh", "-c", "exec fastapi run --host 0.0.0.0 --port ${PORT:-8080}"]
