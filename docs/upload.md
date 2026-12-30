# Upload hợp đồng

Việc 2.3 (Sprint 2, 25/11/2026). Mã nguồn:
[uploads.py](../backend/src/legal_agent/uploads.py) (kiểm tra file, đọc thành cấu trúc),
[storage.py](../backend/src/legal_agent/storage.py) (lưu file gốc),
[api/contracts.py](../backend/src/legal_agent/api/contracts.py) (endpoint).

## Luồng

```
Tải file lên ──► kiểm tra (đuôi + nội dung + dung lượng) ──► đọc trên máy chủ
                                                             │
                     ┌─────────── .docx, PDF có chữ ─────────┤
                     ▼                                       ▼ bản scan (PDF không có lớp chữ)
               read_status = da_doc                   read_status = can_dong_y_ocr
                                                      + ocr_notice: "nội dung sẽ gửi tới
                                                        Google Document AI (vùng us)…"
                                                             │ người dùng bấm Đồng ý
                                                             ▼ POST …/versions/1/ocr
                                                      ghi nhận đồng ý → dang_doc → gửi OCR
                                                             │
                                                  ┌──────────┴──────────┐
                                                  ▼                     ▼
                                            da_doc (source=ocr)    loi_doc → gửi lại được
```

Ví dụ: chuyên viên tải `HD-DV-01.pdf` (PDF có chữ) lên → máy chủ đọc ngay được 21 Điều, nhận ra X là
Bên A, tên hợp đồng lấy từ tiêu đề trong file: "HỢP ĐỒNG DỊCH VỤ số 27/2026/HĐDV/X-TSM". Tải bản scan
của cùng hợp đồng → không gửi gì đi, trả về `can_dong_y_ocr` kèm lời báo dữ liệu sẽ đi đâu.

## Endpoint

| Endpoint | Làm gì |
|---|---|
| `POST /contracts` (multipart: `file`, `title` tùy chọn) | Tải lên hợp đồng mới (phiên bản 1). Trả 201 kèm thông tin phiên bản |
| `GET /contracts?status=&limit=&offset=` | Danh sách, mới cập nhật trước (không tải toàn văn), kèm người tải lên (`owner_name`) và lần rà soát gần nhất (`latest_review`, việc 3.2) |
| `GET /contracts/{id}` | Thông tin hợp đồng và các phiên bản: số Điều, X là bên nào, cảnh báo của bộ đọc |
| `GET /contracts/{id}/versions/{no}/content` | Toàn văn đã đọc thành cấu trúc: các bên, Điều, khoản, điểm, phụ lục, khối ký tên |
| `GET /contracts/{id}/versions/{no}/file` | Tải file gốc |
| `POST /contracts/{id}/versions/{no}/ocr` | **Đồng ý** gửi bản scan tới Google Document AI, rồi đọc |

Tên hợp đồng: người dùng nhập → tiêu đề đọc được trong file (kèm số hợp đồng) → tên file. Bản scan
chưa đọc được gì nên lúc tải lên mang tên file; sau khi người dùng đồng ý OCR và đọc xong, tên đó được
thay bằng tiêu đề đọc được — chỉ ở phiên bản 1 và chỉ khi người dùng không tự đặt tên (việc 7.3).

Bản scan mờ: Document AI chấm độ tin cậy từng dòng; có từ 30% số dòng dưới 0,93 thì kết quả đọc có
cảnh báo "Bản scan có vẻ mờ…" (trong `warnings`, giao diện hiện ở khung "Lưu ý khi đọc file"). Cách
hiệu chỉnh: [contract-reader.md](contract-reader.md#hợp-đồng-dài-và-bản-scan-mờ-việc-73-30122026).

## Quyền theo dữ liệu

Chuyên viên chỉ thấy (và đồng ý OCR cho) hợp đồng mình tải lên; trưởng phòng thấy tất cả. Hợp đồng
của người khác trả **404**, không phải 403 — để không lộ ra là hợp đồng đó có tồn tại.

## Kiểm tra file

Không tin đuôi file hay content-type trình duyệt gửi:

| Kiểm tra | Mã lỗi |
|---|---|
| Chỉ `.docx` / `.pdf`. `.doc` được hướng dẫn "lưu lại thành .docx" | 415 |
| PDF phải bắt đầu bằng `%PDF-`; `.docx` phải là file zip có `word/document.xml` | 415 |
| Tối đa 20 MB — chặn ngay khi đang nhận (`max_body_size`), không đợi nhận hết. Các endpoint khác tối đa 1 MiB | 413 |
| File rỗng; `.docx` giải nén ra trên 200 MB ("zip bomb"); file hỏng / có mật khẩu / không đọc được | 422 |
| Một tài khoản tải lên quá 30 lần / giờ, hoặc gửi bản scan đi đọc quá 10 lần / giờ ([security.md](security.md#giới-hạn-tần-suất)) | 429 |

File bị từ chối không được lưu lại.

## Lưu file gốc

- Tên lưu do máy chủ sinh: `contracts/<uuid>.pdf`. Tên file người dùng gửi lên (thường có tên đối
  tác) chỉ lưu trong cơ sở dữ liệu để hiển thị và để đặt tên khi tải về — **không bao giờ** thành
  đường dẫn, nên không lách được ra ngoài thư mục bằng `..\..\`.
- Trên máy (`LCA_STORAGE_BACKEND=local`, mặc định): `data/private/uploads/` — nằm trong `.gitignore`.
- Trên Cloud Run (`LCA_STORAGE_BACKEND=gcs`, `LCA_GCS_BUCKET=…`): bucket Cloud Storage riêng tư,
  Google tự mã hóa dữ liệu lưu trữ. Chỉ tạo mới, không ghi đè (`if_generation_match=0`). Bucket tạo ở
  việc 2.7.
- Lưu file trước, ghi cơ sở dữ liệu sau; ghi cơ sở dữ liệu lỗi thì xóa file vừa lưu — không để lại
  file mồ côi.
- Cơ sở dữ liệu giữ SHA-256 và dung lượng của file để đối chiếu.

## Bản scan và sự đồng ý

Nội dung bản scan phải gửi ra ngoài (Google Document AI, vùng `us`) mới đọc được, nên:

1. Lúc upload **không gửi gì đi**. Phiên bản ở trạng thái `can_dong_y_ocr`, kèm `ocr_notice` nói rõ
   dữ liệu sẽ đi đâu. Giao diện (Sprint 3) hiện lời báo này và nút Đồng ý.
2. Gọi `POST …/ocr` chính là đồng ý. Máy chủ **ghi nhận trước khi gửi**: ai đồng ý, lúc nào
   (`ocr_consent_by`, `ocr_consent_at`), số trang, gửi tới đâu (nhật ký `dong_y_ocr`).
3. Cơ sở dữ liệu chặn thêm một lớp: phiên bản có `source_format = 'ocr'` mà không có người đồng ý thì
   không lưu được (ràng buộc `ck_contract_versions_ocr_needs_consent`, xem [database.md](database.md)).
4. Bấm Đồng ý hai lần, hoặc hai người cùng bấm, **chỉ gửi một lần**. Máy chủ chuyển trạng thái sang
   `dang_doc` bằng một câu `UPDATE` có điều kiện, nên chỉ một request làm được. Nếu máy chủ tắt giữa
   chừng làm phiên bản kẹt ở `dang_doc` quá 15 phút, người dùng được gửi lại.
5. Bản scan dài quá `LCA_OCR_MAX_PAGES` (60) trang thì không gửi, vì Document AI tính tiền theo trang.
6. OCR lỗi → `loi_doc`, gửi lại được. Lỗi của Google chỉ ghi vào log máy chủ; người dùng thấy câu
   chung "thử lại sau".
7. Máy chủ chưa cấu hình `LCA_DOCAI_*` → 503, không ghi nhận đồng ý.

## Log và nhật ký

Không ghi nội dung hợp đồng vào log máy chủ hay `audit_log` — kể cả **tên file và tiêu đề** (thường
có tên đối tác). Nhật ký chỉ ghi mã hợp đồng, số phiên bản, loại file, dung lượng, trạng thái, số
trang: `upload`, `dong_y_ocr`, `doc_ocr`, `loi_ocr`. Bộ đọc lỗi thì log máy chủ chỉ ghi loại lỗi.

## Cấu hình

| Biến | Mặc định | |
|---|---|---|
| `LCA_STORAGE_BACKEND` | `local` | `local`: `data/private/uploads`; `gcs`: Cloud Storage |
| `LCA_GCS_BUCKET` | — | Tên bucket khi dùng `gcs` |
| `LCA_OCR_MAX_PAGES` | 60 | Bản scan dài hơn thì không gửi OCR |
| `LCA_DOCAI_*` | — | Cấu hình Document AI, xem [contract-reader.md](contract-reader.md) |

Giới hạn 20 MB nằm trong mã (`uploads.MAX_UPLOAD_MB`), vì `max_body_size` của route phải cố định
lúc khai báo. Cloud Run nhận request tối đa 32 MiB nên 20 MB vẫn qua được.

## Để sau

- Upload phiên bản mới của cùng hợp đồng (`POST /contracts/{id}/versions`): đã làm ở việc 5.1 —
  [versions.md](versions.md). Dùng chung bước kiểm tra, đọc và lưu file ở đây (`receive_upload`,
  `store_upload` trong `api/contracts.py`).
- Xóa hợp đồng theo yêu cầu (xóa cả file trên Cloud Storage): đã làm ở việc 4.5 —
  [security.md](security.md#xóa-dữ-liệu-theo-yêu-cầu).
- Quét virus file upload: chưa làm. File chỉ được đọc bằng `python-docx` / `pypdfium2`, không mở
  bằng Word trên máy chủ.
