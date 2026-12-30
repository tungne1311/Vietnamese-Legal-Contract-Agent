# Nhật ký (việc 4.4)

Nhật ký ghi **ai, lúc nào, làm gì** với hợp đồng và tài khoản (PRD FR-35: chỉ thêm, không sửa, không
xóa). Các việc được ghi từ Sprint 2 vào bảng `audit_log`. Việc 4.4 thêm phần **xem**:

- API đọc nhật ký.
- Câu mô tả tiếng Việt cho từng dòng.
- Hai màn hình xem.
- Bổ sung các thao tác trước đây chưa ghi.

Mã nguồn:

- `backend/src/legal_agent/audit.py`: đọc, lọc, phân trang, viết câu mô tả.
- `api/audit.py`: API.
- `frontend/src/lib/audit.ts` và `components/audit-log.tsx`: giao diện.

## Chỉ thêm — ba lớp chặn

| Lớp | Chặn gì |
|---|---|
| Cơ sở dữ liệu | Trigger (migration 0001) chặn `UPDATE`, `DELETE`, `TRUNCATE` trên `audit_log`, kể cả khi xóa hợp đồng theo yêu cầu. Test: `test_db.py::test_audit_log_cannot_be_changed_even_when_purging` |
| API | Chỉ có `GET`. Gọi `PUT` / `PATCH` / `DELETE` / `POST` vào đường dẫn nhật ký trả `405`. Test: `test_audit.py::test_log_is_read_only_through_the_api` |
| Giao diện | Chỉ có màn xem, không có nút sửa hay xóa |

`audit_log` không có khóa ngoại tới hợp đồng, nên nhật ký **còn lại sau khi hợp đồng bị xóa**. Khi đó
màn hình hiện "Hợp đồng #N (đã xóa)".

Nhật ký **không chứa nội dung hợp đồng**: không có tên file, tiêu đề, trích dẫn hay đoạn sửa. Cột
`details` chỉ có mã, số và trạng thái. Tiêu đề hợp đồng trên màn hình được lấy từ bảng `contracts`
lúc xem.

## Những gì được ghi

| Mã | Ghi khi | Người làm | Câu mô tả (ví dụ) |
|---|---|---|---|
| `upload` | Tải hợp đồng lên | Người tải | Tải lên phiên bản 1 (Word, 43,8 KB) |
| `soan_du_thao` | Soạn dự thảo từ mẫu của X thành hợp đồng mới (việc 6.4, [drafting.md](drafting.md)), hoặc soạn tiếp thành phiên bản mới (việc 6.5: `tu_phien_ban`, câu ghi "(soạn tiếp từ phiên bản 1)"). Chỉ ghi mã mẫu và các con số: số thông tin đã điền (từ mô tả), ô trống còn lại, điều khoản ưa dùng đã thêm, kết quả tự rà soát; không có giá trị người soạn nhập hay mô tả | Người soạn | Soạn dự thảo phiên bản 1 từ mẫu MAU-DV: điền 6 thông tin (2 từ mô tả), còn 25 ô trống, thêm 1 điều khoản ưa dùng; tự rà soát: 0 rủi ro, 0 cần xem xét |
| `dong_y_ocr` | Đồng ý gửi bản scan đi đọc | Người đồng ý | Đồng ý gửi bản scan phiên bản 1 (3 trang) tới Google Document AI (us) |
| `doc_ocr` / `loi_ocr` | Đọc bản scan xong / lỗi | Người đồng ý | Đọc xong bản scan phiên bản 1 (3 trang) |
| `ra_soat` | Bắt đầu rà soát | Người bấm | Bắt đầu rà soát phiên bản 1; chỉ định Tập đoàn X là Bên B |
| `ra_soat_xong` | Rà soát xong | Người bấm | Rà soát xong: 7 rủi ro (1 trái luật), 2 cần xem xét, chi phí 0,25 US$; 1 câu nghi cài lệnh cho AI (chỉ ghi số câu, việc 4.6 — [prompt-injection.md](prompt-injection.md); số trái luật: việc 5.3 — [illegal.md](illegal.md)) |
| `ra_soat_loi` | Rà soát lỗi; hoặc mất nhịp tim 5 phút (máy chủ tắt giữa chừng), hoặc chạy quá 60 phút | Người bấm; **Hệ thống** khi quá hạn | Rà soát bị dừng giữa chừng (máy chủ khởi động lại hoặc chạy quá 60 phút) |
| `quyet_dinh` | Chấp nhận / Từ chối / Sửa một đề xuất | Chuyên viên | Chấp nhận đề xuất CH-12 (Phạt vi phạm); quyết định trên cảnh báo trái luật thêm "— cảnh báo trái luật" (việc 5.3) |
| `trinh` / `duyet` / `tra_lai` | Trình, duyệt, trả lại | Chuyên viên / trưởng phòng | Trình lại trưởng phòng phiên bản 1 |
| `ap_dung` | Sinh bản đã duyệt (cùng giao dịch với `duyet`) | Trưởng phòng | Tạo bản đã duyệt phiên bản 2: 3 thay đổi đã áp dụng, 1 cần sửa tay |
| `xoa_hop_dong` | Xóa hẳn hợp đồng theo yêu cầu (việc 4.5, [security.md](security.md#xóa-dữ-liệu-theo-yêu-cầu)) | Trưởng phòng | Xóa hợp đồng theo yêu cầu (2 phiên bản cùng file) |
| `de_nghi_kho` | Đề nghị đưa câu đã sửa vào kho điều khoản ưa dùng (việc 6.1, [preferred-clauses.md](preferred-clauses.md)). Ghi vào nhật ký của hợp đồng gốc | Chuyên viên | Đề nghị đưa điều khoản #5 (CH-23, Tạm ngừng, chấm dứt, đơn phương chấm dứt) vào kho điều khoản ưa dùng |
| `duyet_kho` / `tu_choi_kho` / `ngung_dung_kho` | Trưởng phòng duyệt, từ chối đề nghị; ngừng dùng điều khoản đã duyệt. Đối tượng là điều khoản (`entity_type = preferred_clause`) | Trưởng phòng | Duyệt điều khoản #5 (CH-23, …) vào kho điều khoản ưa dùng |
| `sua_kho` | Trưởng phòng sửa một điều khoản đang dùng thành bản sửa (việc 6.5, [preferred-clauses.md](preferred-clauses.md)). Đối tượng là bản sửa; `details.thay_cho` là điều khoản cũ. Không ghi câu chữ hay lý do | Trưởng phòng | Sửa câu chữ trong kho điều khoản ưa dùng: điều khoản #9 (CH-23, …) thay cho điều khoản #5 |
| `gop_kho` | Trưởng phòng gộp một điều khoản vào điều khoản gần giống (việc 6.5). Đối tượng là điều khoản bị gộp; `details.vao` là điều khoản giữ. Không ghi ghi chú khi gộp | Trưởng phòng | Gộp điều khoản #7 (CH-23, …) vào điều khoản #5 |
| `ghi_chu_item` / `bo_ghi_chu_item` | Trưởng phòng viết / sửa / bỏ ghi chú áp dụng của một item checklist (việc 6.2, [item-notes.md](item-notes.md)). Đối tượng là ghi chú (`entity_type = item_note`); chỉ ghi mã item, số ghi chú, số bản được thay | Trưởng phòng | Sửa ghi chú áp dụng cho CH-13 (Phạt vi phạm) |
| `dang_nhap` / `dang_xuat` | Đăng nhập, đăng xuất | Chủ tài khoản | Đăng nhập |
| `dang_nhap_sai` | Sai mật khẩu, email không có tài khoản, tài khoản đã ngừng | Chủ tài khoản; **Không rõ** nếu email không có tài khoản | Đăng nhập sai mật khẩu (lần 2) |
| `dang_nhap_bi_chan` / `khoa_tai_khoan` | Đăng nhập khi đang bị khóa / khóa tạm vì sai nhiều lần | Chủ tài khoản | Khóa tài khoản 15 phút do đăng nhập sai nhiều lần |
| `tao_tai_khoan` / `doi_mat_khau` / `mo_khoa` | Quản trị chạy lệnh `legal-agent users` | **Quản trị (dòng lệnh)** | Tạo tài khoản (chuyên viên) |

Hai việc mới được ghi từ 4.4:

- **Rà soát quá hạn.** Trước đây một lần rà soát kẹt "đang chạy" được chuyển sang lỗi mà không để lại
  dấu vết (từ việc 7.3, "kẹt" tính theo nhịp tim — [review-api.md](review-api.md)). Nay mỗi lần như vậy ghi một dòng `ra_soat_loi` với `ly_do = "qua_han"`. Người
  làm là hệ thống (`actor_id` trống).
- **Chỉ định bên.** `ra_soat` ghi thêm `x_la_ben` khi người dùng chỉ định Tập đoàn X là Bên A hay Bên B,
  vì hệ thống không tự nhận ra được.

Đăng nhập sai được ghi theo **tài khoản bị nhập sai**. Hệ thống không biết chắc ai đã gõ.

## Câu mô tả

Backend viết câu từ mã và số đã ghi (`audit.describe`). Tên loại điều khoản (CH-12 → "Phạt vi phạm")
lấy từ checklist, giống màn rà soát.

Hai trường hợp đặc biệt:

- **Dòng cũ thiếu trường:** bỏ phần đó, không lỗi. Ví dụ: không có số phiên bản thì câu chỉ là "Duyệt
  hợp đồng".
- **Mã chưa biết:** hiện nguyên mã.

Một nơi viết câu cho cả hai màn hình. Câu mô tả và mã gốc đều có trong API:

- `summary`: câu mô tả.
- `action`: mã gốc.
- `details`: dữ liệu gốc.

## API

| Endpoint | Ai | Việc |
|---|---|---|
| `GET /contracts/{id}/audit?before=&limit=` | Ai xem được hợp đồng: chuyên viên phụ trách, trưởng phòng | Nhật ký của một hợp đồng. Chuyên viên khác nhận `404`, giống khi mở hợp đồng |
| `GET /audit?group=&actor_id=&contract_id=&before=&limit=` | **Chỉ trưởng phòng** (chuyên viên nhận `403`) | Toàn bộ nhật ký, gồm cả đăng nhập và hợp đồng đã xóa |

Tham số:

| Tham số | Ý nghĩa |
|---|---|
| `group` | `hop_dong`: việc với hợp đồng. `kho_dieu_khoan`: duyệt, từ chối, ngừng dùng điều khoản trong kho điều khoản ưa dùng (việc 6.1); sửa, gộp (việc 6.5). `ghi_chu_checklist`: viết, sửa, bỏ ghi chú áp dụng của checklist (việc 6.2). `tai_khoan`: đăng nhập và tài khoản |
| `actor_id` | Chỉ việc do người này làm. Dòng đăng nhập sai và khóa tài khoản tính theo chủ tài khoản |
| `contract_id` | Chỉ một hợp đồng, kể cả hợp đồng đã xóa |
| `limit` | Mặc định 50, tối đa 200 |
| `before` | Dùng để phân trang, xem phần dưới |

Trả về `{entries, next_before}`, mới nhất trước. Mỗi dòng có các trường:

| Trường | Ý nghĩa |
|---|---|
| `occurred_at` | Lúc làm |
| `action` | Mã gốc |
| `action_label` | Nhãn ngắn |
| `summary` | Câu mô tả |
| `group` | Nhóm: `hop_dong`, `kho_dieu_khoan`, `ghi_chu_checklist` hoặc `tai_khoan` |
| `actor_kind` | `nguoi_dung` / `quan_tri` / `he_thong` / `khong_ro` |
| `actor_id`, `actor_name` | Người làm |
| `contract_id`, `contract_title` | Hợp đồng. `contract_title` là `null` khi hợp đồng đã xóa |
| `user_id`, `user_name` | Tài khoản được nói tới (đăng nhập, tạo tài khoản…) |
| `details` | Dữ liệu gốc |

**Phân trang theo mã dòng:**

- Gửi lại `next_before` làm `before` để xem trang cũ hơn.
- Đến trang cuối, `next_before` là `null`.

Sắp theo `id` chứ không theo `occurred_at`, vì hai lý do:

- Mọi dòng ghi trong cùng một giao dịch có cùng giờ (`now()` là giờ bắt đầu giao dịch), ví dụ `duyet` và
  `ap_dung`. Theo `id` thì thứ tự vẫn đúng thứ tự ghi.
- Trang sau không lặp hay sót dòng khi có dòng mới chen vào.

Các truy vấn dùng các index có sẵn:

- Khóa chính.
- `ix_audit_log_entity`: theo `entity_type`, `entity_id`.
- `ix_audit_log_actor_id`.

## Giao diện

| Màn | Ai | Nội dung |
|---|---|---|
| `/contracts/{id}/audit` (link "Nhật ký hợp đồng" trên màn rà soát) | Ai xem được hợp đồng | Thời gian · người làm · câu mô tả, mới nhất trước; nút "Cũ hơn" / "Mới nhất" |
| `/audit` (mục "Nhật ký" trên thanh điều hướng) | Trưởng phòng; chuyên viên thấy "Không có quyền" | Như trên, thêm link tới hợp đồng và tài khoản được nói tới; lọc theo nhóm và người làm |

Bộ lọc là form `GET` (`?group=tai_khoan&actor=3&before=120`):

- **Mặc định nhóm "Hợp đồng".** Mỗi lần đăng nhập, đăng xuất đều ghi một dòng. Nếu hiện tất cả, vài lần
  đăng nhập là lấn hết trang đầu (chụp màn hình 29/12/2026: 10 dòng đăng nhập / đăng xuất liền nhau).
  Muốn xem mọi nhóm thì chọn "Tất cả" (`?group=tat_ca`; trang web không gửi `group` sang API).
  "Bỏ lọc" quay về mặc định.
- Gửi lại hay đánh dấu trang đều giữ nguyên bộ lọc.
- Không cần JavaScript.
- Giá trị lạ trên địa chỉ trang bị bỏ qua (`parseFilters`, có test), nên không gửi sang API rồi nhận
  `422`.

Trên điện thoại, mỗi dòng xếp dọc: giờ, người, câu mô tả. Từ màn rộng trở lên, mỗi dòng thành ba cột.

## Kiểm tra

- `backend/tests/test_audit.py` (27 test):
  - Câu mô tả cho từng loại việc, kể cả dòng cũ thiếu trường và mã chưa biết.
  - Nhật ký từ quyết định → trình → duyệt → bản đã duyệt: đúng người, đúng thứ tự.
  - Ai được xem: 404, 403, 401.
  - Chỉ đọc qua API: 405.
  - Việc tài khoản: quản trị, không rõ.
  - Phân trang và lọc.
  - Hợp đồng đã xóa.
  - Rà soát quá hạn và chỉ định bên.
- `frontend/src/lib/audit.test.ts`: cách gọi người làm, hợp đồng đã xóa, đọc và ghép bộ lọc, nhóm mặc
  định và "Tất cả" (`apiGroup`).
  `roles.test.ts`: mục "Nhật ký" chỉ của trưởng phòng.
- `e2e/main-flow.spec.ts`:
  - Trưởng phòng duyệt xong, mở "Nhật ký hợp đồng" và thấy đúng thứ tự: bản đã duyệt, duyệt, trình lại,
    …, tải lên.
  - Mở `/audit`: mặc định nhóm "Hợp đồng", không có dòng đăng nhập; chọn "Tất cả" thì có.
  - Ở `/audit`, lọc "Đăng nhập, tài khoản" + chuyên viên thì thấy lần đăng nhập sai của test đầu.
  - Chuyên viên không có mục "Nhật ký"; mở `/audit` thấy "Không có quyền".

## Chưa làm

- Lọc theo khoảng ngày, xuất CSV.
- Xem nhật ký của một tài khoản từ trang Tài khoản.
- Dòng `ra_soat_loi` do lỗi khi chạy vẫn ghi người làm là người đã bấm rà soát.
