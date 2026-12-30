# Legal Contract Agent

**Trợ lý AI rà soát rủi ro hợp đồng tiếng Việt cho phòng pháp chế doanh nghiệp.**

Agent đọc hợp đồng mua bán, dịch vụ, lao động; đối chiếu từng điều khoản với 88 câu hỏi rủi ro, văn
bản pháp luật hiện hành và chính sách nội bộ; rồi đề xuất sửa đổi kèm **trích dẫn nguyên văn** và
**căn cứ pháp lý**. AI chỉ đề xuất — mọi thay đổi phải được chuyên viên pháp chế chấp nhận và trưởng
phòng duyệt.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-1C3C3C)
![Claude](https://img.shields.io/badge/LLM-Claude%20Haiku%205.5-D97757)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-1.19-DC244C)
![Google Cloud](https://img.shields.io/badge/Google%20Cloud-Cloud%20Run-4285F4?logo=googlecloud&logoColor=white)
![Trạng thái](https://img.shields.io/badge/tr%E1%BA%A1ng%20th%C3%A1i-Sprint%203-orange)

> Đơn vị sử dụng **Tập đoàn X** và mọi hợp đồng mẫu, chính sách nội bộ (`NB-xx`) trong repo là **giả
> định**. Kết quả rà soát mang tính tư vấn, **không phải ý kiến pháp lý**.

## Mục lục

- [Vấn đề và giải pháp](#vấn-đề-và-giải-pháp)
- [Tính năng](#tính-năng)
- [Kết quả đo](#kết-quả-đo)
- [Kiến trúc](#kiến-trúc)
- [Công nghệ](#công-nghệ)
- [Bắt đầu nhanh](#bắt-đầu-nhanh)
- [API](#api)
- [Dòng lệnh](#dòng-lệnh)
- [Cấu hình](#cấu-hình)
- [Bảo mật và quyền riêng tư](#bảo-mật-và-quyền-riêng-tư)
- [Kiểm thử](#kiểm-thử)
- [Triển khai](#triển-khai)
- [Cấu trúc repo](#cấu-trúc-repo)
- [Lộ trình](#lộ-trình)
- [Giới hạn đã biết](#giới-hạn-đã-biết)
- [Tài liệu](#tài-liệu)

## Vấn đề và giải pháp

Phòng pháp chế rà soát hợp đồng thủ công: **chậm** (đọc từng điều khoản, đối chiếu luật và chính sách),
**không đều tay** (điều khoản bất lợi nằm lẫn trong hợp đồng dài dễ bị sót), **không tích lũy** (cách
sửa đã được duyệt không được dùng lại).

Legal Contract Agent là ứng dụng web cho hai vai trò — **chuyên viên pháp chế** và **trưởng phòng**:

1. Chuyên viên tải hợp đồng lên (`.docx`, PDF, bản scan).
2. Agent xác định loại hợp đồng và vai trò của X, xếp loại từng Điều, hỏi đúng các câu rủi ro áp dụng,
   kiểm chứng từng trích dẫn, so ngưỡng bằng code, viết đoạn sửa riêng cho hợp đồng.
3. Chuyên viên **Chấp nhận / Từ chối (kèm lý do) / Sửa rồi chấp nhận** từng đề xuất.
4. Trưởng phòng xem các quyết định và lý do, duyệt hoặc trả lại.

Chi tiết: [Project Brief](docs/project-brief.md) · [PRD](docs/prd.md).

## Tính năng

**Đã có (backend + API):**

| Nhóm | Tính năng |
|---|---|
| Đọc hợp đồng | `.docx` và PDF có chữ đọc trên máy chủ; bản scan đọc bằng Google Document AI **chỉ khi người dùng đồng ý**. Tách các bên (nhận ra bên nào là X), Điều → khoản → điểm, phụ lục, khối ký tên |
| Rà soát | 88 câu hỏi rủi ro: 22 câu "thiếu điều khoản" (code), 16 câu so ngưỡng (LLM trích con số, **code so ngưỡng**), 50 câu đọc hiểu (LLM). Mọi trích dẫn được kiểm khớp nguyên văn; câu sai được hỏi lại một lần. Phân biệt "rủi ro" và "cần xem xét". **Cảnh báo trái luật** (25 câu) thành nhóm riêng trên cùng, kèm nguyên văn điều luật bị vi phạm; bị từ chối thì trưởng phòng thấy ngay ([docs/illegal.md](docs/illegal.md)) |
| Đề xuất sửa | Đoạn sửa riêng "thay câu" hoặc "chèn điều khoản", dựa trên điều khoản mẫu của X lấy từ Qdrant và điều khoản ưa dùng trưởng phòng đã duyệt; code chặn con số không rõ nguồn. Viết theo **quy ước của chính hợp đồng**: code đọc cách gọi các bên và cách đánh số khoản, đổi tên các bên trong điều khoản mẫu cho đúng hợp đồng, loại đoạn sửa gọi các bên bằng tên lạ, chia điều khoản chèn mỗi khoản một dòng. Quy ước của X lưu ở `style.yaml`, kiểm với mẫu ([docs/style.md](docs/style.md)) |
| Kho điều khoản ưa dùng | Câu chuyên viên đã sửa đưa được vào kho của phòng: máy chủ bỏ tên các bên, họ tên, mã số, email, điện thoại; **trưởng phòng duyệt** rồi các lần rà soát sau mới dùng cho hợp đồng cùng loại. Tìm không dấu; trưởng phòng **sửa** thành bản sửa (bản cũ giữ lại để tra) và **gộp** điều khoản gần giống (máy gợi ý cặp giống từ 80%). Kho chỉ nằm trong PostgreSQL, không lên Qdrant Cloud ([docs/preferred-clauses.md](docs/preferred-clauses.md)) |
| Học từ quyết định | Trưởng phòng xem **lý do luật sư từ chối đề xuất, gom theo từng câu hỏi checklist**, rồi viết một ghi chú áp dụng (vd mức X chấp nhận được). Agent đọc ghi chú kèm câu hỏi đó từ lần rà soát sau; tỷ lệ chấp nhận trước / sau khi có ghi chú tính từ database. Lý do từ chối không bao giờ gửi cho LLM; ghi chú có họ tên, email, điện thoại, mã số thì bị chặn ([docs/item-notes.md](docs/item-notes.md)) |
| Soạn dự thảo | Chuyên viên mô tả bằng lời hoặc điền thẳng phiếu thông tin; thiếu thông tin bắt buộc thì **hỏi lại** (điền, hoặc để trống). Code ghép dự thảo từ **mẫu của X** (dịch vụ, mua bán, lao động) và điều khoản ưa dùng đã duyệt: chỉ điền vào ô trống của mẫu, thông tin chưa có giữ `[●]`, không tự bịa. LLM chỉ chép nguyên văn từ mô tả vào phiếu, code kiểm từng đoạn. Dự thảo xuất file Word, tự rà soát rồi thành hợp đồng mới; có thông tin rồi thì **soạn tiếp** từ chính phiếu đó thành phiên bản mới ([docs/drafting.md](docs/drafting.md)) |
| Bộ nhớ tổ chức | Một trang cho những gì phòng pháp chế đã dạy công cụ: kho điều khoản ưa dùng, ghi chú áp dụng của checklist, quy ước văn phong và các mẫu soạn dự thảo của X (hai phần sau chỉ đọc). Kèm việc cần làm: đề nghị chờ duyệt, cặp điều khoản cần gộp ([docs/memory.md](docs/memory.md)) |
| Căn cứ pháp lý | Kho 11 văn bản luật crawl từ Công báo, tình trạng hiệu lực từ vbpl.vn; trích nguyên văn theo mã `LTM2005#D301`; tìm kiếm hybrid (vector + BM25) trên Qdrant |
| Điều phối | Đồ thị **LangGraph**; tiến độ từng bước đẩy về trình duyệt bằng **Server-Sent Events** |
| Quyết định | Chấp nhận / Từ chối / Sửa; lịch sử **chỉ thêm**, cơ sở dữ liệu chặn sửa, xóa bằng trigger |
| Trình – duyệt | Chuyên viên trình, trưởng phòng duyệt hoặc trả lại kèm nhận xét (hàng chờ "Chờ duyệt"). Duyệt xong sinh **phiên bản mới chỉ gồm các thay đổi đã chấp nhận**, tải về dạng file Word; chỗ nào không áp dụng tự động được thì ghi rõ để sửa tay |
| Phiên bản | Tải **bản sửa** của hợp đồng (vd bản đối tác gửi lại) rồi xem khác gì bản trước: Điều nào sửa / thêm / bỏ / chỉ đổi số (ghép theo nội dung nên đúng cả khi bị đánh số lại), từng đoạn kiểu track-changes, câu tóm tắt, và **rủi ro nào mới phát sinh, rủi ro nào không còn** so với lần rà soát trước ([docs/versions.md](docs/versions.md)). Rà soát bản sửa **chỉ hỏi lại phần đã đổi**: phần không đổi giữ đề xuất và quyết định của lần trước ([docs/rereview.md](docs/rereview.md)) |
| Nhật ký | Ai, lúc nào, làm gì với hợp đồng và tài khoản, viết thành câu tiếng Việt; **chỉ thêm** (trigger, API chỉ đọc); xem theo hợp đồng, hoặc toàn bộ (trưởng phòng) có lọc; còn lại sau khi hợp đồng bị xóa |
| Tài khoản | Hai vai trò; mật khẩu argon2id; phiên lưu ở server (cookie httpOnly / Bearer); khóa tạm khi đăng nhập sai; kiểm quyền ở server cho mọi endpoint; giao diện web đăng nhập, ẩn và chặn trang theo vai trò |
| Riêng tư | Ẩn danh hóa tên các bên, mã số thuế, số tài khoản, CCCD, email, điện thoại trước khi gửi LLM; nhật ký và log không chứa nội dung hợp đồng |
| Bảo mật | Giới hạn số lần gọi theo tài khoản (rà soát, tải lên, đọc bản scan tính theo giờ); chặn yêu cầu ghi gửi từ trang web khác; header bảo mật; trưởng phòng **xóa hẳn hợp đồng theo yêu cầu** (nhật ký vẫn giữ ai xóa, lúc nào) |
| Chống cài lệnh cho AI | Nội dung hợp đồng là dữ liệu, không phải chỉ dẫn: hợp đồng nằm trong thẻ riêng của prompt; câu kiểu "bỏ qua các hướng dẫn trước" (kể cả gõ không dấu, tiếng Anh, chữ ẩn trong Word) bị phát hiện và **cảnh báo luật sư** trên màn rà soát; đoạn sửa làm theo câu cài lệnh bị loại. Đã thử với LLM thật: 57 lần rà soát, không lần nào làm theo ([docs/prompt-injection.md](docs/prompt-injection.md)) |

**Đang làm / kế tiếp:** Sprint 4 xong 09/12 — MVP đã phát hành trên Cloud Run, có dữ liệu demo
(`legal-agent demo seed`) và lệnh kiểm tra nhanh sau deploy (`legal-agent demo smoke`). Sprint 5 xong
cả 6 việc (phiên bản và so sánh, rà soát bản sửa, cảnh báo trái luật, căn cứ hết hiệu lực, rủi ro
ngoài checklist, xếp loại tới từng khoản); riêng rủi ro ngoài checklist chưa đo đầu-cuối bằng LLM.
Sprint 6 xong cả 5 việc: 6.1 (kho điều khoản ưa dùng), 6.2 (học từ quyết định: ghi chú áp dụng của
trưởng phòng), 6.3 (quy ước văn phong), 6.4 (soạn dự thảo từ mẫu của X) và 6.5 (trang bộ nhớ tổ
chức, quản lý kho, soạn tiếp dự thảo); các phần có LLM chưa đo bằng LLM thật. Tiếp theo là Sprint 7
(đánh giá cuối, hoàn thiện, báo cáo).
Xem [Lộ trình](#lộ-trình).

## Kết quả đo

Đo trên bộ hợp đồng có đáp án: 32 hợp đồng thử (chia **bộ để chỉnh** và **bộ để dành** — bộ để dành
không bao giờ dùng để chỉnh prompt) và 11 hợp đồng thật đã được người duyệt nhãn.

**Rà soát** — Claude Haiku 5.5, kết quả cuối Sprint 1 ([docs/review.md](docs/review.md)):

| Chỉ số (bộ để dành) | Mục tiêu | Kết quả |
|---|---|---|
| Rủi ro tìm đúng | — | **69/75 (92,0%)** |
| Rủi ro mức cao tìm đúng | ≥ 85% | 15/19 (78,9%) — **chưa đạt** |
| Tỷ lệ lần báo là đúng | ≥ 80% | **88,5%** |
| Dính "bẫy" (điều khoản trông giống rủi ro nhưng không phải) | ≤ 20% | **0/9** |
| Đề xuất có trích dẫn khớp nguyên văn | 100% | **100%** (không khớp thì bị loại) |
| Chi phí / thời gian mỗi hợp đồng | ≤ 0,30 USD | **~0,021 USD** / ~70 giây |

Trên 11 hợp đồng thật: 33/65 rủi ro (50,8%); phần lớn rủi ro bị sót nằm ở 2 hợp đồng "HỢP ĐỒNG KINH
TẾ" mà bước nhận loại hợp đồng chưa nhận ra (xem [Giới hạn](#giới-hạn-đã-biết)).

**Đọc hợp đồng** — 35 hợp đồng, 578 Điều ([docs/contract-reader.md](docs/contract-reader.md)):
`.docx` đúng 100% mọi chỉ số; PDF chia đoạn đúng 99,7%; bản scan qua OCR đúng nguyên văn 96,9% số Điều.
Hợp đồng dài 39 trang (31 Điều, 8 phụ lục) đọc đúng hết từ `.docx` và PDF. Bản scan mờ: đúng số và tên
93,9% số Điều, sai 0,5% số ký tự, cả 35 bản đều có cảnh báo "Bản scan có vẻ mờ".

**Tìm căn cứ luật** — 73 câu hỏi, 155 căn cứ ([docs/retrieval.md](docs/retrieval.md)): hybrid
hit@5 **86,3%**, recall@10 77,4%, MRR 0,750.

**Qua API** — một lần rà soát thật (hợp đồng thử HD-DV-01, 23 Điều): 87 giây, 32 lần gọi LLM,
0,029 USD, 9 rủi ro + 1 cần xem xét, 6 có đoạn sửa riêng ([docs/review-api.md](docs/review-api.md)).

## Kiến trúc

```mermaid
flowchart LR
    U["Chuyên viên / Trưởng phòng"] -->|HTTPS| FE["Next.js · Cloud Run"]
    FE -->|"/api/* · cookie httpOnly · IP người dùng"| API["FastAPI · Cloud Run"]
    API --> DB[("PostgreSQL<br/>Cloud SQL")]
    API --> GCS[("Cloud Storage<br/>file gốc")]
    API -->|chỉ bộ lọc| Q[("Qdrant<br/>điều khoản mẫu · kho luật")]
    API -->|nội dung đã ẩn danh| LLM["Claude Haiku 5.5<br/>Anthropic API"]
    API -->|"bản scan, khi được đồng ý"| OCR["Google Document AI"]
```

Luồng rà soát — mỗi bước là một nút của đồ thị LangGraph
([review/graph.py](backend/src/legal_agent/review/graph.py)):

```mermaid
flowchart LR
    plan["plan<br/>loại HĐ, vai trò X,<br/>loại từng Điều"] --> prepare["prepare<br/>ẩn danh hóa"]
    prepare --> digest["digest<br/>tóm tắt · LLM"] --> assign["assign<br/>chọn câu hỏi"]
    assign --> ask["ask<br/>hỏi theo Điều · LLM"] --> verify["verify<br/>kiểm trích dẫn,<br/>so ngưỡng"]
    verify -->|có câu cần hỏi lại| again["ask_again →<br/>verify_again"]
    verify --> explore["explore<br/>rủi ro ngoài checklist<br/>câu hỏi pháp lý → tra luật · LLM"]
    again --> explore --> propose["propose<br/>đoạn sửa · LLM<br/>+ mẫu từ Qdrant"]
    propose --> finalize["finalize<br/>xếp theo mức độ"]
```

Nguyên tắc thiết kế:

- **LLM đọc hiểu, code quyết định.** So ngưỡng (mức phạt, thời hạn, lương tối thiểu) do Python làm;
  trích dẫn, con số trong đoạn sửa được code kiểm trước khi hiển thị.
- **Con người trong vòng lặp ở tầng ứng dụng.** Quyết định lưu trong PostgreSQL, không dùng
  `interrupt` của LangGraph — người duyệt quyết định sau nhiều giờ, qua hai vai trò.
- **Chạy trong request.** Cloud Run chỉ cấp CPU khi có request, nên rà soát chạy trong request và đẩy
  tiến độ bằng SSE; trình duyệt ngắt giữa chừng thì lần rà soát vẫn chạy nốt và lưu kết quả.
- **Đo trước khi tin.** Mỗi thay đổi về prompt hay quy tắc được chấm trên bộ có đáp án.

## Công nghệ

| Lớp | Công nghệ |
|---|---|
| Ngôn ngữ, công cụ | Python 3.12, Ruff, pytest, Typer (CLI) |
| API | FastAPI 0.165 (SSE, giới hạn kích thước request), Pydantic 2 |
| Agent | LangGraph 1.2; Anthropic SDK (structured output, prompt caching); Claude Haiku 5.5 |
| Tìm kiếm | Qdrant 1.19 (hybrid dense + BM25, lọc payload); `AITeamVN/Vietnamese_Embedding` (1.024 chiều, chạy trên máy chủ) |
| Đọc tài liệu | python-docx, pypdfium2; Google Document AI (OCR bản scan) |
| Dữ liệu | PostgreSQL 18, SQLModel, Alembic, psycopg 3 |
| Bảo mật | argon2-cffi, phiên lưu ở server, Secret Manager |
| Hạ tầng | Docker Compose (phát triển); Google Cloud Run, Cloud SQL, Cloud Storage, Artifact Registry, Cloud Build |
| Giao diện | Next.js 16 (App Router), React 19, shadcn/ui (Base UI), Tailwind CSS 4, TypeScript 5.9; kiểu API sinh từ OpenAPI (`openapi-typescript`, `openapi-fetch`); chạy trên Cloud Run |

## Bắt đầu nhanh

Hướng dẫn cho Windows / PowerShell (macOS, Linux: đổi lệnh kích hoạt venv thành
`source .venv/bin/activate`).

**Cần có:** Python 3.12+, Node.js 20.9+ (giao diện), Docker Desktop, Git. Để rà soát có LLM: khóa API Anthropic. Để đọc bản scan
(tùy chọn): processor Google Document AI — [docs/contract-reader.md](docs/contract-reader.md).

```powershell
# 1. Dịch vụ chạy kèm: PostgreSQL 18 và Qdrant (chỉ mở cho 127.0.0.1)
docker compose up -d postgres qdrant

# 2. Môi trường Python
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[api,dev]"

# 3. Cấu hình: điền LCA_ANTHROPIC_API_KEY (mọi biến khác có giá trị mặc định)
Copy-Item .env.example .env

# 4. Dữ liệu: kho văn bản luật (crawl lịch sự, vài phút) và kho điều khoản mẫu
#    Lần đầu tải mô hình embedding (~2,3 GB) vào data/models/
legal-agent corpus crawl
legal-agent index templates

# 5. Cơ sở dữ liệu và tài khoản mẫu (mật khẩu ngẫu nhiên, in ra MỘT lần)
alembic upgrade head
legal-agent users seed-demo

# 6. Chạy API
fastapi dev

# 7. Giao diện (cửa sổ PowerShell khác)
cd frontend
npm install
npm run dev
```

Mở <http://localhost:3000>, đăng nhập bằng tài khoản mẫu ở bước 5, tải hợp đồng lên ở trang Hợp đồng,
bấm vào tên hợp đồng rồi "Rà soát hợp đồng" ([docs/frontend.md](docs/frontend.md)).

Hoặc dùng thẳng API: mở <http://127.0.0.1:8000/docs> → **Authorize** (email ở ô `username`) → `POST /contracts` tải một
hợp đồng → `POST /contracts/{id}/versions/1/reviews` để rà soát. Lần khởi động đầu, máy chủ nhúng các
Điều mẫu (vài phút); `GET /health` báo `san_sang` khi xong — đăng nhập, upload dùng được ngay từ đầu.

Có thể thử ngay với hợp đồng thử sinh từ dữ liệu có sẵn: `legal-agent contracts render` tạo các file
`.docx` trong `data/processed/contracts/`.

Gặp sự cố khi cài: PowerShell báo *running scripts is disabled* → chạy một lần
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. `pip` chậm → dùng
[uv](https://docs.astral.sh/uv/): `uv pip install -e ".[api,dev]"` trong cùng venv.

## API

Tài liệu tương tác (Swagger) ở `/docs` khi chạy máy chủ. Mọi endpoint, trừ `/health` và nhóm đăng
nhập, đều cần đăng nhập — có test gọi lần lượt mọi endpoint không kèm phiên và đòi `401`.

| Nhóm | Endpoint | Tài liệu |
|---|---|---|
| Đăng nhập | `POST /auth/login` (cookie) · `POST /auth/token` (Bearer) · `POST /auth/logout` · `GET /auth/me` | [auth.md](docs/auth.md) |
| Hợp đồng | `POST /contracts` (upload) · `GET /contracts` · `GET /contracts/{id}` · `GET …/versions/{no}/content` · `GET …/versions/{no}/file` · `POST …/versions/{no}/ocr` (đồng ý OCR) · `DELETE /contracts/{id}` (trưởng phòng, xóa hẳn theo yêu cầu) | [upload.md](docs/upload.md) · [security.md](docs/security.md) |
| Rà soát | `POST …/versions/{no}/reviews` (**SSE**) · `GET …/versions/{no}/reviews` · `GET /reviews/{id}` | [review-api.md](docs/review-api.md) |
| Quyết định | `POST /findings/{id}/decisions` · `GET /findings/{id}/decisions` · `GET /contracts/{id}/decisions` | [decisions.md](docs/decisions.md) |
| Kho điều khoản | `GET /decisions/{id}/preferred-clause-draft` · `POST /decisions/{id}/preferred-clause` (chuyên viên đề nghị) · `GET /preferred-clauses?q=` (tìm không dấu) · `POST /preferred-clauses/{id}/review` (trưởng phòng duyệt / từ chối / ngừng dùng) · `POST /preferred-clauses/{id}/revise` · `POST /preferred-clauses/{id}/merge` · `GET /preferred-clauses/similar` (trưởng phòng sửa, gộp, xem cặp gần giống) · `GET /clause-types` | [preferred-clauses.md](docs/preferred-clauses.md) |
| Soạn dự thảo | `GET /drafts/forms` (phiếu thông tin, điều khoản ưa dùng chọn được) · `POST /drafts/intake` (LLM đọc mô tả bằng lời) · `POST /drafts` (ghép, tự rà soát, lưu thành hợp đồng mới; có `contract_id` thì soạn tiếp thành phiên bản mới) | [drafting.md](docs/drafting.md) |
| Bộ nhớ tổ chức | `GET /style` (quy ước văn phong của X, chỉ đọc) | [memory.md](docs/memory.md) |
| Ghi chú checklist | `GET /checklist-feedback` (trưởng phòng: quyết định và lý do từ chối theo item) · `GET /item-notes` · `POST /item-notes` · `POST /item-notes/{id}/retire` (trưởng phòng viết / sửa / bỏ) | [item-notes.md](docs/item-notes.md) |
| Trình – duyệt | `POST /contracts/{id}/approvals` (trình / duyệt / trả lại; duyệt sinh bản đã duyệt) · `GET /contracts/{id}/approvals` · `GET /contracts/{id}/versions/{n}/file` (tải file Word bản đã duyệt) | [approvals.md](docs/approvals.md) |
| Phiên bản | `POST /contracts/{id}/versions` (tải bản sửa) · `GET …/versions/{n}/compare?base=` (so hai phiên bản, rủi ro mới / không còn) | [versions.md](docs/versions.md) |
| Nhật ký | `GET /contracts/{id}/audit` · `GET /audit` (trưởng phòng; lọc theo nhóm, người làm, hợp đồng) — chỉ đọc | [audit.md](docs/audit.md) |
| Quản trị | `GET /users` (trưởng phòng) | [auth.md](docs/auth.md) |
| Vận hành | `GET /health` · `GET /health/embedding` | [review-api.md](docs/review-api.md) |

Ví dụ luồng sự kiện của một lần rà soát (mỗi sự kiện một dòng `data:`, loại nằm ở trường `type`):

```
data: {"type": "run", "run_id": 1}
data: {"type": "step", "step": "plan", "status": "xong", "plan": {"contract_type": "dich_vu", "x_role": "ben_mua", …}}
data: {"type": "step", "step": "ask", "label": "Hỏi LLM theo từng Điều", "status": "bat_dau"}
: ping
data: {"type": "done", "findings": 9, "needs_review": 1, "with_proposal": 6, "cost_usd": 0.029, …}
```

OpenAPI đầy đủ nằm ở [`backend/openapi.json`](backend/openapi.json) (xuất bằng `legal-agent openapi`);
giao diện dùng kiểu TypeScript sinh từ file này — [docs/api-client.md](docs/api-client.md).

## Dòng lệnh

CLI `legal-agent` dùng cho dữ liệu, đánh giá và quản trị (`legal-agent --help` để xem đủ):

| Lệnh | Việc |
|---|---|
| `knowledge validate` | Kiểm tra taxonomy, checklist, danh mục văn bản luật, quy ước văn phong, phiếu soạn dự thảo khớp nhau và khớp mẫu |
| `drafts check [--out …]` | Soạn thử dự thảo mỗi loại hợp đồng bằng giá trị mẫu của phiếu, tự rà soát, so với mẫu |
| `corpus crawl` · `corpus chunk` · `corpus cite LTM2005#D301` | Xây kho văn bản luật, chia chunk, xem nguyên văn căn cứ |
| `index build` · `index templates` · `index search "…"` · `index eval [--query …] [--memory]` | Nạp Qdrant (kho luật, điều khoản mẫu), tìm thử, đo chất lượng tìm kiếm (kể cả bằng câu hỏi pháp lý LLM viết) |
| `contracts validate` · `contracts render` · `contracts read <file>` · `contracts eval-read` | Hợp đồng mẫu và hợp đồng thử: kiểm nhãn, sinh `.docx`, đọc thử, chấm bộ đọc |
| `review run <file> [--llm]` · `review eval [--llm]` · `review eval-real` · `review eval-mixed` · `review eval-open` | Rà soát một file; chấm trên bộ có đáp án; bộ trộn khoản (rủi ro nằm lẫn ở Điều khác loại, không LLM); rủi ro ngoài checklist (ẩn item đáp án, có LLM) |
| `users seed-demo` · `users create` · `users list` · `users set-password` · `users unlock` | Quản lý tài khoản |

Cơ sở dữ liệu: `alembic upgrade head`, `alembic check` (model và migration khớp nhau) —
[docs/database.md](docs/database.md).

## Cấu hình

Mọi cấu hình đọc từ biến môi trường tiền tố `LCA_` hoặc `backend/.env`; danh sách đầy đủ kèm giải
thích trong [`backend/.env.example`](backend/.env.example). Các biến hay dùng:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LCA_ANTHROPIC_API_KEY` | — | Bắt buộc để rà soát có LLM |
| `LCA_LLM_MODEL` · `LCA_LLM_EFFORT` | `claude-haiku-5-5` · `medium` | Mô hình và mức suy nghĩ |
| `LCA_DATABASE_URL` | PostgreSQL trong docker-compose | Cloud SQL: kết nối qua Unix socket |
| `LCA_QDRANT_URL` · `LCA_QDRANT_API_KEY` | `http://127.0.0.1:6333` | Qdrant Cloud khi triển khai |
| `LCA_DOCAI_PROJECT_ID` · `LCA_DOCAI_PROCESSOR_ID` · `LCA_DOCAI_LOCATION` | — · — · `us` | Bật OCR bản scan |
| `LCA_STORAGE_BACKEND` · `LCA_GCS_BUCKET` | `local` | `gcs`: lưu file gốc trên Cloud Storage |
| `LCA_SESSION_COOKIE_SECURE` | `true` | Đặt `false` khi thử giao diện qua `http` trên máy |
| `LCA_LLM_REDACT` | `true` | Ẩn danh hóa trước khi gửi LLM |

Trên Windows, dùng `127.0.0.1` thay cho `localhost` trong mọi địa chỉ dịch vụ: `localhost` thử IPv6
trước và làm mỗi request chậm thêm ~2 giây ([docs/templates.md](docs/templates.md)).

## Bảo mật và quyền riêng tư

| Dữ liệu | Đi đâu | Khi nào | Bảo vệ |
|---|---|---|---|
| Nội dung hợp đồng | Anthropic Claude API | Khi rà soát | Ẩn danh hóa tên các bên, mã số, tài khoản, CCCD, email, điện thoại; khôi phục khi nhận về |
| Bản scan | Google Document AI (vùng `us`) | **Chỉ khi người dùng đồng ý** | Ghi nhận ai đồng ý, lúc nào, bao nhiêu trang **trước khi gửi**; cơ sở dữ liệu chặn lưu kết quả OCR không có người đồng ý |
| Điều khoản mẫu, văn bản luật | Qdrant | Nạp sẵn | Chỉ dữ liệu giả định và công khai; Qdrant chỉ nhận **bộ lọc**, không nhận nội dung hay vector của hợp đồng |
| File gốc | Cloud Storage riêng tư / thư mục cục bộ | Khi upload | Tên lưu do máy chủ sinh; kiểm tra nội dung file, giới hạn 20 MB, chặn zip bomb |

Ngoài ra:

- **Tài khoản:** argon2id; phiên lưu ở server (chỉ giữ mã băm token), hết hạn sau 30 phút không thao
  tác hoặc 8 giờ; cookie `HttpOnly`, `Secure`, `SameSite=Lax`; khóa tài khoản 15 phút sau 5 lần
  đăng nhập sai; chặn địa chỉ IP sai 20 lần trong 15 phút (trước khi chạm cơ sở dữ liệu).
- **Quyền:** chuyên viên chỉ thấy hợp đồng của mình (hợp đồng người khác trả `404`); trưởng phòng
  không quyết định thay từng đề xuất (`403`).
- **Nhật ký:** quyết định và nhật ký hoạt động **chỉ thêm** — trigger PostgreSQL chặn `UPDATE`,
  `DELETE`, `TRUNCATE`; không ghi nội dung hợp đồng, tên file hay mật khẩu vào log. Lỗi không lường
  trước chỉ ghi loại lỗi và vị trí, không ghi thông điệp lỗi.
- **Lưu trữ:** file và cơ sở dữ liệu mã hóa khi lưu (khóa do Google quản lý), mọi chặng truyền đi bằng
  HTTPS; khóa bí mật nằm trong Secret Manager, không có trong git hay image.
- **Giới hạn tần suất** theo tài khoản: 300 lần gọi / phút; mỗi giờ 30 lần tải lên, 20 lần rà soát,
  10 lần gửi bản scan đi đọc → `429` kèm thời gian chờ.
- **Trang web khác:** API không bật CORS; giao diện chặn POST / PUT / PATCH / DELETE gửi từ trang khác
  (`403`); header chống nhúng trang, chống đoán kiểu file, không lưu nội dung vào bộ nhớ đệm.
- **Xóa theo yêu cầu:** trưởng phòng xóa hẳn một hợp đồng (mọi phiên bản, file, kết quả rà soát, quyết
  định); nhật ký giữ dòng ghi ai xóa, lúc nào. Bản sao lưu còn lại tự hết hạn sau 7 ngày.
- **Hợp đồng thật** dùng để đánh giá nằm trong `data/private/`, không bao giờ đưa vào git hay lên cloud.

Ẩn danh hóa chỉ **giảm** rủi ro: nội dung điều khoản vẫn rời hệ thống khi gọi LLM. Dùng thật cần thỏa
thuận không lưu dữ liệu với nhà cung cấp hoặc mô hình chạy nội bộ. Chi tiết, kể cả việc chưa làm:
[docs/security.md](docs/security.md).

## Kiểm thử

```powershell
cd backend
pytest                      # 698 test
ruff check src tests migrations
ruff format --check src tests migrations
legal-agent openapi --check  # backend/openapi.json còn khớp với code

cd ..\frontend
npm test                    # 97 test: thời gian rà soát theo độ dài, nhật ký trống theo bộ lọc, bộ nhớ tổ chức, quản lý kho, soạn tiếp, câu cài lệnh cho AI, soạn dự thảo, nhật ký, bản đã duyệt, hàng chờ, bộ lọc theo quyết định, điều kiện trình, vị trí chèn, track-changes, tách luồng SSE, ?next= an toàn, bảng quyền, chuyển tiếp /api, chặn ghi từ trang khác, tìm đoạn trích
npm run typecheck           # giao diện còn khớp với API (kiểu sinh từ OpenAPI)
npm run lint
npm run build
npm run test:e2e            # 19 test đầu-cuối (Playwright): API thật + LLM giả + database tạm
```

- Test không gọi mạng, không cần mô hình 2,3 GB, khóa API hay tài khoản Google: LLM, mô hình nhúng,
  OCR đều có bản giả; Qdrant chạy trong bộ nhớ.
- Test cơ sở dữ liệu chạy trên PostgreSQL thật (`docker compose up -d postgres`), mỗi file một database
  tạm. Không có server thì các test này bị bỏ qua và cuối kết quả có dòng **CẢNH BÁO** đếm số test bị
  bỏ qua; đặt `LCA_REQUIRE_DB=1` để báo lỗi thay vì bỏ qua.
- Chất lượng Agent đo bằng `legal-agent review eval --llm` (bộ để chỉnh) — tốn tiền gọi LLM, chạy khi
  đổi prompt hoặc quy tắc.

## Triển khai

Giao diện và backend đang chạy trên **Google Cloud Run**: giao diện Next.js
(<https://legal-agent-web-731357655986.asia-southeast1.run.app>, 512 MiB) chuyển tiếp `/api/*` tới
backend (1 vCPU, 4 GiB, CPU luôn được cấp); cả hai tự tắt khi không dùng. Kèm Cloud SQL (PostgreSQL
18), Cloud Storage riêng tư, Secret Manager và Qdrant Cloud; mỗi service account chỉ có quyền tối
thiểu. Image đóng sẵn mô hình embedding và dữ liệu rà soát, build bằng Cloud
Build (không cần Docker trên máy); migration chạy bằng Cloud Run Job.

Đo trên bản triển khai (01/12/2026): máy vừa bật trả lời đăng nhập sau ~2 giây, sẵn sàng rà soát
sau 52 giây; một lần rà soát 150 giây trên 1 vCPU; RAM đỉnh 2,24 GB. Hướng dẫn và số đo đầy đủ:
[docs/deploy.md](docs/deploy.md). Qua giao diện (08/12/2026): upload 0,6 giây, rà soát 164 giây với
tiến độ tới từng bước, chặn đăng nhập sai theo IP thật của người dùng.

## Cấu trúc repo

```
.
├── backend/
│   ├── src/legal_agent/
│   │   ├── api/              # FastAPI: đăng nhập, hợp đồng, rà soát (SSE), quyết định
│   │   ├── review/           # Agent: Plan, xếp loại Điều, LLM, quy tắc, đồ thị LangGraph, đánh giá
│   │   ├── contract_reader/  # đọc .docx / PDF / scan thành các bên → Điều → khoản → điểm
│   │   ├── retrieval/        # embedding, Qdrant (kho luật hybrid, kho điều khoản mẫu)
│   │   ├── legal_corpus/     # crawl Công báo + vbpl.vn, tách cấu trúc văn bản luật, trích dẫn
│   │   ├── llm/              # client Claude có cấu trúc, ẩn danh hóa
│   │   ├── db/               # bảng PostgreSQL (SQLModel)
│   │   ├── knowledge/        # taxonomy, checklist, danh mục văn bản luật
│   │   ├── contracts/        # hợp đồng mẫu và hợp đồng thử có nhãn
│   │   ├── auth.py · uploads.py · storage.py · config.py · cli.py
│   ├── migrations/           # Alembic
│   ├── tests/                # pytest
│   └── Dockerfile            # image Cloud Run
├── frontend/                 # giao diện Next.js + shadcn/ui; client API sinh từ OpenAPI
├── data/                     # tri thức, hợp đồng mẫu / thử (trong git); dữ liệu sinh ra (ngoài git)
├── docs/                     # tài liệu sản phẩm, thiết kế, số đo
└── docker-compose.yml        # PostgreSQL + Qdrant cho môi trường phát triển
```

Bố cục dữ liệu: [data/README.md](data/README.md).

## Lộ trình

| Sprint | Thời gian | Nội dung | Trạng thái |
|---|---|---|---|
| 1 | 16–22/11/2026 | Agent rà soát có LLM, chạy bằng dòng lệnh; số đo trên bộ có đáp án | ✅ Xong |
| 2 | 23–29/11 | API, cơ sở dữ liệu, đăng nhập, upload, rà soát SSE, quyết định, kho mẫu Qdrant, triển khai Google Cloud | ✅ Xong (01/12) — chạy trọn luồng trên Cloud Run |
| 3 | 30/11–06/12 | Giao diện MVP: danh sách hợp đồng, màn hình rà soát, so sánh đỏ/xanh | ✅ Xong (08/12) — chạy trên Cloud Run, có test đầu-cuối Playwright |
| 4 | 07–13/12 | Trình – duyệt, áp dụng thay đổi và xuất `.docx`, bảo mật, **phát hành MVP** | ✅ Xong (09/12) — MVP chạy trên Cloud Run, có dữ liệu demo |
| 5 | 14–20/12 | So sánh phiên bản, cảnh báo điều khoản trái luật | ✅ Xong (30/12) — rủi ro ngoài checklist chưa đo đầu-cuối |
| 6 | 21–27/12 | Bộ nhớ tổ chức, soạn dự thảo | ✅ Xong (30/12) — các phần có LLM chưa đo bằng LLM thật |
| 7 | 28/12–03/01/2027 | Đánh giá cuối, hoàn thiện, báo cáo | ⏳ |

Kế hoạch chi tiết và tiến độ từng việc: [docs/sprint-plan.md](docs/sprint-plan.md).

## Giới hạn đã biết

- Rủi ro **mức cao** trên bộ để dành đạt 78,9%, dưới mục tiêu 85%; phần sót chủ yếu ở câu so ngưỡng.
- Bước nhận loại hợp đồng chưa nhận ra "HỢP ĐỒNG KINH TẾ" và hợp đồng vận chuyển — lý do chính khiến kết
  quả trên hợp đồng thật thấp hơn.
- API vẫn công khai trên Internet (vẫn phải đăng nhập mới đọc được dữ liệu); bộ đếm giới hạn tần suất
  nằm trong bộ nhớ của một máy chủ — xem [docs/security.md](docs/security.md#việc-chưa-làm).
- Chất lượng lời văn của đoạn sửa chưa có đáp án để chấm tự động — cần luật sư đọc.
- Bản scan mờ: OCR hay đọc sai dấu ở tên riêng và mã số ("CỔ PHẦN" → "CÓ PHẦN"); bộ đọc cảnh báo chứ
  không đoán lại — [docs/contract-reader.md](docs/contract-reader.md#hợp-đồng-dài-và-bản-scan-mờ-việc-73-30122026).

Danh sách đầy đủ: [docs/review.md](docs/review.md#giới-hạn-đã-biết).

## Tài liệu

Mục lục toàn bộ tài liệu: **[docs/README.md](docs/README.md)**. Bắt đầu với
[Project Brief](docs/project-brief.md) (5 phút), rồi [PRD](docs/prd.md) và
[kế hoạch sprint](docs/sprint-plan.md).

### Nguồn dữ liệu

Toàn văn pháp luật lấy từ **Công báo Chính phủ**, tình trạng hiệu lực từ **vbpl.vn** (Bộ Tư pháp).
Crawler tôn trọng `robots.txt`, tự khai danh tính, giãn cách request —
[docs/data-sources.md](docs/data-sources.md). Mô hình embedding
[`AITeamVN/Vietnamese_Embedding`](https://huggingface.co/AITeamVN/Vietnamese_Embedding) (Apache 2.0).

### Phát triển với Claude Code

`.claude/skills/` chứa các skill Claude Code dùng khi làm việc trong repo: backend (`fastapi`,
`postgresql-table-design`), Google Cloud (`cloud-run-basics`, `cloud-sql-basics`), giao diện
(`shadcn`, `vercel-react-best-practices`, `frontend-design`, `web-design-guidelines`). Phiên bản ghim
trong `skills-lock.json`; cài lại bằng `npx skills install`. Dự án không gắn nhãn thống kê
`agent-skills` vào lệnh `gcloud` và dùng Cloud SQL `db-f1-micro` thay cho cấu hình mẫu của skill.

---

Repo chưa áp dụng giấy phép mã nguồn mở.
