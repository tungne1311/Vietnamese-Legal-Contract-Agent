# Project Brief — Legal Contract Agent

| | |
|---|---|
| Tên dự án | Legal Contract Agent: trợ lý AI soạn thảo và rà soát rủi ro hợp đồng |
| Đơn vị sử dụng (giả định) | Phòng Pháp chế, Tập đoàn X |
| Phiên bản tài liệu | 1.2 — 30/12/2026 |
| Tài liệu liên quan | [PRD](prd.md) · [Kế hoạch sprint](sprint-plan.md) · [Kiến trúc](architecture.md) |

## 1. Vấn đề

Phòng Pháp chế của một tập đoàn phải rà soát nhiều hợp đồng mua bán, dịch vụ và lao động mỗi tuần.
Việc này đang làm thủ công:

- **Chậm.** Mỗi hợp đồng phải đọc từng điều khoản và đối chiếu với luật, với chính sách nội bộ.
- **Không đều tay.** Chất lượng phụ thuộc vào kinh nghiệm của từng chuyên viên; điều khoản bất lợi
  nằm lẫn trong hợp đồng dài dễ bị bỏ sót.
- **Không tích lũy.** Cách sửa đã được trưởng phòng duyệt ở hợp đồng trước không được dùng lại.

## 2. Giải pháp

Một ứng dụng web cho hai vai trò: **chuyên viên pháp chế** và **trưởng phòng**. Chuyên viên tải hợp
đồng lên; AI Agent đọc, đối chiếu với một danh sách 88 câu hỏi rủi ro, rồi liệt kê từng rủi ro kèm:

- đoạn trích **nguyên văn** từ hợp đồng,
- mức độ (cao, trung bình, thấp),
- căn cứ pháp lý (nguyên văn điều luật lấy từ kho văn bản),
- đoạn sửa đề xuất.

Chuyên viên bấm **Chấp nhận** hoặc **Từ chối** từng đề xuất; trưởng phòng duyệt lần cuối. AI chỉ đề
xuất, con người quyết định.

## 3. Mục tiêu

| # | Mục tiêu | Đo bằng |
|---|---|---|
| 1 | Tìm ra phần lớn rủi ro mà một luật sư sẽ nêu | Tỷ lệ rủi ro tìm đúng trên bộ hợp đồng có đáp án: từ 85% với rủi ro mức cao |
| 2 | Ít báo động giả, để người dùng tin kết quả | Trong các lần báo, ít nhất 80% đúng; dính không quá 20% số "bẫy" |
| 3 | Mọi kết luận kiểm chứng được | 100% đề xuất hiển thị có trích dẫn khớp nguyên văn hợp đồng |
| 4 | Chi phí vận hành thấp | Không quá 0,30 USD tiền gọi mô hình cho mỗi hợp đồng |
| 5 | Con người luôn kiểm soát | Không thay đổi nào vào văn bản nếu chưa có người bấm Chấp nhận |

Các ngưỡng trên là mục tiêu đề xuất, sẽ chỉnh lại theo số đo.

## 4. Phạm vi

**Bản MVP (hạn 13/12/2026):**

1. Đăng nhập với hai vai trò.
2. Tải hợp đồng lên (Word, PDF, bản scan).
3. AI quét và liệt kê rủi ro, mức độ, phương án sửa.
4. Chấp nhận hoặc Từ chối từng đề xuất; trưởng phòng duyệt.

**Bản nâng cao (hạn 27/12/2026):** tự nhận loại hợp đồng và lập kế hoạch rà soát; bộ nhớ của tổ
chức (điều khoản ưa dùng, bài học từ các lần Từ chối); soạn dự thảo từ yêu cầu bằng lời; so sánh
phiên bản và cảnh báo điều khoản trái luật.

**Ngoài phạm vi:** loại hợp đồng khác ba loại trên; hợp đồng tiếng nước ngoài; ký điện tử; thay thế
ý kiến của luật sư; tracked-changes gốc của Word (chỉ hiển thị so sánh trên web và xuất bản đã sửa).

## 5. Ràng buộc bắt buộc

| Ràng buộc | Cách đáp ứng |
|---|---|
| Con người duyệt (human-in-the-loop) | Mỗi đề xuất có trạng thái riêng; chỉ áp dụng khi có bản ghi Chấp nhận; có nhật ký ai quyết định gì |
| Trích dẫn nguyên văn | Đề xuất nào có đoạn trích không tìm thấy trong hợp đồng thì bị loại; điều luật lấy từ kho, mô hình không tự viết |
| Hợp đồng dài | Tách theo Điều, kèm bản tóm tắt chung; mỗi Điều chỉ hỏi câu hỏi liên quan |
| Bảo mật | Ẩn tên các bên, mã số, tài khoản, họ tên trước khi gửi cho mô hình; không ghi nội dung hợp đồng vào log; phân quyền theo vai trò |

## 6. Công nghệ

Claude Haiku 5.5 (Anthropic) điều phối bằng LangGraph · Qdrant (kho luật, kho điều khoản mẫu) · Google Document
AI (đọc bản scan) · FastAPI + PostgreSQL · Next.js · triển khai trên Google Cloud
(Cloud Run cho giao diện và API, Cloud SQL, Cloud Storage).

## 7. Hiện trạng (30/12/2026)

Xong Sprint 1–6 và việc 7.3 trong 7 sprint. Toàn bộ phạm vi MVP và nâng cao chạy trên Google Cloud.

| Phần | Trạng thái |
|---|---|
| Rà soát 90 câu hỏi, đề xuất sửa kèm trích dẫn và căn cứ | Xong. Bộ để dành: tìm đúng 92% rủi ro, 88,5% lần báo là đúng, 0 bẫy, ~0,02 US$ mỗi hợp đồng. Rủi ro mức cao 79%, **chưa đạt** mục tiêu 85% |
| Đăng nhập hai vai trò, tải lên, Chấp nhận / Từ chối, trình – duyệt, xuất Word | Xong |
| So sánh phiên bản, rà soát bản sửa, cảnh báo trái luật | Xong |
| Bộ nhớ tổ chức, soạn dự thảo từ mẫu | Xong; phần có LLM chưa đo bằng LLM thật |
| Hợp đồng dài trên 30 trang, bản scan mờ | Xong (việc 7.3) |
| Đánh giá cuối, báo cáo chi phí, demo | Còn lại (việc 7.1, 7.2, 7.5) |

Trên 11 hợp đồng thật: tìm đúng 51% rủi ro; 69% nếu bỏ hai "hợp đồng kinh tế" thuộc loại chưa hỗ trợ.

## 8. Mốc chính

| Mốc | Ngày |
|---|---|
| AI rà soát đủ 88 câu hỏi, có số đo | 22/11/2026 |
| Chạy trọn luồng qua API, thử triển khai | 29/11/2026 |
| **MVP triển khai** | **13/12/2026** (thực tế 09/12) |
| Đủ tính năng nâng cao | 27/12/2026 (thực tế 30/12) |
| Nộp báo cáo, demo | 03/01/2027 |

## 9. Rủi ro lớn nhất

1. **Kết quả đẹp trên hợp đồng thử nhưng kém trên hợp đồng thật.** Đã thấy ở số đo đầu tiên. Cách
   xử lý: giữ bộ hợp đồng thật làm thước đo riêng, mỗi lần sửa đều đo lại.
2. **Câu hỏi về bảo mật:** nội dung điều khoản vẫn được gửi cho nhà cung cấp mô hình. Ẩn danh hóa chỉ
   giảm rủi ro; dùng thật cần thỏa thuận không lưu dữ liệu hoặc mô hình chạy nội bộ.
3. **Một người làm, lịch dày.** Sprint 1–4 không cắt được; phần nâng cao có thứ tự cắt sẵn trong kế
   hoạch sprint.

## 10. Giả định

- Hạn nộp đầu tháng 1/2027; một người làm toàn thời gian.
- Tập đoàn X, chính sách nội bộ và hợp đồng thử là dữ liệu giả định cho đồ án.
- Kết quả của hệ thống là tư vấn, không phải ý kiến pháp lý.
