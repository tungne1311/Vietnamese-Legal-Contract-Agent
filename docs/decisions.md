# Quyết định của luật sư

Việc 2.5 (Sprint 2, 25/11/2026). Mã nguồn:
[review/decisions.py](../backend/src/legal_agent/review/decisions.py) (quy tắc, ghi quyết định),
[api/decisions.py](../backend/src/legal_agent/api/decisions.py) (endpoint).
Bảng `decisions`: [database.md](database.md).

## Ba lựa chọn

| Hành động | Mã | Bắt buộc | Ví dụ |
|---|---|---|---|
| Chấp nhận | `chap_nhan` | — (`reason` tùy chọn, làm ghi chú) | Đồng ý đây là rủi ro, dùng đoạn sửa hệ thống đề xuất |
| Từ chối | `tu_choi` | `reason` | "Đã thương lượng với đối tác, chấp nhận điều khoản này" |
| Sửa rồi chấp nhận | `sua_chap_nhan` | `edited_text`: câu / điều khoản luật sư sửa lại | Đề xuất "phạt 8%" → luật sư sửa thành "phạt 8% giá trị phần nghĩa vụ bị vi phạm" |

Áp dụng cho mọi đề xuất: có đoạn sửa kiểu "thay" (`edited_text` thay câu sau), kiểu "chèn" (điều
khoản chèn đã sửa), chỉ có hướng sửa chung, hoặc "cần xem xét". Bước 4.3 (Sprint 4) dùng quyết định
hiện hành để sinh phiên bản mới khi trưởng phòng duyệt: không có Chấp nhận thì nội dung không đổi —
[approvals.md](approvals.md#bản-đã-duyệt-việc-43).

## Endpoint

| Endpoint | Ai | Làm gì |
|---|---|---|
| `POST /findings/{id}/decisions` (JSON `{action, reason?, edited_text?}`) | Chuyên viên phụ trách | Quyết định / đổi quyết định. 201 khi thêm; 200 khi gửi trùng hệt quyết định hiện hành |
| `GET /findings/{id}/decisions` | Ai xem được hợp đồng | Lịch sử quyết định của một đề xuất, cũ trước |
| `GET /contracts/{id}/decisions?run_id=` | Ai xem được hợp đồng | Mọi quyết định trên hợp đồng, mới nhất trước, kèm đề xuất (item, Điều, mức độ), lý do, người quyết định, `is_current` — màn hình của trưởng phòng |
| `GET /reviews/{id}` | Ai xem được hợp đồng | Mỗi đề xuất kèm `decision` hiện hành; `decided_count`, `decision_counts` (bao nhiêu chấp nhận / từ chối / sửa / chưa quyết định) |

Mỗi quyết định trả về kèm `preferred_clause` (việc 6.1): câu đã sửa đã được đề nghị đưa vào kho điều
khoản ưa dùng thì có số điều khoản, trạng thái, lý do từ chối / ngừng dùng; chưa đề nghị thì `null`.
Quyết định giữ từ lần rà soát bản trước dùng điều khoản của quyết định gốc.

## Ai được quyết định, lúc nào

| Quy tắc | Mã lỗi | Lý do |
|---|---|---|
| Chỉ **người phụ trách** hợp đồng (người tải lên) | 403 với trưởng phòng; 404 với chuyên viên khác (không thấy hợp đồng) | PRD: chuyên viên quyết định từng đề xuất, trưởng phòng duyệt / trả lại cả hợp đồng. Trưởng phòng không làm thay được, kể cả gọi thẳng API |
| Chỉ trên **lần rà soát mới nhất** của **phiên bản mới nhất** | 409 | Đã rà soát lại thì quyết định trên kết quả cũ gây nhầm |
| Hợp đồng **đã trình / đã duyệt** thì khóa; **trả lại** thì sửa tiếp được | 409 | Quy trình trình – duyệt: [approvals.md](approvals.md). Kiểm tra trong lúc khóa dòng hợp đồng nên không chen được với lúc trình |
| Từ chối không lý do, sửa không có câu sửa, gửi câu sửa với hành động khác | 422 | Cơ sở dữ liệu cũng chặn (CHECK), API báo lỗi rõ hơn |

## Chỉ thêm, không sửa

- Đổi ý thì **thêm** dòng mới; dòng mới nhất của mỗi đề xuất là quyết định hiện hành. Ví dụ: bấm
  Chấp nhận, rồi Từ chối kèm lý do, rồi Sửa → lịch sử có 3 dòng, hiện hành là "Sửa rồi chấp nhận".
- Trigger trong cơ sở dữ liệu chặn `UPDATE` / `DELETE` / `TRUNCATE` bảng `decisions`, kể cả khi mã
  ứng dụng có lỗi. Chỉ xóa được khi xóa cả hợp đồng theo yêu cầu (`purge_contract`).
- Bấm hai lần cùng một quyết định → không thêm dòng (trả 200 kèm dòng cũ).
- Mỗi quyết định thêm một dòng `audit_log` (`quyet_dinh`: mã đề xuất, lần rà soát, item, hành động).
  Lý do và câu đã sửa là nội dung hợp đồng nên chỉ nằm trong bảng `decisions`, không vào nhật ký.

## Giao diện

Việc 3.4 (08/12/2026): nút Chấp nhận / Từ chối / Sửa trên từng đề xuất ở màn rà soát, đoạn sửa hiện
kiểu track-changes — [frontend.md](frontend.md#track-changes-và-quyết-định-việc-34).

## Đưa câu đã sửa vào kho điều khoản ưa dùng

Việc 6.1: với quyết định "Sửa rồi chấp nhận" hiện hành của mình, chuyên viên đề nghị đưa câu đã sửa
(đã bỏ thông tin riêng) vào kho. Trưởng phòng duyệt xong, bước đề xuất sửa dùng câu đó cho hợp đồng
cùng loại. Chi tiết: [preferred-clauses.md](preferred-clauses.md).

## Học từ lý do Từ chối

Việc 6.2 (FR-43): trưởng phòng xem lý do từ chối gom theo item checklist, viết một ghi chú áp dụng cho
item. Agent đọc ghi chú kèm câu hỏi của item đó từ lần rà soát sau. Lý do từ chối không gửi cho LLM.
Trang có tỷ lệ chấp nhận của item trước và sau khi có ghi chú. Chi tiết: [item-notes.md](item-notes.md).
