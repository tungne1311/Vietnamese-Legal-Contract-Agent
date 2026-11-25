# Legal Contract Agent

AI Agent soạn thảo & rà soát rủi ro hợp đồng.
Agent đọc hợp đồng, đối chiếu với checklist nội bộ và văn bản pháp luật hiện hành, rồi đề xuất
sửa đổi kèm trích dẫn nguyên văn. Mọi sửa đổi phải được chuyên viên pháp chế bấm Accept.

> Trạng thái: đã có dữ liệu nền (taxonomy, checklist, kho văn bản luật), phần tìm căn cứ luật
> (embedding + Qdrant), bộ hợp đồng mẫu + 32 hợp đồng thử có nhãn, phần đọc hợp đồng upload,
> phần rà soát không cần LLM, và phần rà soát có LLM (Claude Haiku 5.5) cho 66 item còn lại,
> điều phối bằng LangGraph (`review/graph.py`); số đo ở docs/review.md. API và frontend (Next.js)
> sẽ thêm sau. Kế hoạch: docs/sprint-plan.md.

## Cấu trúc thư mục

```
.
├── backend/                     # Python: package legal_agent + API FastAPI
│   ├── pyproject.toml
│   ├── .env.example
│   ├── Dockerfile               # image cho Cloud Run — docs/deploy.md
│   ├── migrations/              # migration cơ sở dữ liệu (Alembic) — docs/database.md
│   ├── src/legal_agent/
│   │   ├── cli.py               # lệnh `legal-agent`
│   │   ├── cli_users.py         # lệnh `legal-agent users`: tạo / quản lý tài khoản
│   │   ├── config.py            # cấu hình qua biến môi trường LCA_*
│   │   ├── auth.py              # đăng nhập: argon2, phiên lưu ở server, khóa tạm — docs/auth.md
│   │   ├── uploads.py           # kiểm tra file upload, đọc thành cấu trúc — docs/upload.md
│   │   ├── storage.py           # lưu file gốc: thư mục trên máy / Cloud Storage
│   │   ├── api/                 # API FastAPI (Cloud Run): đăng nhập, hợp đồng, /health
│   │   ├── db/                  # bảng PostgreSQL (SQLModel), xóa hợp đồng theo yêu cầu
│   │   ├── contract_reader/     # đọc hợp đồng upload → các bên, Điều, khoản, điểm — docs/contract-reader.md
│   │   │   ├── readers.py       #   .docx / .pdf có chữ đọc trên máy; bản scan → OCR
│   │   │   ├── ocr.py           #   Google Document AI (chỉ cho bản scan)
│   │   │   ├── structure.py     #   tách cấu trúc từ dòng chữ + bảng
│   │   │   └── evaluation.py    #   chấm bằng hợp đồng thử (đã biết đáp án)
│   │   ├── contracts/           # hợp đồng mẫu + hợp đồng thử có nhãn — xem docs/contracts.md
│   │   │   ├── models.py        #   cấu trúc YAML: các bên, các Điều, phụ lục, nhãn đáp án
│   │   │   ├── validation.py    #   kiểm tra nhãn khớp nội dung + độ phủ checklist
│   │   │   └── render.py        #   sinh .docx giống hợp đồng thật
│   │   ├── knowledge/           # đọc + kiểm tra taxonomy, checklist, danh mục văn bản luật
│   │   ├── legal_corpus/        # xây kho văn bản luật (tầng trên chỉ dùng tầng dưới)
│   │   │   ├── pipeline.py      #   điều phối các bước + gộp báo cáo
│   │   │   ├── sources/         #   hiểu từng website
│   │   │   │   ├── vbpl.py      #     vbpl.vn: tìm văn bản + tình trạng hiệu lực
│   │   │   │   └── congbao.py   #     Công báo: trang văn bản + tải file toàn văn
│   │   │   ├── parsing/         #   file → văn bản có cấu trúc (không truy cập mạng)
│   │   │   │   ├── readers.py   #     đọc .pdf (kèm cỡ chữ) / .docx thành dòng
│   │   │   │   ├── layout.py    #     gỡ bố cục Công báo: đầu trang, chú thích, nối dòng
│   │   │   │   ├── patterns.py  #     ngữ pháp văn bản luật: Điều/Khoản/Điểm, chú thích
│   │   │   │   ├── structure.py #     tách Phần/Chương/Mục/Tiểu mục/Điều/Khoản/Điểm
│   │   │   │   └── document.py  #     ghép nhiều kỳ Công báo + kiểm tra chất lượng
│   │   │   ├── fetch/           #   tải dữ liệu, không biết gì về website cụ thể
│   │   │   │   ├── client.py    #     HTTP client lịch sự (giãn cách, thử lại, Retry-After)
│   │   │   │   └── robots.py    #     đọc robots.txt theo RFC 9309
│   │   │   ├── citations.py     #   trích nguyên văn căn cứ "LTM2005#D301" + kiểm tra tham chiếu
│   │   │   ├── chunking.py      #   chia kho luật thành chunk (theo Điều → nhóm khoản → nhóm điểm)
│   │   │   ├── models.py        #   kiểu dữ liệu đầu ra (Article, LegalDocument…)
│   │   │   └── text.py          #   tiện ích chữ tiếng Việt
│   │   ├── llm/                 # gọi Claude có cấu trúc + ẩn danh hóa trước khi gửi đi
│   │   ├── review/              # rà soát — xem docs/review.md
│   │   │   ├── profile.py       #   Plan: loại hợp đồng, vai trò của X, thương mại/dân sự
│   │   │   ├── classify.py      #   loại điều khoản của từng Điều (tên Điều → nội dung)
│   │   │   ├── checks.py        #   rủi ro "thiếu": thiếu điều khoản, thiếu thông tin các bên
│   │   │   ├── agent.py         #   có LLM: tóm tắt, hỏi theo từng Điều, kiểm chứng trích dẫn
│   │   │   ├── rules.py         #   item rule: Python so giá trị LLM trích được với ngưỡng
│   │   │   ├── graph.py         #   đồ thị LangGraph nối các bước
│   │   │   ├── service.py       #   bộ công cụ rà soát dùng chung cho API và CLI
│   │   │   ├── runs.py          #   một lần rà soát qua API: chạy, báo tiến độ, lưu kết quả
│   │   │   ├── decisions.py     #   Chấp nhận / Từ chối / Sửa: ai được quyết định, lúc nào
│   │   │   └── evaluation.py    #   chấm bằng hợp đồng thử
│   │   └── retrieval/           # tìm căn cứ luật (RAG) — xem docs/retrieval.md
│   │       ├── keywords.py      #   BM25: tìm khớp chính xác "8%", "Điều 301"
│   │       ├── embedding.py     #   mô hình nhúng vector chạy trên máy + bộ nhớ đệm vector
│   │       ├── index.py         #   Qdrant: tạo, nạp, tìm (dense / keywords / hybrid), lọc
│   │       ├── templates.py     #   kho điều khoản mẫu của X trong Qdrant — docs/templates.md
│   │       └── evaluation.py    #   đo chất lượng tìm kiếm bằng căn cứ trong checklist
│   ├── scripts/                 # docx_to_pdf.ps1, make_scans.py: tạo bộ thử PDF / scan
│   └── tests/                   # 302 test, không cần mạng, mô hình, khóa API hay tài khoản Google
│                                #   (test cơ sở dữ liệu cần PostgreSQL trên Docker, không có thì bỏ qua)
├── data/                        # xem data/README.md
│   ├── knowledge/               # taxonomy.yaml, checklist.yaml, legal_sources.yaml
│   ├── contracts/               # hợp đồng mẫu của X + hợp đồng thử có nhãn đáp án (YAML)
│   ├── models/                  # mô hình embedding tải về (không commit)
│   ├── raw/                     # bản tải về (không commit)
│   └── processed/               # kết quả xử lý (không commit)
├── docs/
│   ├── data-sources.md          # nguồn dữ liệu, quyết định kỹ thuật, giới hạn
│   ├── retrieval.md             # tìm căn cứ luật: mô hình, Qdrant, cách đánh giá, kết quả
│   ├── contracts.md             # hợp đồng mẫu + hợp đồng thử: định dạng, quy ước chấm điểm
│   ├── contract-reader.md       # đọc hợp đồng upload, kết quả đo, cài Google Document AI
│   ├── review.md                # rà soát: Plan, loại điều khoản, rủi ro "thiếu", Agent có LLM
│   ├── database.md              # cơ sở dữ liệu: các bảng, ràng buộc, bảng chỉ-thêm, migration
│   ├── auth.md                  # đăng nhập, phiên, khóa tạm, kiểm quyền
│   ├── upload.md                # upload hợp đồng, lưu file, bản scan cần đồng ý OCR
│   ├── review-api.md            # rà soát qua API: SSE tiến độ, lưu kết quả, nạp mô hình nền
│   ├── decisions.md             # quyết định của luật sư: chỉ thêm, ai được quyết định
│   ├── templates.md             # kho điều khoản mẫu trong Qdrant, dùng ở bước đề xuất sửa
│   ├── deploy.md                # triển khai backend trên Google Cloud (Cloud Run)
│   ├── sprint-plan.md           # kế hoạch các sprint và tiến độ
│   └── human-review.md          # việc cần người duyệt: nhãn của 11 hợp đồng thật
└── docker-compose.yml           # Qdrant + PostgreSQL cho môi trường phát triển
```

## Cài đặt (Windows, PowerShell)

Yêu cầu Python 3.12+. Mọi lệnh chạy trong thư mục `backend/`.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Nếu `pip` tải quá chậm, có thể dùng [uv](https://docs.astral.sh/uv/) để cài vào **cùng venv đó**:
`uv pip install -e ".[dev]"` (chạy sau khi đã kích hoạt `.venv`).

Nếu PowerShell báo *running scripts is disabled*, chạy một lần:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Trong VS Code: `Ctrl+Shift+P` → **Python: Select Interpreter** → chọn `backend\.venv`.

## Lệnh thường dùng

```powershell
legal-agent --help

# Kiểm tra taxonomy / checklist / danh mục văn bản luật có khớp nhau không
legal-agent knowledge validate

# Xây kho văn bản luật: kiểm tra hiệu lực trên vbpl.vn + tải toàn văn từ Công báo
legal-agent corpus crawl                       # tất cả văn bản
legal-agent corpus crawl --only LTM2005        # một văn bản
legal-agent corpus crawl --refresh             # tải lại kể cả khi đã có bản lưu
legal-agent corpus crawl --no-check-status     # bỏ qua bước vbpl.vn (nhanh hơn)

# Chia kho luật thành chunk → data/processed/legal/chunks.jsonl
legal-agent corpus chunk                       # mặc định tối đa 2000 ký tự nội dung

# Xem nguyên văn căn cứ pháp lý (dùng khi duyệt checklist)
legal-agent corpus cite LTM2005#D301 BLLD2019#D21.1.đ

# Tìm căn cứ luật (cần Qdrant: docker compose up -d qdrant — xem docs/retrieval.md)
legal-agent index embed                        # nhúng vector mọi chunk (không cần Qdrant)
legal-agent index build                        # nạp vào Qdrant (dùng lại vector đã nhúng)
legal-agent index templates                    # nạp điều khoản mẫu của X vào Qdrant (docs/templates.md)
legal-agent index search "phạt vi phạm hợp đồng tối đa bao nhiêu" --contract-type dich_vu
legal-agent index search "8%" --mode keywords --code LTM2005
legal-agent index eval                         # đo chất lượng tìm kiếm (câu hỏi checklist)
legal-agent index eval --source contracts      # … bằng điều khoản trong hợp đồng thử

# Hợp đồng mẫu + hợp đồng thử có nhãn (data/contracts/)
legal-agent contracts validate                 # nhãn khớp nội dung? độ phủ checklist?
legal-agent contracts render                   # sinh .docx → data/processed/contracts/

# Đọc hợp đồng upload (docs/contract-reader.md)
legal-agent contracts read hop-dong.docx       # các bên (ai là X), Điều → khoản → điểm
legal-agent contracts eval-read --format pdf   # chấm trên 35 hợp đồng thử: docx | pdf | scan

# Rà soát (docs/review.md)
legal-agent review run hop-dong.docx           # Plan + loại điều khoản + rủi ro "thiếu" (không LLM)
legal-agent review run hop-dong.docx --llm     # + 66 item cần đọc hiểu (cần LCA_ANTHROPIC_API_KEY)
legal-agent review eval                        # chấm trên 35 hợp đồng thử
legal-agent review eval --llm                  # chấm Agent có LLM trên bộ tune (splits.yaml)

# API (FastAPI) — cần cài thêm: pip install -e ".[api]"; triển khai: docs/deploy.md
fastapi dev                                    # chạy trên máy, Swagger ở http://127.0.0.1:8000/docs

# Cơ sở dữ liệu (cần: docker compose up -d postgres) — xem docs/database.md
alembic upgrade head                           # tạo / cập nhật bảng
alembic check                                  # model và migration có khớp nhau không

# Tài khoản đăng nhập (cần PostgreSQL) — xem docs/auth.md
legal-agent users seed-demo                    # 2 tài khoản mẫu, mật khẩu in ra một lần
legal-agent users list                         # tài khoản, trạng thái khóa

# Kiểm thử và kiểm tra code
pytest
ruff check src tests
ruff format src tests
```

Kết quả nằm ở `data/processed/legal/<MÃ>.json`, báo cáo ở `data/processed/legal/_report.json`.

## Cấu hình

Sao chép `backend/.env.example` thành `backend/.env` nếu cần đổi giá trị mặc định
(thư mục dữ liệu, User-Agent, mô hình embedding, địa chỉ Qdrant / Qdrant Cloud...).

## Skill cho Claude Code

Thư mục `.claude/skills/` chứa skill mà Claude Code tự dùng khi làm việc trong repo này (chọn cho
Sprint 2, đã đọc nội dung trước khi cài; phiên bản ghi trong `skills-lock.json`):

| Skill | Nguồn | Dùng cho |
|---|---|---|
| `fastapi` | đội FastAPI (fastapi/fastapi) | Viết API: dependency, model Pydantic, router, upload, giới hạn request |
| `postgresql-table-design` | wshobson/agents | Thiết kế bảng PostgreSQL: khóa, ràng buộc, index, kiểu dữ liệu |
| `cloud-run-basics` | Google (google/skills) | Triển khai backend lên Cloud Run: image, service, quyền, xử lý lỗi khi triển khai |
| `cloud-sql-basics` | Google (google/skills) | Tạo và kết nối PostgreSQL trên Cloud SQL |

Cài lại đúng phiên bản: `npx skills experimental_install` (ở thư mục gốc repo). Cập nhật: `npx skills
update -p`, rồi đọc lại phần thay đổi trước khi commit — skill chạy với đầy đủ quyền của agent.

Hai skill của Google dặn gắn nhãn thống kê `agent-skills/1.0 (skill:…)` vào mọi lệnh `gcloud`. Máy
phát triển đã tắt gửi thống kê (`disable_usage_reporting = True`), nên dự án **không gắn nhãn này**.
Ví dụ trong `cloud-sql-basics` tạo máy 2 CPU / 7,5 GB; dự án dùng gói nhỏ nhất `db-f1-micro`.

## Nguồn dữ liệu

Toàn văn lấy từ **Công báo Chính phủ**, tình trạng hiệu lực từ **vbpl.vn** (Bộ Tư pháp).
Crawler tôn trọng robots.txt, tự khai danh tính, giãn cách request. Chi tiết và giới hạn:
[docs/data-sources.md](docs/data-sources.md).
