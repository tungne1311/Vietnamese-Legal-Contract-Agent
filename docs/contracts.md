# Hợp đồng mẫu và hợp đồng thử

Bộ hợp đồng này là **đề thi** để chấm Agent rà soát. Mỗi hợp đồng thử có cài sẵn một số rủi ro
và kèm **nhãn đáp án**: rủi ro nằm ở Điều nào và ứng với item nào trong checklist. Hợp đồng mẫu là
bản chuẩn của X, Agent dùng để đề xuất sửa và so sánh (diff).

> Mọi tên doanh nghiệp, mã số, địa chỉ, số tài khoản, họ tên người đều là **giả định**.
> Mẫu và nhãn do nhóm dự án soạn cho đồ án, **chưa qua thẩm định của luật sư**.

```
data/contracts/
├── templates/   MAU-MB.yaml, MAU-DV.yaml, MAU-LD.yaml   hợp đồng mẫu chuẩn của X
└── test/        HD-MB-01.yaml …, HD-DV-01.yaml …, HD-LD-01.yaml …   hợp đồng thử + nhãn
```

```powershell
legal-agent contracts validate   # kiểm tra nhãn khớp nội dung + thống kê độ phủ checklist
legal-agent contracts render     # sinh .docx → data/processed/contracts/{templates,test}/
legal-agent index eval --source contracts   # chấm phần tìm căn cứ luật bằng điều khoản hợp đồng thật
```

File YAML là **bản gốc** (có trong git). File `.docx` sinh lại được bất cứ lúc nào, dùng để thử
phần đọc hợp đồng upload.

## Hiện trạng (22/10/2026)

| Loại hợp đồng | Mẫu | Hợp đồng thử | Rủi ro cài sẵn | Bẫy | Bản sạch |
|---|---|---|---|---|---|
| Mua bán hàng hóa | 1 | 10 | 62 | 11 | 1 |
| Dịch vụ | 1 | 10 | 61 | 17 | 1 |
| Lao động | 1 | 12 | 74 | 9 | 1 |
| **Tổng** | **3** | **32** | **197** | **37** | **3** |

- **Độ phủ:** 88/88 item checklist có ít nhất 1 ví dụ rủi ro; 85/88 có từ 2 ví dụ. Ba item còn lại
  (LD-11 ký lần thứ 3, LD-15 thử việc khi hợp đồng dưới 1 tháng, DV-05 cộng tác viên thực chất là
  lao động) cần bối cảnh đặc biệt nên có 1 ví dụ; riêng DV-05 có thêm 1 bẫy.
- **Đa dạng:** đủ 4 kịch bản; X đứng ở Bên A hoặc Bên B; 1 hợp đồng X là bên bán; 3 hợp đồng dân sự
  với cá nhân; nhiều ngành hàng và dịch vụ (CNTT, y tế, xây dựng, bảo vệ, tiếp thị, cung cấp nhân
  sự…) và vị trí lao động (thời vụ, bán thời gian, giám đốc chi nhánh…).
- **Cách soạn:** các hợp đồng thử do AI soạn theo quy ước này. Sau đó được kiểm tra bằng
  `contracts validate`, soát chéo các con số đáng ngờ chưa gắn nhãn, và đọc lại các nhãn có điểm còn
  phân vân. Bốn chỗ đã được sửa sau khi đọc lại, gồm thêm `accept_also` và đổi nhãn "cần xem xét"
  thành "rủi ro" để hai hợp đồng có cùng tình huống được chấm nhất quán.

## Quy ước chấm điểm

1. **Thế giới đóng.** Với hợp đồng thử, mọi item checklist **áp dụng được** cho hợp đồng đó mà
   không nằm trong `expected` đều được coi là **không có rủi ro**. Agent báo một rủi ro không có trong
   nhãn thì bị tính là báo nhầm. Vì vậy, phần không cài lỗi của hợp đồng thử phải viết đúng chuẩn.
2. **Item áp dụng được** khi: loại hợp đồng nằm trong `contract_types` của item, `condition`
   khớp (hoặc item không ghi), và `x_role` của item là `any` hoặc khớp vai trò của X.
3. **`expected`**: các rủi ro Agent phải phát hiện.
   - `article`: số Điều chứa rủi ro. Bỏ trống khi rủi ro là **thiếu điều khoản** (item có
     `check_method: missing`), khi rủi ro nằm ở phần thông tin các bên, hoặc khi item có
     `scope: whole_contract`.
   - `quote`: trích **nguyên văn** đoạn thể hiện rủi ro. Đoạn này phải có trong Điều đó; công cụ kiểm
     tra so sánh sau khi gộp khoảng trắng.
   - `outcome: needs_review`: hợp đồng không đủ dữ kiện để kết luận chắc chắn, nên Agent được kỳ vọng
     báo "cần xem xét". Ví dụ: lương nằm giữa mức tối thiểu vùng I và vùng IV mà chưa rõ địa bàn.
   - `note`: vì sao đây là rủi ro, kèm con số cụ thể.
   - `accept_also`: các item khác mô tả **cùng** vấn đề. Agent báo bằng item đó cũng được tính là
     đúng. Ví dụ: hàng hóa chỉ dẫn chiếu tới một phụ lục không đính kèm, thì CH-03 (thiếu đối tượng)
     và MB-01 (thông tin hàng hóa không đủ) đều đúng.
4. **`not_expected`** (bẫy): những chỗ Agent dễ báo nhầm nhưng **không** phải rủi ro. Ví dụ: phạt 12%
   trong hợp đồng **dân sự** là hợp lệ, vì Điều 418 BLDS không giới hạn mức phạt.
5. Hợp đồng **mẫu** không có `expected`, phải có đủ loại điều khoản bắt buộc (`mandatory_for`), và
   khi chạy qua checklist phải ra **0 rủi ro**. Các ô `[●]` chỉ được phép dẫn tới kết quả "cần xem xét".

## Định dạng một hợp đồng (YAML)

Định nghĩa đầy đủ: [contracts/models.py](../backend/src/legal_agent/contracts/models.py).

```yaml
id: HD-DV-03                 # = tên file
kind: test                   # template | test
contract_type: dich_vu       # mua_ban_hang_hoa | dich_vu | lao_dong
scenario: doi_tac_soan       # mau_x | sua_mau_x | doi_tac_soan | noi_bo_soan
summary: Đối tác IT soạn hợp đồng bảo trì hệ thống, nhiều điều khoản có lợi cho họ.
condition: thuong_mai        # thuong_mai | dan_su; bỏ trống với hợp đồng lao động
x_party: B                   # X là Bên A hay Bên B (hợp đồng do đối tác soạn hay để X là Bên B)
x_role: ben_mua              # ben_mua | ben_ban | nsdld
heading_style: dieu_colon_upper   # "Điều 5. Tên" (dieu_dot) hoặc "ĐIỀU 5: TÊN" (dieu_colon_upper)
title: HỢP ĐỒNG CUNG CẤP DỊCH VỤ BẢO TRÌ HỆ THỐNG
number: "Số: 0815/2026/HĐDV-ĐL"
preamble: ["Căn cứ …;"]
intro: "Hôm nay, ngày 12 tháng 3 năm 2026, tại …, chúng tôi gồm:"
parties:
  - role: A
    label: "BÊN CUNG CẤP DỊCH VỤ (Bên A):"
    name: CÔNG TY CỔ PHẦN GIẢI PHÁP SỐ ĐÔNG LAM
    details: [["Mã số doanh nghiệp", "0109000123"], ["Người đại diện", "Ông … – Chức vụ: Giám đốc"]]
    signer: …
  - role: B
    …
lead_in: "Hai bên thỏa thuận ký kết hợp đồng với các điều khoản sau:"
articles:
  - number: "7"
    title: Phạt vi phạm
    clause_types: [phat_vi_pham]          # mã taxonomy — Điều có thể chứa nhiều loại
    paragraphs:                           # mỗi phần tử một đoạn, giữ số khoản/điểm
      - "7.1. Bên B (X) chậm thanh toán chịu phạt 0,1%/ngày …"
appendices:                               # tùy chọn: paragraphs → table → notes
  - title: "PHỤ LỤC 01: …"
    clause_types: [doi_tuong]
    table: {header: [...], rows: [[...]]}
expected:
  - item: CH-13
    article: "7"
    quote: "chịu phạt 12% giá trị hợp đồng"
    note: Hợp đồng thương mại, mức phạt 12% vượt trần 8% (Điều 301 LTM).
not_expected:
  - item: CH-15
    reason: Hợp đồng thương mại — không cần ghi "vừa phạt vừa bồi thường" (Điều 307.2 LTM).
```

Phần thông tin các bên luôn được tính là loại điều khoản `chu_the`.

## Bốn kịch bản

| Kịch bản | Ý nghĩa | Thường gặp ở |
|---|---|---|
| `mau_x` | Hợp đồng mẫu chuẩn của X | 3 file mẫu |
| `sua_mau_x` | Đối tác nhận mẫu của X rồi sửa một số điều khoản: cấu trúc giống mẫu, vài chỗ bị sửa có lợi cho đối tác | Mua bán, dịch vụ |
| `doi_tac_soan` | Đối tác soạn theo mẫu của họ: thứ tự Điều, tên Điều, cách đánh số, câu chữ khác hẳn; X có thể là Bên B | Mua bán, dịch vụ |
| `noi_bo_soan` | Một đơn vị của X tự soạn, ví dụ chi nhánh dùng mẫu hợp đồng lao động cũ | Lao động |

## Dữ liệu giả định dùng chung

- **X** = CÔNG TY CỔ PHẦN TẬP ĐOÀN X, MST 0100000001, Tầng 18, Tòa nhà X Tower, số 99 đường Trần
  Duy Hưng, phường Yên Hòa, Thành phố Hà Nội; đại diện Ông Nguyễn Văn An (Tổng Giám đốc); hợp đồng
  lao động do Bà Trần Thị Bình (Giám đốc Nhân sự, theo Giấy ủy quyền số 01/2026/UQ-X) ký. Các công ty
  thành viên của X (ví dụ Công ty TNHH X Logistics, MST 0100000002) cũng được coi là X.
- **Đối tác**: tên tự đặt (không dùng tên doanh nghiệp có thật mà mình biết); MST dạng 0109xxxxxx.
- Ngày ký trong năm 2026. Số tiền ghi cả bằng số và bằng chữ khi tự nhiên.
- Lương tối thiểu vùng (NĐ 293/2025, từ 01/01/2026): vùng I 5.310.000, vùng II 4.730.000,
  vùng III 4.140.000, vùng IV 3.700.000 đồng/tháng.
