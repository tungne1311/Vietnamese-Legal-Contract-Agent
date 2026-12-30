# Tài liệu — Legal Contract Agent

Tổng quan, kết quả đo và cài đặt: [README](../README.md) ở thư mục gốc.

## Đọc gì trước

| Bạn là | Đọc |
|---|---|
| Người dùng: chuyên viên, trưởng phòng pháp chế | [Hướng dẫn sử dụng](user-guide.md) |
| Người đánh giá kết quả | [Kiến trúc](architecture.md) → [Rà soát: cách chấm, số đo, giới hạn](review.md) → [Hợp đồng thử](contracts.md) → [Tìm căn cứ luật](retrieval.md) |
| Kỹ sư backend | [Kiến trúc](architecture.md) → [Cơ sở dữ liệu](database.md) → [Đăng nhập](auth.md) → [Rà soát qua API](review-api.md) |
| Kỹ sư giao diện | [Kiến trúc](architecture.md#6-api) → [Giao diện web](frontend.md) |
| Vận hành | [Triển khai](deploy.md) → [Bảo mật](security.md) |
| Pháp chế, CNTT hỏi về dữ liệu | [Bảo mật: dữ liệu nào rời hệ thống, đi đâu](security.md) |

## Tổng quan

| Tài liệu | Nội dung |
|---|---|
| [architecture.md](architecture.md) | Thành phần, luồng chính, đồ thị rà soát, dữ liệu, API, triển khai, hiệu năng và chi phí, giới hạn, bản đồ mã nguồn |
| [security.md](security.md) | Mô hình mối đe dọa; dữ liệu nào rời hệ thống; xác thực, mã hóa, log, giới hạn tần suất, CSRF, khóa bí mật, xóa theo yêu cầu; rủi ro còn lại |
| [user-guide.md](user-guide.md) | Cách dùng cho chuyên viên và trưởng phòng; xử lý sự cố; giới hạn cần biết |
| [deploy.md](deploy.md) | Triển khai trên Google Cloud: tài nguyên, quyền, build, deploy, số đo, lịch sử deploy |

## Sản phẩm và kế hoạch

| Tài liệu | Nội dung |
|---|---|
| [project-brief.md](project-brief.md) | Vấn đề, giải pháp, mục tiêu đo được, phạm vi |
| [prd.md](prd.md) | Vai trò, luồng sử dụng, yêu cầu chức năng và phi chức năng, chỉ số thành công |
| [sprint-plan.md](sprint-plan.md) | 7 sprint, quyết định kỹ thuật và lý do, tiến độ từng việc, rủi ro |

## Dữ liệu và tri thức

| Tài liệu | Nội dung |
|---|---|
| [data-sources.md](data-sources.md) | Nguồn văn bản pháp luật (Công báo, vbpl.vn), cách crawl, giới hạn |
| [contracts.md](contracts.md) | Hợp đồng mẫu của X, hợp đồng thử có nhãn, hợp đồng dài; định dạng YAML, quy ước chấm |
| [human-review.md](human-review.md) | Quy trình người duyệt nhãn hợp đồng thật |
| [../data/README.md](../data/README.md) | Bố cục thư mục `data/`: phần nào trong git, phần nào sinh ra |

## Lõi AI

| Tài liệu | Nội dung |
|---|---|
| [contract-reader.md](contract-reader.md) | Đọc `.docx`, PDF, bản scan thành cấu trúc; hợp đồng dài, scan mờ; số đo |
| [review.md](review.md) | Agent rà soát: Plan, xếp loại Điều, rủi ro "thiếu", các bước có LLM, cách chấm, số đo, giới hạn |
| [retrieval.md](retrieval.md) | Tìm căn cứ luật: mô hình nhúng, tìm kiếm hybrid, đánh giá |
| [templates.md](templates.md) | Kho điều khoản mẫu của X trong Qdrant |
| [open-issues.md](open-issues.md) | Rủi ro ngoài checklist: câu hỏi pháp lý → tìm luật → chỉ giữ vấn đề có căn cứ |
| [illegal.md](illegal.md) | Cảnh báo trái luật: 25 item, hai mức, nguyên văn điều luật bị vi phạm |
| [legal-bases.md](legal-bases.md) | Văn bản hết hiệu lực ở phần "Căn cứ" và văn bản thay thế |
| [prompt-injection.md](prompt-injection.md) | Hợp đồng cài câu ra lệnh cho AI: ba lớp chặn, cách thử, số đo |
| [style.md](style.md) | Quy ước văn phong: của chính hợp đồng và của X |
| [preferred-clauses.md](preferred-clauses.md) | Kho điều khoản ưa dùng: đề nghị, duyệt, sửa, gộp; vì sao chỉ lưu trong PostgreSQL |
| [item-notes.md](item-notes.md) | Ghi chú áp dụng của checklist, học từ lý do từ chối |
| [drafting.md](drafting.md) | Soạn dự thảo từ mẫu của X, soạn tiếp từ phiếu |

## Backend và giao diện

| Tài liệu | Nội dung |
|---|---|
| [database.md](database.md) | Lược đồ PostgreSQL, ràng buộc nghiệp vụ, bảng chỉ thêm, migration |
| [auth.md](auth.md) | Hai vai trò, mật khẩu, phiên lưu ở server, khóa tạm, kiểm quyền |
| [upload.md](upload.md) | Tải lên, kiểm file, lưu file gốc, đồng ý trước khi OCR |
| [review-api.md](review-api.md) | Rà soát qua API: Server-Sent Events, lưu kết quả, nhịp tim, nạp mô hình ở luồng nền |
| [decisions.md](decisions.md) | Chấp nhận / Từ chối / Sửa: ai, lúc nào; lịch sử chỉ thêm |
| [approvals.md](approvals.md) | Trình – duyệt – trả lại, bản đã duyệt xuất Word |
| [versions.md](versions.md) | Phiên bản, so sánh hai phiên bản, rủi ro mới / không còn |
| [rereview.md](rereview.md) | Rà soát bản sửa: chỉ hỏi lại phần đã đổi |
| [audit.md](audit.md) | Nhật ký: ghi gì, ba lớp chặn sửa / xóa |
| [frontend.md](frontend.md) | Next.js: cấu trúc, kiểu sinh từ OpenAPI, phân quyền ở giao diện, từng màn hình, test đầu-cuối |

## Quy ước viết tài liệu

- Tiếng Việt, câu ngắn, có ví dụ cụ thể. Số đo ghi kèm ngày đo và cách đo.
- Mỗi quyết định thiết kế ghi lý do; quyết định đổi thì ghi ngày đổi.
- Số liệu ở README và `architecture.md` lấy từ các tài liệu đo ở đây: đổi số đo thì sửa cả hai nơi.
