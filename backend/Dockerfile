# Backend API cho Cloud Run — docs/deploy.md.
#
# Ngữ cảnh build là THƯ MỤC GỐC repo (cần cả backend/ và data/); chỉ những đường dẫn được cho phép
# trong .dockerignore / .gcloudignore ở thư mục gốc mới vào image. KHÔNG BAO GIỜ có: data/private
# (hợp đồng thật, file upload), data/contracts/real, .env, backend/secrets, mô hình trên máy.
#
# Mô hình embedding (~2,3 GB) tải lúc build, đóng sẵn trong image: máy mới bật không phải tải lại.
# Khóa bí mật truyền lúc chạy qua Secret Manager.
#
# Build trên Cloud Build:  gcloud builds submit . --config cloudbuild.yaml   (ở thư mục gốc repo)
# Build trên máy:          docker build -f backend/Dockerfile -t legal-agent-api .

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LCA_DATA_DIR=/app/data

# Người dùng chạy ứng dụng (không phải root); tạo trước để gán quyền cho thư mục dữ liệu
RUN useradd --create-home --uid 10001 app

WORKDIR /app/backend

# torch bản CPU: bản mặc định trên PyPI cho Linux kèm CUDA, nặng thêm vài GB mà Cloud Run không dùng
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.14.1"

COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install ".[api]"

# Tải mô hình đúng commit đã ghim trong config.py vào /app/data/models
RUN python -c "from legal_agent.api.main import _load_embedder; _load_embedder()"

# Từ đây không gọi Hugging Face nữa
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

# Migration cơ sở dữ liệu: `alembic upgrade head` chạy được bằng chính image này (Cloud Run Job)
COPY backend/migrations ./migrations

# Dữ liệu cho bộ công cụ rà soát — đúng những thư mục được đọc lúc chạy (docs/review-api.md):
# checklist + taxonomy, hợp đồng mẫu + hợp đồng thử có nhãn (bộ xếp loại Điều học từ đây), kho
# luật đã tách cấu trúc (nguyên văn căn cứ) cùng các chunk + vector của nó (kho tìm kiếm dựng trong
# bộ nhớ cho bước rủi ro ngoài checklist, việc 5.5), vector các Điều mẫu (khỏi nhúng lại vài phút
# mỗi lần máy bật). Người dùng `app` ghi được: bộ nhớ đệm vector tự bổ sung nếu nhãn thay đổi.
COPY --chown=app:app data/knowledge /app/data/knowledge
COPY --chown=app:app data/contracts/templates /app/data/contracts/templates
COPY --chown=app:app data/contracts/test /app/data/contracts/test
COPY --chown=app:app data/processed/legal /app/data/processed/legal
COPY --chown=app:app data/processed/contracts/embeddings /app/data/processed/contracts/embeddings

USER app

EXPOSE 8080
# Cloud Run truyền cổng qua biến PORT (mặc định 8080); phải nghe trên 0.0.0.0
CMD ["sh", "-c", "exec fastapi run --host 0.0.0.0 --port ${PORT:-8080}"]
