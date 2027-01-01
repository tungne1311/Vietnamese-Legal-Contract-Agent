# Legal Contract Agent

**Trợ lý AI rà soát rủi ro hợp đồng tiếng Việt cho phòng pháp chế doanh nghiệp.**

Agent đọc hợp đồng mua bán hàng hóa, dịch vụ, lao động; đối chiếu từng điều khoản với 90 câu hỏi rủi
ro, văn bản pháp luật hiện hành và chính sách nội bộ; rồi đề xuất sửa kèm **trích dẫn nguyên văn** và
**căn cứ pháp lý**. AI chỉ đề xuất: chuyên viên quyết định từng đề xuất, trưởng phòng duyệt.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-1C3C3C)
![Claude](https://img.shields.io/badge/LLM-Claude%20Haiku%205.5-D97757)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-1.19-DC244C)
![Google Cloud](https://img.shields.io/badge/Google%20Cloud-Cloud%20Run-4285F4?logo=googlecloud&logoColor=white)

> **Tập đoàn X**, mọi hợp đồng mẫu và chính sách nội bộ (`NB-xx`) trong repo là **giả định**. Kết quả rà
> soát mang tính tư vấn, **không phải ý kiến pháp lý**.

**Bản chạy thử:** <https://legal-agent-web-731357655986.asia-southeast1.run.app> (tài khoản demo cấp
riêng).

**Video demo** (4 phút, không lời, quay trên bản chạy thử): [docs/demo.mp4](docs/demo.mp4). Gồm rà
soát, quyết định từng đề xuất, so sánh bản sửa của đối tác, trưởng phòng duyệt và xuất Word, soạn dự
thảo. Hợp đồng trong video là dữ liệu giả lập.

## Vấn đề và giải pháp

Phòng pháp chế rà soát hợp đồng thủ công: **chậm** (đọc từng điều khoản, đối chiếu luật và chính sách),
**không đều tay** (điều khoản bất lợi lẫn trong hợp đồng dài dễ bị sót), **không tích lũy** (cách sửa đã
được duyệt không được dùng lại).

Legal Contract Agent rà soát một hợp đồng 20 Điều trong **khoảng 2,5 phút với chi phí 0,02–0,03 US$**,
nêu rủi ro theo mức độ, mỗi rủi ro có đoạn trích nguyên văn, căn cứ luật và đoạn sửa. Luật sư giữ quyền
quyết định; những cách sửa được duyệt trở thành bộ nhớ của phòng cho các hợp đồng sau.

## Tính năng

| Nhóm | Có gì |
|---|---|
| Đọc hợp đồng | `.docx`, PDF; bản scan đọc bằng Google Document AI **chỉ khi người dùng đồng ý**, cảnh báo khi bản scan mờ. Tách các bên (nhận ra bên nào là X), phần căn cứ, Điều → khoản → điểm, phụ lục |
| Rà soát | 90 câu hỏi: 22 câu "thiếu điều khoản" và 16 câu so ngưỡng do **code** kết luận, 50 câu đọc hiểu do LLM, kiểm văn bản hết hiệu lực ở phần căn cứ. Cảnh báo **trái luật** thành nhóm riêng kèm nguyên văn điều luật. Rủi ro ngoài checklist chỉ nêu khi tìm được căn cứ. Mọi trích dẫn phải khớp nguyên văn |
| Đề xuất sửa | Đoạn sửa riêng cho hợp đồng ("sửa câu" hoặc "chèn điều khoản"), dựa trên điều khoản mẫu của X và điều khoản ưa dùng đã duyệt, theo cách gọi các bên và đánh số của chính hợp đồng; code chặn con số không rõ nguồn |
| Quy trình duyệt | Chấp nhận / Từ chối (bắt buộc lý do) / Sửa rồi chấp nhận → trình → trưởng phòng duyệt hoặc trả lại. Duyệt xong sinh **file Word chỉ gồm các thay đổi đã chấp nhận** |
| Phiên bản | So sánh bản sửa của đối tác (đúng cả khi đánh số lại), rủi ro mới / không còn; **rà soát chỉ phần đã đổi**, giữ quyết định cũ |
| Bộ nhớ tổ chức | Kho điều khoản ưa dùng (chuyên viên đề nghị, trưởng phòng duyệt, sửa, gộp); ghi chú áp dụng của trưởng phòng cho từng câu hỏi checklist, học từ lý do từ chối |
| Soạn dự thảo | Ghép từ mẫu của X theo phiếu thông tin; LLM chỉ chép từ mô tả bằng lời, không tự viết điều khoản; thông tin thiếu giữ `[●]`; tự rà soát, xuất Word |
| Bảo mật | Ẩn danh trước khi gửi LLM; phân quyền theo dữ liệu; nhật ký chỉ thêm; giới hạn tần suất; chống CSRF; xóa hẳn theo yêu cầu; phát hiện câu cài lệnh cho AI trong hợp đồng |

Cách dùng từng màn hình: [hướng dẫn sử dụng](docs/user-guide.md).

## Kết quả đo

Đo trên 32 hợp đồng thử có đáp án (chia **bộ để chỉnh** và **bộ để dành**; bộ để dành không bao giờ
dùng để chỉnh prompt) và 11 hợp đồng thật đã được người duyệt nhãn. Claude Haiku 5.5.

| Chỉ số | Mục tiêu | Kết quả |
|---|---|---|
| Rủi ro tìm đúng (bộ để dành) | — | **92,0%** (69/75) |
| Rủi ro mức cao tìm đúng (bộ để dành) | ≥ 85% | 78,9% (15/19) — **chưa đạt** |
| Tỷ lệ lần báo là đúng (bộ để dành) | ≥ 80% | **88,5%** |
| Dính "bẫy" — điều khoản trông giống rủi ro nhưng không phải | ≤ 20% | **0/9** |
| Đề xuất có trích dẫn khớp nguyên văn | 100% | **100%** (không khớp thì bị loại) |
| Rủi ro tìm đúng trên 11 hợp đồng thật | — | 50,8% (33/65); 68,8% khi bỏ 2 hợp đồng thuộc loại chưa hỗ trợ |
| Chi phí mỗi hợp đồng | ≤ 0,30 US$ | **0,02–0,03 US$** |
| Đọc `.docx` / PDF / scan rõ (578 Điều, Điều đúng nguyên văn) | — | 100% / 100% / 96,9% |
| Tìm căn cứ luật (73 câu hỏi): hit@5 | — | 86,3% |

Cách chấm và giới hạn của từng con số: [review.md](docs/review.md),
[contract-reader.md](docs/contract-reader.md), [retrieval.md](docs/retrieval.md).

## Kiến trúc

```mermaid
flowchart LR
    U["Chuyên viên / Trưởng phòng"] -->|HTTPS| FE["Next.js · Cloud Run"]
    FE -->|"/api/*"| API["FastAPI + LangGraph · Cloud Run"]
    API --> DB[("Cloud SQL<br/>PostgreSQL")]
    API --> GCS[("Cloud Storage")]
    API -->|chỉ bộ lọc| Q[("Qdrant<br/>điều khoản mẫu")]
    API -->|nội dung đã ẩn danh| LLM["Claude Haiku 5.5"]
    API -->|bản scan, khi được đồng ý| OCR["Document AI"]
```

- **LLM đọc hiểu, code quyết định.** So ngưỡng, xếp mức độ, kiểm trích dẫn và con số đều bằng Python.
  Trong 12 bước của đồ thị rà soát, 5 bước gọi LLM.
- **Con người trong vòng lặp ở tầng ứng dụng.** Quyết định lưu trong PostgreSQL, bảng chỉ thêm.
- **Chia nhỏ kèm tóm tắt.** Mỗi lần gọi một nhóm Điều cùng bản tóm tắt hợp đồng; phần cố định dùng
  prompt caching.
- **Đo trước khi tin.** Mọi thay đổi prompt hay quy tắc được chấm trên bộ có đáp án.

Chi tiết thành phần, luồng dữ liệu, API, triển khai, giới hạn: **[docs/architecture.md](docs/architecture.md)**.

## Bắt đầu nhanh

Windows / PowerShell (macOS, Linux: kích hoạt venv bằng `source .venv/bin/activate`). Cần Python 3.12+,
Node.js 20.9+, Docker Desktop, khóa API Anthropic. Đọc bản scan (tùy chọn) cần một processor Google
Document AI.

```powershell
# 1. PostgreSQL 18 và Qdrant (chỉ mở cho 127.0.0.1)
docker compose up -d postgres qdrant

# 2. Backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[api,dev]"
Copy-Item .env.example .env           # điền LCA_ANTHROPIC_API_KEY

# 3. Dữ liệu: kho luật (vài phút) và kho điều khoản mẫu; lần đầu tải mô hình nhúng ~2,3 GB
legal-agent corpus crawl
legal-agent index templates

# 4. Database và tài khoản mẫu (mật khẩu in ra một lần)
alembic upgrade head
legal-agent users seed-demo
fastapi dev                           # API ở http://127.0.0.1:8000, Swagger ở /docs

# 5. Giao diện (cửa sổ khác)
cd frontend
npm install
npm run dev                           # http://localhost:3000
```

Hợp đồng để thử: `legal-agent contracts render` sinh các file `.docx` trong `data/processed/contracts/`.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LCA_ANTHROPIC_API_KEY` | — | Bắt buộc để rà soát có LLM |
| `LCA_LLM_MODEL` · `LCA_LLM_EFFORT` | `claude-haiku-5-5` · `medium` | Mô hình và mức suy nghĩ |
| `LCA_DATABASE_URL` | PostgreSQL trong docker-compose | |
| `LCA_QDRANT_URL` · `LCA_QDRANT_API_KEY` | `http://127.0.0.1:6333` | |
| `LCA_DOCAI_PROJECT_ID` · `LCA_DOCAI_PROCESSOR_ID` · `LCA_DOCAI_LOCATION` | — · — · `us` | Bật OCR bản scan |
| `LCA_LLM_REDACT` | `true` | Ẩn danh trước khi gửi LLM |

Danh sách đầy đủ: [`backend/.env.example`](backend/.env.example). Trên Windows dùng `127.0.0.1` thay cho
`localhost` trong địa chỉ dịch vụ: `localhost` thử IPv6 trước, mỗi request chậm thêm ~2 giây.

## Kiểm thử

```powershell
cd backend
pytest                          # 698 test; LCA_REQUIRE_DB=1 để báo lỗi khi thiếu PostgreSQL
ruff check src tests migrations scripts
ruff format --check src tests migrations scripts
legal-agent openapi --check     # backend/openapi.json khớp với code

cd ..\frontend
npm test                        # 97 test logic
npm run typecheck               # gồm kiểu sinh từ OpenAPI
npm run lint
npm run test:e2e                # 19 test đầu-cuối: API thật, LLM giả, database tạm
```

Test không gọi mạng, không cần khóa API hay mô hình 2,3 GB: LLM, mô hình nhúng, OCR đều có bản giả.
Chất lượng Agent đo riêng bằng `legal-agent review eval --llm` (tốn tiền LLM, chạy khi đổi prompt hoặc
quy tắc).

## Triển khai

Google Cloud, vùng Singapore: giao diện và API trên Cloud Run (tự tắt khi không dùng), Cloud SQL,
Cloud Storage riêng tư, Secret Manager, Qdrant Cloud; mỗi service account chỉ có quyền tối thiểu.
Image build bằng Cloud Build, migration chạy bằng Cloud Run Job, kiểm tra sau deploy bằng
`legal-agent demo smoke`. Hướng dẫn và lịch sử deploy: [docs/deploy.md](docs/deploy.md).

## Bảo mật

- Hợp đồng chỉ rời Google Cloud ở hai chỗ: đoạn **đã ẩn danh** gửi Anthropic khi rà soát; bản scan gửi
  Document AI khi người dùng đồng ý.
- Chuyên viên chỉ thấy hợp đồng của mình; mọi quyền kiểm ở server.
- Log và nhật ký không chứa nội dung hợp đồng; quyết định và nhật ký không sửa, xóa được.
- Hợp đồng thật dùng để đánh giá nằm trong `data/private/`, không vào git, không lên cloud.

Mô hình mối đe dọa, các lớp kiểm soát và **việc phải làm trước khi dùng với hợp đồng thật**:
[docs/security.md](docs/security.md).

## Tài liệu

| Bạn là | Đọc |
|---|---|
| Người dùng (chuyên viên, trưởng phòng) | [Hướng dẫn sử dụng](docs/user-guide.md) |
| Người đánh giá | [Kiến trúc](docs/architecture.md) → [Rà soát: cách chấm, số đo](docs/review.md) → [Hợp đồng thử](docs/contracts.md) |
| Kỹ sư mới | [Kiến trúc](docs/architecture.md) → [Cơ sở dữ liệu](docs/database.md) → [Giao diện](docs/frontend.md) |
| Vận hành, CNTT, pháp chế hỏi về dữ liệu | [Triển khai](docs/deploy.md) → [Bảo mật](docs/security.md) |
| Sản phẩm | [Project Brief](docs/project-brief.md) → [PRD](docs/prd.md) → [Kế hoạch sprint](docs/sprint-plan.md) |

Mục lục đầy đủ: [docs/README.md](docs/README.md). Nguồn dữ liệu: toàn văn pháp luật từ Công báo Chính
phủ, tình trạng hiệu lực từ vbpl.vn ([data-sources.md](docs/data-sources.md)); mô hình nhúng
[`AITeamVN/Vietnamese_Embedding`](https://huggingface.co/AITeamVN/Vietnamese_Embedding) (Apache 2.0).

## Giới hạn đã biết

- Rủi ro **mức cao** trên bộ để dành đạt 78,9%, dưới mục tiêu 85%; phần sót chủ yếu ở câu so ngưỡng.
- Chỉ hỗ trợ hợp đồng mua bán hàng hóa, dịch vụ, lao động. "Hợp đồng kinh tế" giữa chủ đầu tư và nhà
  thầu, hợp đồng vận chuyển chưa được nhận ra — lý do chính khiến kết quả trên hợp đồng thật thấp hơn.
- Bản scan mờ: OCR hay sai dấu ở tên riêng và mã số; công cụ cảnh báo chứ không đoán lại.
- Chất lượng lời văn của đoạn sửa chưa chấm tự động được, cần luật sư đọc.
- Các phần có LLM của Sprint 5–6 (rủi ro ngoài checklist, ghi chú áp dụng, đọc mô tả để soạn dự thảo)
  mới kiểm bằng LLM giả, chưa đo bằng LLM thật.
- API vẫn công khai trên Internet (phải đăng nhập mới đọc được dữ liệu) và chạy một máy.

## Trạng thái

| Sprint | Nội dung | Trạng thái |
|---|---|---|
| 1 | Agent rà soát có LLM; số đo trên bộ có đáp án | ✅ 23/11/2026 |
| 2 | API, database, đăng nhập, tải lên, rà soát SSE, triển khai Google Cloud | ✅ 01/12 |
| 3 | Giao diện: danh sách, màn rà soát, track-changes, test đầu-cuối | ✅ 08/12 |
| 4 | Trình – duyệt, xuất Word, bảo mật, phát hành MVP | ✅ 09/12 |
| 5 | Phiên bản, rà soát bản sửa, cảnh báo trái luật, căn cứ hết hiệu lực | ✅ 30/12 |
| 6 | Bộ nhớ tổ chức, soạn dự thảo | ✅ 30/12 |
| 7 | Hợp đồng dài, scan mờ, tài liệu; còn đánh giá cuối, báo cáo chi phí, demo | ⏳ |

Tiến độ từng việc: [docs/sprint-plan.md](docs/sprint-plan.md). Repo chưa áp dụng giấy phép mã nguồn mở.
Skill Claude Code dùng khi phát triển nằm ở `.claude/skills/` (phiên bản ghim trong `skills-lock.json`).
