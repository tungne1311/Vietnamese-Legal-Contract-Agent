# Rà soát hợp đồng — phần không cần LLM

Bước đầu tiên của Agent rà soát: nhận ra **hợp đồng loại gì, X đứng ở đâu**, xếp **từng Điều vào đúng
loại điều khoản**, rồi trả lời các câu hỏi checklist kiểu **"có thiếu … không?"**. Không cần LLM, chạy
trong vài giây. Code ở [review/](../backend/src/legal_agent/review/).

```
hợp đồng đã đọc (contract_reader)
  │
  ├─ 1. Plan ───────────── loại hợp đồng · X là bên mua/bán/NSDLĐ · thương mại hay dân sự
  │                         → quyết định item checklist nào áp dụng
  ├─ 2. Loại điều khoản ─── tầng 1: tên Điều · tầng 2: nội dung (embedding) → 33 loại (taxonomy)
  │
  └─ 3. Rủi ro "thiếu" ──── thiếu điều khoản (vd không có bất khả kháng → CH-20)
                            thiếu thông tin các bên (vd đối tác thiếu MST → CH-01; NLĐ thiếu ngày sinh → LD-01)
```

## 1. Plan

| Kết luận | Dựa vào | Ví dụ |
|---|---|---|
| Loại hợp đồng | Tên hợp đồng và nhãn các bên: "LAO ĐỘNG" → lao động; "DỊCH VỤ", "TƯ VẤN", "CỘNG TÁC VIÊN" → dịch vụ; "MUA BÁN", "BÊN MUA/BÁN", "CUNG CẤP thiết bị/vật tư" → mua bán | "HỢP ĐỒNG CUNG CẤP **DỊCH VỤ** CÔNG NGHỆ THÔNG TIN" → dịch vụ |
| Vai trò của X | Nhãn của bên X: "MUA/SỬ DỤNG/ĐẶT HÀNG/THUÊ" → bên mua; "BÁN/CUNG CẤP/CUNG ỨNG" → bên bán | "BÊN B (Bên **sử dụng** dịch vụ tư vấn)" → bên mua |
| Thương mại hay dân sự | Có bên là cá nhân ("Ông/Bà…", có số định danh) → dân sự | Mua tranh của "ÔNG ĐINH VĂN KHẢI" → dân sự (không áp trần phạt 8%) |

Mọi kết luận đều kèm **lý do** để người duyệt kiểm tra. Không nhận ra thì để trống cho người chọn, không đoán.

## 2. Loại điều khoản

**Tầng 1, đọc tên Điều.** Khớp với tên, `aliases` và `keywords` của từng loại trong
[taxonomy.yaml](../data/knowledge/taxonomy.yaml):
- Cụm **dài** được ưu tiên: "chuyển rủi ro và quyền sở hữu" (giao nhận) thắng "quyền sở hữu" (sở hữu trí tuệ).
- Một tên có thể ra **nhiều loại**: "Phạt vi phạm **và** bồi thường thiệt hại".
- Lấy theo loại hợp đồng: "Hiệu lực hợp đồng" là *hiệu lực, thời hạn* với mua bán, dịch vụ, nhưng là
  *điều khoản chung* với hợp đồng lao động, vì taxonomy không có loại "hiệu lực" cho hợp đồng lao động.

**Tầng 2, đọc nội dung**, khi tên Điều không nói lên gì ("Giao việc cho bên thứ ba", "Sử dụng dữ liệu
khách hàng"). Dùng Vietnamese_Embedding để tìm Điều có nội dung giống nhất trong các hợp đồng đã gắn nhãn,
rồi lấy loại của Điều đó.

## 3. Rủi ro kiểu "thiếu"

22 item checklist có `check_method: missing`. Mỗi item chỉ được xét khi áp dụng cho hợp đồng (theo
Plan). Ví dụ, "không có phạt vi phạm" (CH-12) chỉ là rủi ro khi X là **bên mua**.
- **Thiếu điều khoản:** loại điều khoản của item không có ở Điều hay phụ lục nào.
- **Thiếu thông tin các bên** (CH-01, LD-01): tổ chức cần mã số, địa chỉ, người đại diện; cá nhân cần
  số định danh, nơi cư trú; người lao động cần thêm ngày sinh, giới tính; người giao kết cần chức danh.

## Kết quả (22/10/2026)

35 hợp đồng (3 mẫu + 32 hợp đồng thử), 578 Điều, 48 rủi ro "thiếu" cài sẵn. Tầng 2 được chấm theo
kiểu **"để riêng từng hợp đồng"**: khi xếp loại cho một hợp đồng, máy không được nhìn nhãn của chính nó.

| Phần | Chỉ số | Chỉ tầng 1 | Tầng 1 + 2 |
|---|---|---|---|
| Plan | Loại hợp đồng / vai trò X / thương mại–dân sự | 100% / 100% / 100% | 100% / 100% / 100% |
| Loại điều khoản | Điều gán đúng hoàn toàn | 94,8% → 96,7%* | **98,1%** |
| Loại điều khoản | Precision / recall | 98,0% / 96,7% → 100% / 96,9%* | **99,7% / 98,2%** |
| Rủi ro "thiếu" | Báo đúng | 48/48 | **48/48** |
| Rủi ro "thiếu" | Báo nhầm | 5 → 3* | **1** |

\* Trước → sau khi thêm vài cụm chuẩn cho tầng 1 ("kết quả bàn giao", "chuyển giao nghĩa vụ",
"chuyển rủi ro và quyền sở hữu"…).

Đọc từ bản **PDF** và **bản scan** (Document AI) cho **cùng kết quả** với `.docx`. Muốn được vậy, phải
sửa lỗi dính dòng thông tin các bên ở phần đọc hợp đồng (xem
[contract-reader.md](contract-reader.md)).

### Giới hạn (đọc trước khi trích dẫn các con số)

- **Từ khóa tầng 1 được viết và chỉnh sau khi đã xem tên Điều của chính bộ thử này**, nên con số tầng 1
  có phần lạc quan. Tầng 2 được chấm công bằng ("để riêng từng hợp đồng"). Cần thử thêm bằng hợp đồng mới.
- **Loại thứ hai nằm lẫn trong nội dung** chưa được nhận ra. Ví dụ: Điều "Quyền và nghĩa vụ của Bên A"
  có thêm một câu cam kết sở hữu trí tuệ; hay Điều "Bảo mật thông tin" có nói về dữ liệu cá nhân. Đây là
  phần lớn lỗi còn lại (recall 98,2%). Cách sửa: xếp loại tới **từng khoản**, làm cùng bước Agent.
- Lần báo nhầm còn lại: Điều "Công việc cộng tác" (đối tượng hợp đồng) bị tầng 2 xếp nhầm, nên máy báo
  "thiếu đối tượng hợp đồng" (CH-03).
- Mới làm được 22/88 item checklist (các item kiểu "thiếu"). 66 item còn lại cần đọc hiểu nội dung (mức
  phạt, thời hạn, câu chữ bất lợi…) thuộc bước Agent có LLM.

```powershell
legal-agent review run duong\dan\hop-dong.docx        # rà soát một hợp đồng (.docx/.pdf/scan)
legal-agent review eval                               # chấm trên 35 hợp đồng (.docx), đủ 2 tầng
legal-agent review eval --format scan --no-embeddings # trên bản scan, chỉ tầng 1
```
