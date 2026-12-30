# Tài liệu — Legal Contract Agent

Mục lục tài liệu của dự án. Tổng quan và hướng dẫn cài đặt: [README](../README.md) ở thư mục gốc.

## Đọc gì trước

| Bạn là | Đọc |
|---|---|
| Người mới tìm hiểu dự án | [Project Brief](project-brief.md) → [PRD](prd.md) → [Kế hoạch sprint](sprint-plan.md) |
| Người chấm / đánh giá kết quả | [Rà soát hợp đồng](review.md) (cách chấm, số đo, giới hạn) → [Hợp đồng mẫu và hợp đồng thử](contracts.md) → [Tìm căn cứ luật](retrieval.md) |
| Lập trình viên backend | [Cơ sở dữ liệu](database.md) → [Đăng nhập](auth.md) → [Upload](upload.md) → [Rà soát qua API](review-api.md) → [Quyết định](decisions.md) |
| Lập trình viên giao diện | [Giao diện web](frontend.md) → [Kiểu TypeScript sinh từ API](api-client.md) → [Rà soát qua API](review-api.md#sự-kiện-sse) → [Quyết định](decisions.md) |
| Người vận hành | [Triển khai](deploy.md) → [Bảo mật](security.md) → [Rà soát qua API](review-api.md#việc-cho-27-triển-khai) |
| Pháp chế / CNTT hỏi về dữ liệu | [Bảo mật: dữ liệu nào rời hệ thống, đi đâu](security.md) |

## Sản phẩm và kế hoạch

| Tài liệu | Nội dung |
|---|---|
| [project-brief.md](project-brief.md) | Vấn đề, giải pháp, mục tiêu đo được, phạm vi MVP và nâng cao |
| [prd.md](prd.md) | Yêu cầu sản phẩm: vai trò, luồng chính, yêu cầu chức năng và phi chức năng, chỉ số thành công |
| [sprint-plan.md](sprint-plan.md) | 7 sprint, quyết định kỹ thuật, kiến trúc đích, tiến độ từng việc, rủi ro |

## Dữ liệu và tri thức

| Tài liệu | Nội dung |
|---|---|
| [data-sources.md](data-sources.md) | Nguồn văn bản pháp luật (Công báo, vbpl.vn), cách crawl lịch sự, giới hạn |
| [contracts.md](contracts.md) | Hợp đồng mẫu của X, 32 hợp đồng thử có nhãn: định dạng YAML, quy ước chấm điểm |
| [human-review.md](human-review.md) | Việc cần người duyệt: nhãn của 11 hợp đồng thật |
| [../data/README.md](../data/README.md) | Bố cục thư mục `data/`: phần nào trong git, phần nào sinh ra |

## Lõi AI

| Tài liệu | Nội dung |
|---|---|
| [contract-reader.md](contract-reader.md) | Đọc `.docx`, PDF, bản scan (Document AI) thành các bên → Điều → khoản; số đo trên 578 Điều |
| [review.md](review.md) | Agent rà soát: Plan, xếp loại Điều, rủi ro "thiếu", Agent có LLM, cách chấm, số đo, đề xuất sửa, LangGraph, giới hạn |
| [retrieval.md](retrieval.md) | Tìm căn cứ luật: mô hình embedding, Qdrant hybrid, đánh giá recall / hit / MRR |
| [open-issues.md](open-issues.md) | Rủi ro ngoài checklist: LLM nêu vấn đề kèm câu hỏi pháp lý, tìm luật bằng câu hỏi đó, chỉ giữ vấn đề có căn cứ; số đo |
| [templates.md](templates.md) | Kho điều khoản mẫu của X trong Qdrant, dùng ở bước đề xuất sửa |
| [preferred-clauses.md](preferred-clauses.md) | Kho điều khoản ưa dùng: chuyên viên đề nghị câu đã sửa (bỏ thông tin riêng), trưởng phòng duyệt, bước đề xuất sửa dùng lại; tìm, sửa thành bản sửa, gộp điều khoản gần giống; vì sao chỉ lưu trong PostgreSQL |
| [item-notes.md](item-notes.md) | Học từ quyết định: trưởng phòng đọc lý do từ chối gom theo item, viết ghi chú áp dụng đi kèm câu hỏi; tỷ lệ chấp nhận trước / sau; vì sao không để LLM tóm tắt |
| [style.md](style.md) | Quy ước văn phong: code đọc cách gọi các bên, đánh số khoản từ chính hợp đồng; quy ước của X (`style.yaml`) kiểm với mẫu; đổi tên các bên của mẫu, loại tên lạ, chia dòng điều khoản chèn; số đo |
| [drafting.md](drafting.md) | Soạn dự thảo từ mẫu của X: phiếu thông tin (`drafting.yaml`) chỉ điền ô trống, đọc giá trị (tiền bằng chữ, ngày…), thêm điều khoản ưa dùng, LLM chỉ chép từ mô tả, tự rà soát, hỏi lại thông tin thiếu; soạn tiếp từ phiếu thành phiên bản mới; số đo |
| [memory.md](memory.md) | Bộ nhớ tổ chức (việc 6.5): một trang cho kho điều khoản ưa dùng, ghi chú checklist, quy ước văn phong, mẫu soạn dự thảo; cái nào sửa ở đâu, cái nào chỉ đọc và vì sao |
| [prompt-injection.md](prompt-injection.md) | Hợp đồng cài câu ra lệnh cho AI: ba lớp chặn, bộ phát hiện, cách thử và số đo trước / sau |

## Backend và API

| Tài liệu | Nội dung |
|---|---|
| [database.md](database.md) | Lược đồ PostgreSQL, ràng buộc nghiệp vụ, bảng chỉ-thêm, xóa dữ liệu theo yêu cầu, migration |
| [auth.md](auth.md) | Hai vai trò, mật khẩu argon2id, phiên lưu ở server, khóa tạm, kiểm quyền mọi endpoint |
| [upload.md](upload.md) | Upload hợp đồng, kiểm tra file, lưu file gốc, bản scan cần đồng ý trước khi OCR |
| [review-api.md](review-api.md) | Rà soát qua API: Server-Sent Events, lưu kết quả, nạp mô hình ở luồng nền |
| [decisions.md](decisions.md) | Chấp nhận / Từ chối / Sửa: ai được quyết định, lúc nào; lịch sử chỉ thêm |
| [approvals.md](approvals.md) | Trình – duyệt – trả lại, hàng chờ của trưởng phòng, bản đã duyệt xuất file Word |
| [versions.md](versions.md) | Phiên bản mới của cùng hợp đồng, so sánh hai phiên bản (ghép Điều kể cả khi đánh số lại), rủi ro mới / không còn |
| [rereview.md](rereview.md) | Rà soát bản sửa: chỉ hỏi lại phần đã đổi, phần không đổi giữ đề xuất và quyết định; khi nào rà soát toàn bộ; số đo |
| [legal-bases.md](legal-bases.md) | Văn bản hết hiệu lực ở phần "Căn cứ": danh mục + tình trạng vbpl.vn + câu bãi bỏ trong kho luật, đề xuất thay bằng văn bản đang áp dụng; số đo |
| [illegal.md](illegal.md) | Cảnh báo trái luật: 25 item `trai_luat`, hai mức "Trái luật" / "Có thể trái luật", nguyên văn điều luật, cảnh báo khi bị từ chối; số đo |
| [audit.md](audit.md) | Nhật ký: ghi những gì, ba lớp chặn sửa / xóa, API và màn hình xem |
| [security.md](security.md) | Bảo mật: dữ liệu nào rời hệ thống và đi đâu, mã hóa, log, giới hạn tần suất, CORS, khóa bí mật, xóa theo yêu cầu; prompt injection ở [prompt-injection.md](prompt-injection.md) |
| [api-client.md](api-client.md) | Kiểu TypeScript sinh từ OpenAPI cho giao diện; cách cập nhật khi đổi API |

## Giao diện

| Tài liệu | Nội dung |
|---|---|
| [frontend.md](frontend.md) | Next.js + shadcn/ui: chạy trên máy, cấu trúc, đăng nhập và phân quyền ở giao diện, màu và chữ, cách kiểm tra |

## Vận hành

| Tài liệu | Nội dung |
|---|---|
| [deploy.md](deploy.md) | Triển khai backend trên Google Cloud Run: build, deploy, số đo RAM và khởi động |

## Quy ước viết tài liệu

- Tiếng Việt, câu ngắn, có ví dụ cụ thể; số đo ghi kèm ngày đo và cách đo.
- Mỗi quyết định thiết kế ghi lý do; quyết định đổi thì ghi ngày đổi, không xóa lịch sử.
- Số liệu trong README và PRD lấy từ các tài liệu đo ở đây — đổi số đo thì sửa cả hai nơi.
