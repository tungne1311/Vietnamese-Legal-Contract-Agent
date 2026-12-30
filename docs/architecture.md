# Kiến trúc hệ thống

Tài liệu cho kỹ sư tiếp nhận, vận hành hoặc đánh giá hệ thống. Mô tả bản đang chạy ngày 30/12/2026
(commit `5daf4a3`). Thiết kế chi tiết của từng thành phần nằm ở tài liệu riêng, có liên kết ở mỗi mục.

## 1. Tóm tắt

- **Một ứng dụng web, hai dịch vụ:** giao diện Next.js và API FastAPI, cả hai trên Google Cloud Run
  (Singapore). Dữ liệu ở Cloud SQL (PostgreSQL) và Cloud Storage.
- **Agent rà soát là một đồ thị LangGraph 12 bước chạy trong tiến trình API.** Chỉ 5 bước gọi LLM
  (Claude Haiku 5.5); các bước còn lại là code: nhận loại hợp đồng, xếp loại Điều, kiểm trích dẫn, so
  ngưỡng, xếp mức độ.
- **LLM đọc hiểu, code quyết định.** LLM không tự kết luận mức phạt có vượt luật hay không, không tự
  viết căn cứ luật, không đưa con số không có nguồn vào đoạn sửa.
- **Con người quyết định cuối.** Không có quyết định "Chấp nhận" thì không có thay đổi nào vào hợp
  đồng. Mọi quyết định và hoạt động được ghi vào nhật ký chỉ-thêm.
- **Một lần rà soát hợp đồng 20 Điều:** 27–32 lần gọi LLM, 0,02–0,03 US$, 70–90 giây trên máy phát
  triển, 150–165 giây trên Cloud Run 1 vCPU.

## 2. Bối cảnh và thành phần

```mermaid
flowchart LR
    U["Chuyên viên / Trưởng phòng<br/>(trình duyệt)"] -->|HTTPS| FE["Giao diện<br/>Next.js · Cloud Run"]
    FE -->|"/api/* (cùng tên miền)<br/>cookie phiên · IP người dùng"| API["API + Agent<br/>FastAPI · LangGraph · Cloud Run"]
    API --> DB[("Cloud SQL<br/>PostgreSQL 18")]
    API --> GCS[("Cloud Storage<br/>file gốc, bản đã duyệt")]
    API -->|"bộ lọc loại hợp đồng,<br/>loại điều khoản"| Q[("Qdrant Cloud<br/>điều khoản mẫu của X")]
    API -->|"đoạn hợp đồng đã ẩn danh"| LLM["Anthropic API<br/>Claude Haiku 5.5"]
    API -->|"bản scan, khi người dùng đồng ý"| OCR["Google Document AI"]
    SM["Secret Manager"] -.->|lúc khởi động| API
    SM -.-> FE
```

| Thành phần | Trách nhiệm | Công nghệ | Chạy ở |
|---|---|---|---|
| Giao diện | Màn hình cho hai vai trò; chuyển tiếp `/api/*` sang API phía máy chủ; chặn yêu cầu ghi từ trang khác | Next.js 16 (App Router), React 19, shadcn/ui, Tailwind 4 | Cloud Run `legal-agent-web`: 1 vCPU, 512 MiB, 0–2 máy |
| API | Xác thực, phân quyền, tải lên, đọc hợp đồng, chạy Agent, quyết định, trình – duyệt, nhật ký, soạn dự thảo | FastAPI, Pydantic 2, SQLModel, Alembic | Cloud Run `legal-agent-api`: 1 vCPU, 4 GiB, CPU luôn cấp, 0–1 máy |
| Agent rà soát | Đồ thị LangGraph, gọi LLM có cấu trúc, kiểm chứng | LangGraph 1.2, Anthropic SDK | Trong tiến trình API |
| Mô hình nhúng | Xếp loại Điều, tìm căn cứ luật, xếp hạng điều khoản mẫu | `AITeamVN/Vietnamese_Embedding` (1.024 chiều) | Trong tiến trình API, đóng sẵn trong image, không gọi ra ngoài |
| Kho luật | Nguyên văn 11 văn bản luật (2.292 đoạn), tình trạng hiệu lực | JSON đóng trong image; tìm kiếm hybrid (vector + BM25) dựng trong bộ nhớ | Trong tiến trình API |
| Cơ sở dữ liệu | Người dùng, phiên, hợp đồng, phiên bản, lần rà soát, đề xuất, quyết định, trình – duyệt, nhật ký, kho điều khoản ưa dùng, ghi chú checklist | PostgreSQL 18 | Cloud SQL `db-f1-micro` |
| Kho file | File gốc và file bản đã duyệt, tên lưu ngẫu nhiên | Cloud Storage | Bucket riêng tư |
| Kho điều khoản mẫu | 56 Điều của 3 hợp đồng mẫu, dùng ở bước đề xuất sửa | Qdrant | Qdrant Cloud, gói miễn phí |
| OCR | Đọc bản scan | Google Document AI | Vùng `us` |

## 3. Luồng chính

### 3.1. Tải lên và đọc hợp đồng

1. Giao diện kiểm đuôi file (`.docx`, `.pdf`) và kích thước (≤ 20 MB) trước khi gửi.
2. API kiểm lại nội dung file (chữ ký, zip bomb), lưu file gốc, đọc thành cấu trúc: các bên (nhận ra
   bên nào là X), phần căn cứ, Điều → khoản → điểm, phụ lục, khối ký tên.
3. PDF không có lớp chữ được coi là bản scan: API trả trạng thái "cần đồng ý". Chỉ khi người dùng
   đồng ý, API ghi nhận ai đồng ý, bao nhiêu trang, rồi mới gửi Document AI (tối đa 60 trang).
4. Kết quả đọc lưu vào `contract_versions`. Bản scan có từ 30% số dòng OCR không chắc chắn thì kèm
   cảnh báo "Bản scan có vẻ mờ".

Độ chính xác (35 hợp đồng thử, 578 Điều): `.docx` 100%; PDF có chữ 100% Điều đúng nguyên văn; bản scan
rõ 96,9%; bản scan mờ 20,4% Điều đúng nguyên văn nhưng 93,9% đúng số và tên Điều. Chi tiết:
[contract-reader.md](contract-reader.md), [upload.md](upload.md).

### 3.2. Rà soát

Người dùng bấm "Rà soát hợp đồng". API chạy đồ thị **ngay trong request** và đẩy tiến độ từng bước về
trình duyệt bằng Server-Sent Events. Kết quả lưu vào `review_runs` và `findings`.

```mermaid
flowchart LR
    plan["plan"] --> prepare["prepare"] --> digest["digest · LLM"] --> assign["assign"]
    assign --> ask["ask · LLM"] --> verify["verify"]
    verify -->|"còn câu bỏ sót,<br/>trích sai, lỗi gọi"| again["ask_again · LLM<br/>→ verify_again"]
    verify --> explore["explore · LLM"]
    again --> explore --> propose["propose · LLM"] --> finalize["finalize"]
```

| Bước | Việc | LLM |
|---|---|---|
| `plan` | Nhận loại hợp đồng và vai trò của X; xếp loại từng Điều và từng khoản (từ khóa + mô hình nhúng); tìm điều khoản bắt buộc bị thiếu (22 item); kiểm văn bản hết hiệu lực ở phần căn cứ | Không |
| `prepare` | Ẩn danh hóa (tên các bên, họ tên, mã số, tài khoản, CCCD, email, điện thoại); chia hợp đồng thành phần cần hỏi; tìm câu cài lệnh cho AI; khi rà soát bản sửa, xác định phần nào giữ nguyên để dùng lại kết quả | Không |
| `digest` | Tóm tắt hợp đồng: các bên, đối tượng, giá trị, thời hạn, định nghĩa. Bản tóm tắt đi kèm mọi câu hỏi sau | Có |
| `assign` | Chọn item checklist áp dụng cho từng phần theo loại điều khoản | Không |
| `ask` | Hỏi theo từng phần: 50 item đọc hiểu (LLM kết luận kèm trích dẫn) và 16 item so ngưỡng (LLM chỉ trích con số kèm đơn vị) | Có |
| `verify` | Kiểm trích dẫn khớp nguyên văn; so ngưỡng bằng Python; phân loại "rủi ro" / "cần xem xét" | Không |
| `ask_again`, `verify_again` | Hỏi lại **một lần** các câu bị bỏ, trích sai hoặc lỗi gọi | Có |
| `explore` | Rủi ro ngoài checklist: LLM nêu vấn đề kèm câu hỏi pháp lý, code tìm 8 điều luật bằng câu hỏi đó, LLM chỉ giữ vấn đề có căn cứ trong số đã tìm | Có |
| `propose` | Đoạn sửa riêng cho hợp đồng, dựa trên điều khoản mẫu (Qdrant) và điều khoản ưa dùng đã duyệt; theo quy ước cách gọi các bên và đánh số của chính hợp đồng | Có |
| `finalize` | Xếp đề xuất: trái luật trước, rồi theo mức độ, rồi theo thứ tự trong hợp đồng; tổng hợp token và chi phí | Không |

Kiểm chứng sau LLM (đề xuất không qua thì bị loại, không hiển thị):

- Trích dẫn từ hợp đồng phải có trong đúng Điều đó.
- Căn cứ luật là mã trong kho (`LTM2005#D301`); nguyên văn lấy từ kho, không lấy từ LLM.
- Con số trong đoạn sửa phải có nguồn: hợp đồng, điều khoản mẫu, điều khoản ưa dùng hoặc ghi chú áp
  dụng.
- Đoạn sửa làm theo câu cài lệnh trong hợp đồng, hoặc gọi các bên bằng tên hợp đồng không dùng, bị loại.

Cách chấm và số đo: [review.md](review.md). Ngoài checklist: [open-issues.md](open-issues.md). Câu
cài lệnh: [prompt-injection.md](prompt-injection.md). SSE, lưu kết quả: [review-api.md](review-api.md).

### 3.3. Quyết định, trình và duyệt

```mermaid
stateDiagram-v2
    state "Chưa trình" as ChuaTrinh
    state "Đã trình" as DaTrinh
    state "Trả lại" as TraLai
    state "Đã duyệt" as DaDuyet
    [*] --> ChuaTrinh: tải lên
    ChuaTrinh --> DaTrinh: chuyên viên trình<br/>(mọi đề xuất đã có quyết định)
    DaTrinh --> TraLai: trưởng phòng trả lại<br/>(bắt buộc nhận xét)
    TraLai --> DaTrinh: chuyên viên trình lại
    DaTrinh --> DaDuyet: trưởng phòng duyệt
    DaDuyet --> [*]: sinh phiên bản mới<br/>chỉ gồm thay đổi đã chấp nhận
```

- Chuyên viên phụ trách quyết định từng đề xuất: Chấp nhận, Từ chối (bắt buộc lý do), Sửa rồi chấp
  nhận. Trưởng phòng không quyết định thay (API trả 403).
- Duyệt xong, code áp dụng các thay đổi đã chấp nhận vào hợp đồng, xuất file Word thành phiên bản mới.
  Chỗ không áp dụng tự động được (câu gốc đã đổi) được liệt kê để sửa tay.
- Bảng `decisions`, `approvals`, `audit_log` chỉ thêm: trigger PostgreSQL chặn `UPDATE`, `DELETE`.

Chi tiết: [decisions.md](decisions.md), [approvals.md](approvals.md), [audit.md](audit.md).

### 3.4. Phiên bản và rà soát bản sửa

Đối tác gửi lại bản sửa → chuyên viên tải lên thành phiên bản mới của cùng hợp đồng. Code ghép Điều
của hai phiên bản theo nội dung (đúng cả khi bị đánh số lại), chỉ ra Điều sửa / thêm / bỏ và rủi ro mới
phát sinh / không còn. "Rà soát phần đã đổi" chỉ hỏi lại LLM các phần thay đổi, phần giữ nguyên chép đề
xuất và quyết định của lần trước. Chi tiết: [versions.md](versions.md), [rereview.md](rereview.md).

### 3.5. Soạn dự thảo

Code ghép dự thảo từ mẫu của X: chỉ điền vào ô trống của mẫu theo phiếu thông tin
(`data/knowledge/drafting.yaml`), thông tin chưa có giữ `[●]`, thêm điều khoản ưa dùng đã duyệt. LLM
(không bắt buộc) chỉ chép nguyên văn từ mô tả bằng lời vào phiếu; code kiểm từng giá trị có trong mô
tả. Dự thảo tự rà soát bằng các bước không LLM của đồ thị rồi lưu thành hợp đồng mới. Chi tiết:
[drafting.md](drafting.md).

## 4. Nguyên tắc thiết kế

| Nguyên tắc | Cách làm | Lý do |
|---|---|---|
| LLM đọc hiểu, code quyết định | So ngưỡng, xếp mức độ, kiểm trích dẫn, kiểm con số đều bằng Python | Kết quả kiểm chứng được và lặp lại được; lỗi của LLM không thành kết luận pháp lý |
| Trích dẫn nguyên văn | Đề xuất có đoạn trích không khớp bị loại; căn cứ luật lấy theo mã từ kho | Luật sư tin được đoạn trích mà không phải dò lại |
| Con người trong vòng lặp ở tầng ứng dụng | Trạng thái đề xuất lưu trong PostgreSQL, không dùng `interrupt` của LangGraph | Người duyệt quyết định sau nhiều giờ, qua hai vai trò, cần nhật ký kiểm toán |
| Chia nhỏ kèm tóm tắt | Mỗi lần gọi chỉ gửi một nhóm Điều cùng bản tóm tắt; phần cố định (hướng dẫn, checklist) dùng prompt caching | Hợp đồng dài không vượt ngữ cảnh; chi phí tăng tuyến tính theo số Điều |
| Tối thiểu hóa dữ liệu ra ngoài | Ẩn danh trước khi gửi LLM; mô hình nhúng và kho luật chạy trong API; Qdrant chỉ nhận bộ lọc | Nội dung hợp đồng là dữ liệu mật |
| Chạy trong request, không có hàng đợi | Rà soát chạy trong request SSE; CPU luôn cấp nên request bị cắt vẫn chạy nốt; nhịp tim mỗi phút để phân biệt lần chạy kẹt | Bớt một thành phần hạ tầng (hàng đợi, worker) ở quy mô một phòng pháp chế |
| Đo trước khi tin | Mọi thay đổi prompt hoặc quy tắc được chấm trên bộ có đáp án; bộ để dành không dùng để chỉnh | Tránh chỉnh theo đúng bộ chấm |

## 5. Dữ liệu

| Nơi | Chứa gì | Ai ghi |
|---|---|---|
| PostgreSQL | 11 bảng: `users`, `user_sessions`, `contracts`, `contract_versions`, `review_runs`, `findings`, `decisions`, `approvals`, `audit_log`, `preferred_clauses`, `item_notes`. 13 migration Alembic | API |
| Cloud Storage | File gốc, file bản đã duyệt (`contracts/<uuid>.docx`) | API |
| Qdrant | `template_clauses`: điều khoản mẫu của X kèm vector | Lệnh `legal-agent index templates` |
| Image API | Mô hình nhúng, kho luật đã tách, tri thức trong `data/knowledge/`, 3 hợp đồng mẫu | Lúc build |
| Git (`data/knowledge/`) | Taxonomy 35 loại điều khoản; checklist 90 item (75 đối chiếu luật, 15 chính sách nội bộ giả định); 11 văn bản luật nguồn; 44 văn bản hay viện dẫn ở phần căn cứ; quy ước văn phong; phiếu soạn dự thảo | Người, qua pull request; `legal-agent knowledge validate` kiểm với mẫu |

Lược đồ và ràng buộc: [database.md](database.md). Bố cục thư mục `data/`: [../data/README.md](../data/README.md).

**Bộ nhớ tổ chức** — những gì phòng pháp chế dạy cho công cụ, mọi lần rà soát đọc lúc bắt đầu:

| Phần | Dùng ở đâu | Ai sửa | Lưu ở |
|---|---|---|---|
| Kho điều khoản ưa dùng | Bước `propose` lấy tối đa 2 điều khoản đúng loại; soạn dự thảo thêm vào mẫu | Chuyên viên đề nghị, trưởng phòng duyệt, sửa, gộp, ngừng dùng | PostgreSQL ([preferred-clauses.md](preferred-clauses.md)) |
| Ghi chú áp dụng của checklist | Đi kèm câu hỏi của đúng item ở bước `ask` và `propose` | Trưởng phòng | PostgreSQL ([item-notes.md](item-notes.md)) |
| Quy ước văn phong của X | Đoạn sửa khi hợp đồng không có quy ước riêng; dự thảo | Người quản trị | `style.yaml` ([style.md](style.md)) |
| Mẫu và phiếu soạn dự thảo | Trang "Soạn dự thảo" | Người quản trị | `drafting.yaml` ([drafting.md](drafting.md)) |

Hai phần đầu do người dùng quản lý trên giao diện, có nhật ký. Hai phần sau đi cùng mã nguồn để
`knowledge validate` kiểm với mẫu mỗi lần đổi. Kho điều khoản ưa dùng có câu chữ từ hợp đồng thật nên
chỉ nằm trong PostgreSQL, không lên Qdrant Cloud.

## 6. API

OpenAPI đầy đủ: [`backend/openapi.json`](../backend/openapi.json); Swagger ở `/docs` khi chạy máy chủ.
Mọi endpoint trừ `/health` và nhóm đăng nhập đều cần phiên; có test gọi lần lượt mọi endpoint không
kèm phiên và đòi 401.

| Nhóm | Endpoint chính | Tài liệu |
|---|---|---|
| Đăng nhập | `POST /auth/login` (cookie), `POST /auth/token` (Bearer), `POST /auth/logout`, `GET /auth/me` | [auth.md](auth.md) |
| Hợp đồng | `POST /contracts`, `GET /contracts`, `GET /contracts/{id}`, `GET …/versions/{no}/content`, `GET …/versions/{no}/file`, `POST …/versions/{no}/ocr`, `DELETE /contracts/{id}` | [upload.md](upload.md) |
| Rà soát | `POST …/versions/{no}/reviews` (SSE), `GET …/versions/{no}/reviews`, `GET /reviews/{id}` | [review-api.md](review-api.md) |
| Quyết định | `POST /findings/{id}/decisions`, `GET /findings/{id}/decisions`, `GET /contracts/{id}/decisions` | [decisions.md](decisions.md) |
| Trình – duyệt | `POST /contracts/{id}/approvals`, `GET /contracts/{id}/approvals` | [approvals.md](approvals.md) |
| Phiên bản | `POST /contracts/{id}/versions`, `GET …/versions/{n}/compare?base=` | [versions.md](versions.md) |
| Kho điều khoản | `GET /preferred-clauses`, `POST /decisions/{id}/preferred-clause`, `POST /preferred-clauses/{id}/review`, `…/revise`, `…/merge`, `GET /preferred-clauses/similar`, `GET /clause-types` | [preferred-clauses.md](preferred-clauses.md) |
| Ghi chú checklist | `GET /checklist-feedback`, `GET /item-notes`, `POST /item-notes`, `POST /item-notes/{id}/retire` | [item-notes.md](item-notes.md) |
| Soạn dự thảo | `GET /drafts/forms`, `POST /drafts/intake`, `POST /drafts` | [drafting.md](drafting.md) |
| Nhật ký, quản trị | `GET /contracts/{id}/audit`, `GET /audit`, `GET /users`, `GET /style` | [audit.md](audit.md) |
| Vận hành | `GET /health`, `GET /health/embedding` | [review-api.md](review-api.md) |

**Hợp đồng giữa backend và giao diện.** Kiểu TypeScript của giao diện sinh từ OpenAPI, không viết tay:

```
model Pydantic ──legal-agent openapi──► backend/openapi.json (commit)
                                           │ npm run gen:api (openapi-typescript)
                                           ▼
                        frontend/src/lib/api/schema.d.ts ──► client có kiểu (openapi-fetch)
```

Quên một bước thì bị bắt: `pytest` (`test_openapi_file_is_up_to_date`) khi `openapi.json` cũ so với
code; `npm run check:api` khi `schema.d.ts` cũ so với `openapi.json`; `npm run typecheck` khi giao
diện dùng trường đã đổi. Nhãn tiếng Việt cho mọi giá trị trạng thái nằm ở `src/lib/api/labels.ts`;
thiếu nhãn cho một giá trị mới là lỗi biên dịch.

## 7. Triển khai và vận hành

| Hạng mục | Thiết lập | Ghi chú |
|---|---|---|
| Vùng | `asia-southeast1` (Singapore); Document AI ở `us` | |
| Build | Cloud Build, image theo commit (`api:<commit>`, `web:<commit>`) trong Artifact Registry | API ~6,5 phút, giao diện ~1,5 phút |
| Migration | Cloud Run Job `legal-agent-migrate` chạy `alembic upgrade head` bằng chính image API | Chạy trước khi deploy API |
| Khởi động nguội | API trả lời đăng nhập sau ~2 giây; nạp mô hình nhúng ở luồng nền, sẵn sàng rà soát sau ~40–50 giây | `GET /health` báo `reviews_ready` |
| Bộ nhớ | RAM đỉnh ~2,3 GB trên 4 GiB (mô hình nhúng chiếm phần lớn) | |
| Timeout | 900 giây cho kết nối; lần rà soát chạy tiếp sau khi bị cắt. Lần chạy bị coi là kẹt khi mất nhịp tim 5 phút hoặc chạy quá 60 phút | Hợp đồng 39 trang ước lượng 6–9 phút |
| Co giãn | API tối đa 1 máy, giao diện tối đa 2 máy, cả hai tự tắt khi không dùng | Bộ đếm giới hạn tần suất nằm trong bộ nhớ của máy API |
| Kiểm tra sau deploy | `legal-agent demo smoke`: 9 bước, không gọi LLM | |
| Khóa bí mật | 4 secret trong Secret Manager; mỗi service account chỉ đọc đúng secret của mình | [security.md](security.md) |

Hướng dẫn từng bước, lịch sử deploy: [deploy.md](deploy.md).

## 8. Hiệu năng và chi phí

Số đo với Claude Haiku 5.5, effort `medium`.

| Trường hợp | Lần gọi LLM | Thời gian | Chi phí LLM |
|---|---|---|---|
| Bộ để dành: 11 hợp đồng thử, trung bình | — | ~69 giây (máy phát triển) | 0,021 US$ |
| HD-MB-03: 19 Điều, 1 phụ lục | 27 | 75 giây (máy phát triển) | 0,024 US$ |
| HD-DV-01: 23 Điều, qua API | 32 | 87 giây (máy phát triển) | 0,029 US$ |
| Rà soát qua giao diện trên Cloud Run | — | 150–165 giây | 0,027 US$ |
| Hợp đồng 39 trang: 31 Điều, 8 phụ lục | 45 (đếm bằng LLM giả) | ước lượng 6–9 phút trên Cloud Run | ước lượng 0,05–0,08 US$ |
| OCR bản scan (Document AI) | — | ~1 giây/trang | 1,5 US$ / 1.000 trang (giá niêm yết) |

Mục tiêu chi phí của dự án là ≤ 0,30 US$ mỗi hợp đồng; thực tế thấp hơn khoảng 10 lần. Rà soát bản
sửa chỉ gọi LLM cho phần đã đổi (chưa đo chi phí bằng LLM thật). Bước chậm nhất
trên Cloud Run là `plan` (nhúng từng đoạn trên 1 vCPU, chậm 6–9 lần so với máy phát triển); tăng lên
2 vCPU là cách rút ngắn đơn giản nhất. Hạ tầng tự tắt khi không dùng; khoản chạy liên tục duy nhất là
Cloud SQL `db-f1-micro`.

## 9. Giới hạn và hướng mở rộng

| Giới hạn hiện tại | Ảnh hưởng | Khi cần mở rộng |
|---|---|---|
| API chạy một máy; bộ đếm giới hạn tần suất và mô hình nhúng nằm trong bộ nhớ | Đủ cho một phòng pháp chế; không chịu được nhiều lần rà soát đồng thời | Chuyển bộ đếm sang Redis hoặc PostgreSQL; tách rà soát thành worker có hàng đợi |
| Rà soát chạy trong request | Cần CPU luôn cấp (tính tiền khi máy còn bật) | Cloud Run Jobs hoặc Cloud Tasks khi có nhiều người dùng |
| Nội dung điều khoản (đã ẩn danh) tới Anthropic ở Mỹ; bản scan tới Document AI ở Mỹ, chưa ẩn danh | Cần đánh giá chuyển dữ liệu ra nước ngoài trước khi dùng thật | Thỏa thuận không lưu dữ liệu, hoặc mô hình chạy nội bộ (lớp gọi LLM đã tách riêng ở `llm/`) |
| API công khai trên Internet (vẫn phải đăng nhập) | Bề mặt tấn công lớn hơn cần thiết | Chỉ nhận request có xác thực IAM từ service account của giao diện |
| Tri thức (checklist, mẫu, quy ước) sửa qua mã nguồn | Phòng pháp chế cần kỹ sư để đổi checklist | Màn hình quản trị checklist kèm bộ kiểm `knowledge validate` |

Giới hạn về chất lượng rà soát: [review.md](review.md#giới-hạn-đã-biết). Về bảo mật:
[security.md](security.md#rủi-ro-còn-lại-và-việc-chưa-làm).

## 10. Bản đồ mã nguồn

```
backend/src/legal_agent/
├── api/              FastAPI: một module mỗi nhóm endpoint; security.py (header, log lỗi), ratelimit.py
├── review/           Agent: graph.py (đồ thị), agent.py (gọi LLM), profile.py, classify.py (Plan),
│                     checks.py, rules.py (so ngưỡng), open_issues.py, injection.py, style.py,
│                     incremental.py (rà soát bản sửa), apply.py (áp dụng thay đổi), runs.py, evaluation.py
├── contract_reader/  đọc .docx / PDF / OCR thành cấu trúc; evaluation.py chấm bộ đọc
├── retrieval/        mô hình nhúng, Qdrant, tìm kiếm hybrid
├── legal_corpus/     crawl Công báo và vbpl.vn, tách cấu trúc văn bản luật, trích nguyên văn
├── llm/              client Claude có cấu trúc, prompt caching, ẩn danh hóa (redact.py)
├── drafting/         soạn dự thảo từ mẫu
├── db/               model SQLModel
├── knowledge/        nạp và kiểm tri thức trong data/knowledge
└── auth.py · uploads.py · storage.py · deletion.py · compare.py · docx_writer.py · cli*.py
backend/migrations/   Alembic (13 migration)
backend/tests/        pytest (698 test); e2e_server.py: API thật + LLM giả cho Playwright
frontend/src/
├── app/(app)/        các trang sau đăng nhập; app/api/[...path] chuyển tiếp tới API
├── components/       component dùng chung; components/ui là shadcn/ui
└── lib/              logic thuần có test (97 test), client API sinh từ OpenAPI
frontend/e2e/         Playwright (19 test đầu-cuối)
```

**Công cụ dòng lệnh** (`legal-agent --help`):

| Lệnh | Việc |
|---|---|
| `knowledge validate` | Kiểm taxonomy, checklist, danh mục luật, quy ước văn phong, phiếu dự thảo khớp nhau và khớp mẫu |
| `corpus crawl` · `corpus cite LTM2005#D301` | Xây kho luật; xem nguyên văn một căn cứ |
| `index templates` · `index build` · `index eval` | Nạp Qdrant; đo chất lượng tìm căn cứ |
| `contracts render` · `contracts read <file>` · `contracts eval-read` | Sinh `.docx` từ YAML; đọc thử; chấm bộ đọc |
| `review run <file> [--llm]` · `review eval [--llm]` · `review eval-real` | Rà soát một file; chấm trên bộ có đáp án |
| `drafts check` | Soạn thử dự thảo mỗi loại, tự rà soát, so với mẫu |
| `users create` · `users set-password` · `users unlock` · `users seed-demo` | Quản lý tài khoản |
| `demo seed` · `demo smoke` | Dữ liệu demo; kiểm tra nhanh sau deploy |
| `openapi [--check]` | Xuất hoặc kiểm `backend/openapi.json` |
