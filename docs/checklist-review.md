# Rà soát checklist và danh mục văn bản luật — 20/10/2026

Người rà soát: AI (Claude). **Chưa qua thẩm định của luật sư.** Kết quả là kiểm chứng căn cứ và
thiết kế câu hỏi, không phải ý kiến pháp lý về một hợp đồng cụ thể.

## Phương pháp

- Đọc **nguyên văn** từng căn cứ của 88 item bằng `legal-agent corpus cite <căn cứ>`, trên kho
  văn bản crawl từ Công báo (bản hợp nhất mới nhất) và tình trạng hiệu lực theo vbpl.vn.
- `legal-agent knowledge validate` tự kiểm tra mọi căn cứ trỏ tới Điều/khoản/điểm **có thật**.
- Đầu vào tham khảo: báo cáo `LEGAL_AUDIT_2026-10-20` do người dùng cung cấp. Mỗi nhận định trong
  báo cáo được coi là giả thuyết và chỉ áp dụng sau khi đối chiếu được với văn bản gốc.

## Kết quả

| | Số lượng |
|---|---|
| Item có căn cứ luật, đã đối chiếu (`verified: true`) | 73 |
| Item chính sách/thông lệ, đã phê duyệt dạng **chính sách giả định** (`approval`) | 15 (CH-01, 10, 16, 19, 32; DV-03, 07; NB-01…08) |
| **Tổng đã chốt** | **88/88** |
| Văn bản luật đã đối chiếu hiệu lực + có toàn văn | 10/11 (thiếu toàn văn TT10/2020) |

Quy tắc mới trong validator: item **không có căn cứ luật thì không được** `verified: true`;
mọi rule phải ghi **đơn vị** (ngày lịch / ngày làm việc / tháng / %/năm…).

## Thay đổi nguồn

- **LSHTT**: VBHN 155/VBHN-VPQH (09/2025) → **VBHN 67/VBHN-VPQH (23/03/2026)**, vì bản cũ chưa
  gộp Luật 131/2025/QH15.
- Ghi chú văn bản sửa đổi cho từng nguồn, lấy từ phần đầu của chính văn bản hợp nhất.

## Các sửa đổi quan trọng trong checklist

| ID | Vấn đề ở bản 0.1 | Đã sửa (căn cứ) |
|---|---|---|
| CH-04 | Coi thiếu giá là rủi ro mức cao | Hạ mức trung bình: luật có giá mặc định (BLDS 433.2; LTM 52, 86) |
| CH-06 | Áp trần lãi 20%/năm cho mọi hợp đồng | Chỉ HĐ dân sự (BLDS 357.2, 468.1); HĐ thương mại theo LTM 306 |
| CH-13 | Thiếu ngoại lệ | Thêm Điều 266 (giám định), tổng mức phạt, mẫu số là phần nghĩa vụ vi phạm |
| CH-18 | Khẳng định điều khoản miễn trách "có hiệu lực" | Chỉ là có thể được áp dụng; bên vi phạm phải chứng minh (LTM 294.2) |
| CH-20/21 | "Thông báo trong … ngày" | Thông báo **ngay** bằng văn bản (LTM 295.1); giới hạn gia hạn (LTM 296) |
| CH-23 | Ngầm coi là trái luật | Hợp pháp nếu đã thỏa thuận (BLDS 428.1) → bất lợi, không trái luật |
| CH-24 | Coi là chính sách | Có căn cứ: không thỏa thuận thì bên cung ứng không phải giữ bí mật (BLDS 517.5, LTM 78.4) |
| CH-25 | Chỉ Điều 37.1.a, 37.2.a, 23 | Thêm 37.2.b–c, 14.3; tách 72 giờ (bên kiểm soát) khỏi "kịp thời" (bên xử lý) |
| CH-26 | "Toàn bộ quyền SHTT thuộc Bên A" | Điều 39.2 chỉ khi hợp đồng VỚI TÁC GIẢ → cần chuyển nhượng (Điều 45); quyền nhân thân không chuyển được |
| CH-28 | Chỉ BLDS 370 | Thêm 283, 517.2 (giao người khác làm thay) và 365.1 (chuyển quyền yêu cầu không cần đồng ý) |
| CH-30 | Dẫn Điều 18 (vô hiệu) | Điều 43.5: không xác định tổ chức trọng tài thì thỏa thuận lại/nguyên đơn chọn — không vô hiệu |
| CH-33 | Thiếu HĐLĐ | Thêm BLLĐ 22.2: phụ lục không được sửa thời hạn HĐLĐ |
| MB-04 | So chất lượng với 6 tháng cho mọi trường hợp | Có bảo hành: 3 tháng **từ ngày hết bảo hành** (LTM 318.2) |
| MB-05/06 | Đề xuất sửa quá rộng | Theo LTM 40 (khiếm khuyết trước chuyển rủi ro) và 41 (quyền giao bù) |
| DV-05 | Đề xuất "bỏ chấm công, nội quy…" (dễ bị hiểu là lách luật) | Quan hệ lao động xác định theo bản chất (BLLĐ 13.1; Luật BHXH 2.1.a) |
| DV-06 | Coi không ghi giấy phép là vi phạm | Là việc cần xác minh; thêm BLLĐ 55 (nội dung hợp đồng cho thuê lại) |
| LD-12 | Trộn ngày lịch và ngày làm việc | Tách đơn vị; "người quản lý doanh nghiệp" theo LDN 4.24 |
| LD-16 | Chỉ lương tháng | Thêm lương giờ, quy đổi (NĐ 293 Điều 4), vùng theo nơi hoạt động/KCN (Điều 3.3) |
| LD-22 | Ngưỡng 8 giờ cho mọi trường hợp | Theo ngày 8 giờ, theo tuần 10 giờ/ngày (BLLĐ 105) |
| LD-23 | Thiếu giới hạn ngày và ngoại lệ | Thêm 50%/ngày (12 giờ nếu theo tuần), Điều 107.3, 108 |
| LD-24 | Chỉ ngưỡng 12 ngày | Nhóm 12/14/16 ngày (Điều 113.1), không so số ngày chia tỷ lệ, cộng thâm niên (Điều 114) |
| LD-25 | Ngưỡng 1 tháng cho mọi NLĐ | Người nước ngoài: HĐLĐ từ đủ 12 tháng (Luật BHXH 2.2) |
| LD-26/27 | Thiếu ngoại lệ | Thêm Điều 37 (trường hợp cấm chấm dứt), NĐ 145 Điều 7 (ngành đặc thù báo trước ≥120 ngày), Điều 40 |
| LD-28 | Coi mọi trường hợp trên 14 ngày là vi phạm | Ngoại lệ tối đa 30 ngày theo Điều 48.1.a–d |
| LD-33 | Đòi một văn bản đồng ý chung | Có trường hợp không cần đồng ý (LBVDLCN 19.1.d); đồng ý theo từng mục đích (Điều 9.4) |

## So với báo cáo audit

**Đồng ý, đã kiểm chứng bằng văn bản gốc:** phần lớn nhận định về CH-03, 04, 06, 09, 11, 13,
14, 18, 20–30, 33, 34; MB-04, 05, 06; DV-02, 05, 06; LD-11, 12, 16, 22–28, 31–33 — xem bảng trên.

**Khác hoặc chưa áp dụng:**

| Nội dung | Audit | Kết quả đối chiếu |
|---|---|---|
| BLLĐ — bản hợp nhất | 125/VBHN-VPQH (27/08/2025) | Dùng **18/VBHN-VPQH (12/02/2026)**, mới hơn, gộp thêm Luật 113/2025 và 124/2025 |
| Luật Trọng tài TM — hiệu lực | Hết hiệu lực một phần | vbpl.vn ghi "Còn hiệu lực" nhưng VBHN 60/2025 ghi nhận sửa đổi bởi Luật 81/2025 → ghi chú cả hai |
| NĐ 145 — văn bản sửa đổi | 35/2022/NĐ-CP, 10/2024/NĐ-CP | 35/2022 xác nhận (quy định báo cáo cho thuê lại lao động); 10/2024 **chưa kiểm chứng**; dự thảo 2026 chưa ban hành |
| Nghị quyết 66.18/2026, NĐ 356/2025 | Có nhắc | Chưa có trong kho → chỉ ghi chú, không dùng làm căn cứ |

**Lỗi phát hiện thêm trong lúc rà soát** (đã sửa trong code): phần đầu văn bản hợp nhất chỉ có
một luật sửa đổi không đánh số thì không trích được; gợi ý "văn bản sửa đổi" từ sitemap nhận
nhầm luật sửa Bộ luật Lao động **cũ** (2002, 2006, 2007).

## Phê duyệt chính sách nội bộ (20/10/2026)

Tập đoàn X là doanh nghiệp giả định của đề bài, nên 15 item chính sách được **nhóm dự án đóng
vai Phòng pháp chế X** phê duyệt, ghi trong trường `approval` của từng item (người duyệt, ngày,
lý do). Đây là **chính sách giả định phục vụ đồ án**, không phải quy định pháp luật — khi áp
dụng cho doanh nghiệp thật phải để người có thẩm quyền của doanh nghiệp đó duyệt lại.

| ID | Quyết định | Ngưỡng / phạm vi |
|---|---|---|
| CH-01, 16, 19, 32, DV-07, NB-08 | Giữ | — |
| CH-10 | Giữ | Nghiệm thu mặc nhiên ≥ 07 ngày làm việc |
| DV-03 | **Sửa phạm vi** | Chỉ dịch vụ vận hành liên tục (CNTT, vệ sinh, bảo vệ, bảo trì); dịch vụ một lần dùng DV-01 |
| NB-01 | Giữ | Thời hạn thanh toán của X ≥ 30 ngày |
| NB-02 | Giữ | Tạm ứng > 30% phải có bảo lãnh hoàn trả |
| NB-03 | Giữ | Trần trách nhiệm của đối tác ≥ 100% giá trị hợp đồng |
| NB-04 | Giữ | Hợp đồng ≥ 01 tỷ đồng có bảo lãnh thực hiện 3–10% |
| NB-05 | Giữ | Bảo mật ≥ 03 năm sau khi chấm dứt |
| NB-06 | Giữ | Bảo hành ≥ 12 tháng |
| NB-07 | Giữ | Luật Việt Nam; chọn MỘT: Tòa án nơi X đặt trụ sở hoặc VIAC |

## Việc còn lại

1. Khi áp dụng cho doanh nghiệp thật: người có thẩm quyền duyệt lại 15 chính sách giả định.
2. Luật sư duyệt cách diễn giải và các đoạn đề xuất sửa (`fix`).
3. Bổ sung toàn văn TT10/2020 và NĐ 356/2025/NĐ-CP; thay NĐ 145 bằng văn bản hợp nhất khi có.
4. Engine rà soát: rule có `value_by` cần xác định được nhóm (vùng lương, vị trí, chế độ giờ…);
   không xác định được hoặc thiếu dữ liệu → trả `needs_review`, không tự kết luận.
5. Rà lại khi có luật mới — chạy `legal-agent corpus crawl` để cập nhật hiệu lực.
