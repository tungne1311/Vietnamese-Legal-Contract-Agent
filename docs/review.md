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

# Rà soát có LLM — 66 item còn lại (Sprint 1, từ 14/11/2026)

Code ở [review/agent.py](../backend/src/legal_agent/review/agent.py),
[review/rules.py](../backend/src/legal_agent/review/rules.py) và
[llm/](../backend/src/legal_agent/llm/). Chạy **sau** phần không cần LLM ở trên.

```
hợp đồng đã đọc ─► Plan + loại điều khoản + rủi ro "thiếu"  (phần trên, không LLM)
                     │
                     ├─ 1. Ẩn danh hóa: tên các bên, mã số, địa chỉ, CCCD, STK, email, SĐT → [BÊN_A_TÊN], [SỐ_1]…
                     ├─ 2. Tóm tắt: tóm tắt + dữ kiện chính có nguyên văn, theo nhóm Điều ≤ 24.000 ký tự
                     ├─ 3. Mỗi Điều có item áp dụng → 1 lần gọi, hỏi gộp các item đó
                     │      bối cảnh chung (tóm tắt) được cache giữa các lần gọi của cùng hợp đồng
                     ├─ 4. Item cả hợp đồng (CH-33) → 1 lần gọi trên bản tóm tắt
                     └─ 5. Kiểm chứng: trích dẫn phải có NGUYÊN VĂN trong Điều, không có → loại
                           rule: Python so ngưỡng · mức độ, căn cứ, đoạn sửa: lấy từ checklist
```

| Kiểu item | LLM làm gì | Code làm gì |
|---|---|---|
| `llm` (50) | Trả lời `co` / `khong` / `can_xem_xet`, kèm lý do và trích nguyên văn | Kiểm tra trích dẫn có trong Điều; điền mức độ, căn cứ, đoạn sửa từ checklist |
| `rule` (16) | **Chỉ trích** con số đúng như hợp đồng ghi + đơn vị + nhóm (vùng lương, vị trí…) | Quy đổi đơn vị, so ngưỡng. Không rõ nhóm, đơn vị không quy đổi chắc được (ngày lịch ↔ ngày làm việc), hoặc quy đổi gần đúng mà sát ngưỡng → **cần xem xét** |

Vì sao thiết kế như vậy:

- **Không để LLM so số.** LLM hay sai khi đổi "02 tháng" sang ngày hay so 8% với "8 phần trăm của
  giá trị hợp đồng"; code thì không sai và kiểm tra lại được.
- **Không gửi cả hợp đồng.** Mỗi lần gọi chỉ có một Điều + bản tóm tắt, đúng ràng buộc chunking của
  đề bài. Hợp đồng 20 Điều ≈ 15 lần gọi (Điều không có item nào áp dụng thì không hỏi).
- **LLM không viết lại luật, không tự đặt mức độ.** Căn cứ lấy nguyên văn từ kho; mức độ và đoạn
  sửa lấy từ checklist đã duyệt.
- **"Cần xem xét" là câu trả lời hợp lệ.** Thiếu dữ kiện thì báo cho luật sư, không ép có/không.

Mô hình mặc định `claude-haiku-5-5` (đặt trong `backend/.env`, `LCA_LLM_MODEL`), effort `medium`.
Chọn mô hình và effort **theo số đo trên bộ `tune`**, không theo cảm tính.

## Chia bộ thử: tune / holdout

[data/contracts/splits.yaml](../data/contracts/splits.yaml), chốt **trước** khi viết prompt:
11 hợp đồng `holdout` (đủ 3 loại, có 1 hợp đồng dân sự), 21 hợp đồng thử + 3 mẫu là `tune`.
Chỉnh prompt chỉ dựa trên lỗi ở `tune`; `holdout` chỉ chạy để lấy số liệu báo cáo.

## Cách chấm (`review eval --llm`)

Thế giới đóng như phần "thiếu". Đơn vị chấm là **item trong một hợp đồng** (báo một item ở 2 Điều
vẫn tính 1 lần). Ngoài precision / recall còn đo: số **bẫy** bị dính, tỷ lệ báo **đúng Điều**, tỷ
lệ **đúng kết luận** (rủi ro hay cần xem xét), recall theo kiểu item và theo mức độ, chi phí và thời
gian mỗi hợp đồng. Báo cáo chi tiết từng hợp đồng (kể cả câu trả lời bị loại) lưu ở
`data/processed/review/llm_eval_<split>.json`.

```powershell
legal-agent review run hop-dong.docx --llm                       # rà soát đủ 88 item
legal-agent review eval --llm --no-embeddings --only HD-DV-03    # thử trên 1 hợp đồng trước
legal-agent review eval --llm                                    # bộ tune (mặc định)
legal-agent review eval --llm --split holdout                    # chỉ khi lấy số báo cáo
```

## Kết quả

Chưa đo: cần khóa API (`LCA_ANTHROPIC_API_KEY`). Bảng số sẽ ghi ở đây sau lần chạy đầu trên `tune`.

## Giới hạn đã biết

- **Ẩn danh hóa chỉ giảm rủi ro.** Nội dung điều khoản vẫn được gửi tới Anthropic; tên riêng nằm
  ngoài phần thông tin các bên (tên dự án, địa danh) không được thay.
- **Rủi ro nằm lẫn ở Điều khác loại** sẽ không được hỏi, vì item chỉ được hỏi ở Điều có đúng loại
  điều khoản. Sửa ở việc 5.6 (xếp loại tới từng khoản).
- **Câu hỏi cần so hai bên** (CH-16, CH-23: "chỉ X bị phạt mà đối tác thì không") chỉ nhìn được Điều
  đang xét + bản tóm tắt; nếu quyền của hai bên nằm ở hai Điều khác nhau có thể bị sót.
- Đoạn sửa đề xuất hiện lấy nguyên `fix` của checklist, chưa viết riêng theo câu chữ của hợp đồng.
- Chưa ghép thành đồ thị LangGraph (việc 1.10).
