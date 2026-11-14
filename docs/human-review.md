# Việc cần người duyệt

Nhãn rủi ro của 11 hợp đồng thật do AI gắn. Phải có người học luật hoặc làm pháp chế duyệt
(`status: reviewed`) thì mới dùng số đo trên bộ này trong báo cáo. Khoảng 10–15 phút mỗi hợp đồng.

**Trạng thái: đã duyệt 11/11 (14/11/2026).** Hợp đồng thật mới thêm vào thì làm theo các bước dưới.

## Cách làm

Mỗi hợp đồng `<ID>`, mở cạnh nhau:

- Hợp đồng: `data/private/real/<ID>/contract.pdf` (chưa có thì chạy `python scripts/fetch_real_contracts.py` trong `backend/`)
- Nhãn: `data/contracts/real/labels/<ID>.yaml`
- Nội dung câu hỏi theo mã (vd `CH-18`): `data/knowledge/checklist.yaml`

Trả lời 3 câu, sửa thẳng trong file nhãn:

1. **Mỗi mục trong `expected` có đúng là rủi ro cho X không?** Sai thì xóa hoặc chuyển sang `acceptable`.
2. **Có rủi ro nào trong checklist mà nhãn bỏ sót không?** Có thì thêm vào `expected`. Đây là việc
   quan trọng nhất: câu hỏi nào không được nhắc tới đều bị coi là "không có rủi ro".
3. **Mỗi mục trong `not_expected` (bẫy) có đúng là KHÔNG phải rủi ro không?**

Trích dẫn đã được máy đối chiếu với nguyên văn (cả 4 bản scan), không cần soát lại từng chữ. Câu hỏi
`NB-xx` là chính sách giả định của X: chỉ kiểm tra hợp đồng có ghi như vậy không.

Duyệt xong, sửa đầu file nhãn rồi chạy `legal-agent contracts validate-real` để kiểm tra:

```yaml
status: reviewed
reviewed_by: Họ tên người duyệt
reviewed_at: 2026-11-20
```

## Danh sách hợp đồng và chỗ cần xem kỹ

| # | ID | Hợp đồng | Chỗ AI không chắc — xem trước |
|---|---|---|---|
| 1 | R-MB-02 | Gói thầu thực phẩm 1,67 tỷ (scan, đã ký) | **Đã duyệt 14/11.** Có đúng là **hợp đồng dân sự** không (trường công lập, không viện dẫn Luật Thương mại)? |
| 2 | R-LD-01 | Mẫu HĐLĐ của Bộ Nội vụ | **Đã duyệt 14/11.** `LD-26`: khoản 3.1.b cho chấm dứt khi NLĐ "vi phạm nghĩa vụ" có rộng hơn Điều 36 BLLĐ không? |
| 3 | R-LD-02 | Mẫu HĐLĐ giúp việc gia đình (NĐ 145) | **Đã duyệt 14/11.** `LD-01`: mẫu thiếu ngày sinh, giới tính NLĐ. Bẫy `LD-25`: trả tiền BHXH vào lương là đúng luật (Điều 163.2)? |
| 4 | R-DV-04 | Mẫu hợp đồng dịch vụ của Bộ Nội vụ | **Đã duyệt 14/11.** `DV-06`, `DV-07`: NLĐ của bên B "tuân thủ sự điều hành của bên A" — dấu hiệu cho thuê lại lao động? |
| 5 | R-DV-01 | Mẫu dịch vụ CNTT của VNPT | **Đã duyệt 14/11.** Các mục "thiếu" để ở `acceptable` vì nằm trong Điều khoản sử dụng dịch vụ được dẫn chiếu — có nên tính là rủi ro? |
| 6 | R-DV-02 | Mẫu dịch vụ MCAC | **Đã duyệt 14/11.** `CH-18` hay `CH-19` cho câu "Bên B sẽ không chịu bất kỳ trách nhiệm nào khác"? `CH-26` có nên tính? |
| 7 | R-MB-04 | Mẫu mua bán MCAC | **Đã duyệt 14/11.** `MB-04`: khiếu nại chất lượng 03 tháng kể từ giao hàng dù hàng có bảo hành. `CH-10`: nghiệm thu mặc nhiên sau 02 ngày |
| 8 | R-MB-03 | Gói thầu thực phẩm 1,32 tỷ (scan, đã ký) | **Đã duyệt 14/11.** `CH-33`: hai thời hạn thanh toán ở Điều 5 là mâu thuẫn hay bổ sung nhau? |
| 9 | R-DV-03 | Mẫu vận chuyển MCAC | **Đã duyệt 14/11.** `CH-21`: "thay đổi chính sách pháp luật" là bất khả kháng |
| 10 | R-MB-01 | Hợp đồng sữa chua 2020 (scan, đã ký) | **Đã duyệt 14/11.** Không có điểm phân vân lớn — chỉ cần trả lời 3 câu ở trên |
| 11 | R-MB-05 | Hợp đồng bánh, sữa chua 2020 (scan, đã ký) | **Đã duyệt 14/11.** `MB-01`: bảng báo giá "đính kèm" nhưng không có trong file |
