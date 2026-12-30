# Rà soát hợp đồng

Agent rà soát gồm hai phần: các bước **không cần LLM** (mục 1–3 dưới đây: Plan, loại điều khoản,
rủi ro "thiếu") và **Agent có LLM** cho 66 item còn lại (từ mục "Rà soát có LLM": cách chấm, số đo,
đề xuất sửa, đồ thị LangGraph, giới hạn). Rà soát qua API và tiến độ SSE:
[review-api.md](review-api.md); điều khoản mẫu cho bước đề xuất sửa: [templates.md](templates.md);
điều khoản ưa dùng trưởng phòng đã duyệt: [preferred-clauses.md](preferred-clauses.md); ghi chú áp
dụng trưởng phòng viết từ lý do từ chối: [item-notes.md](item-notes.md); quy ước văn phong (cách gọi
các bên, đánh số khoản): [style.md](style.md).

Bước đầu tiên của Agent rà soát: nhận ra **hợp đồng loại gì, X đứng ở đâu**, xếp **từng Điều vào đúng
loại điều khoản**, rồi trả lời các câu hỏi checklist kiểu **"có thiếu … không?"**. Không cần LLM, chạy
trong vài giây. Code ở [review/](../backend/src/legal_agent/review/).

```
hợp đồng đã đọc (contract_reader)
  │
  ├─ 1. Plan ───────────── loại hợp đồng · X là bên mua/bán/NSDLĐ · thương mại hay dân sự
  │                         → quyết định item checklist nào áp dụng
  ├─ 2. Loại điều khoản ─── tầng 1: tên Điều · tầng 2: nội dung (embedding) → 33 loại (taxonomy)
  │                         tầng 3: từng đoạn · tầng 4: từng khoản (việc 5.6) → hỏi thêm ở Điều đó
  │
  ├─ 3. Rủi ro "thiếu" ──── thiếu điều khoản (vd không có bất khả kháng → CH-20)
  │                         thiếu thông tin các bên (vd đối tác thiếu MST → CH-01; NLĐ thiếu ngày sinh → LD-01)
  └─ 4. Phần "Căn cứ" ───── văn bản đã hết hiệu lực / sai số hiệu (CC-01, việc 5.4) — docs/legal-bases.md
```

Sau các câu hỏi checklist, Agent có LLM còn tìm **rủi ro checklist chưa hỏi** (NC-01, việc 5.5): nêu
vấn đề kèm câu hỏi pháp lý, tìm điều luật bằng câu hỏi đó, chỉ giữ vấn đề có căn cứ, luôn "cần xem
xét" — [open-issues.md](open-issues.md).

## 1. Plan

| Kết luận | Dựa vào | Ví dụ |
|---|---|---|
| Loại hợp đồng | Tên hợp đồng và nhãn các bên: "LAO ĐỘNG" → lao động; "DỊCH VỤ", "TƯ VẤN", "CỘNG TÁC VIÊN", "VẬN CHUYỂN", "VẬN TẢI" → dịch vụ; "MUA BÁN", "BÊN MUA/BÁN", "CUNG CẤP thiết bị/vật tư" → mua bán. Tên chung chung ("HỢP ĐỒNG", "HỢP ĐỒNG KINH TẾ") thì đọc tiếp **câu dẫn** ("…ký kết hợp đồng cung cấp hàng hóa…"), rồi Điều **đối tượng / phạm vi** trong 3 Điều đầu; ở hai chỗ này chỉ nhận lao động khi ghi đúng "hợp đồng lao động" | "HỢP ĐỒNG CUNG CẤP **DỊCH VỤ** CÔNG NGHỆ THÔNG TIN" → dịch vụ; "HỢP ĐỒNG **VẬN CHUYỂN** HÀNG HÓA" → dịch vụ |
| Vai trò của X | Nhãn của bên X: "MUA/SỬ DỤNG/ĐẶT HÀNG/THUÊ/CHỦ ĐẦU TƯ" → bên mua; "BÁN/CUNG CẤP/CUNG ỨNG/NHÀ THẦU/VẬN CHUYỂN" → bên bán | "BÊN B (Bên **sử dụng** dịch vụ tư vấn)" → bên mua; "**Chủ đầu tư** (Bên A)" → bên mua |
| Thương mại hay dân sự | Có bên là cá nhân ("Ông/Bà…", có số định danh) → dân sự. Mẫu hợp đồng có sẵn cả ô "trường hợp là cá nhân" bên cạnh ô của tổ chức: ô cá nhân còn **để trống** thì không tính. Có bên **không nhằm mục đích sinh lợi** (tên bắt đầu bằng "Trường", "Bệnh viện", "UBND", "Sở"…, trừ tư thục / dân lập / tư nhân / quốc tế) thì theo luật hợp đồng viện dẫn, vì bên này chỉ theo Luật Thương mại khi chọn áp dụng (Điều 1.3 LTM): có "Luật Thương mại" ở bất kỳ đâu → thương mại; chỉ có "Bộ luật Dân sự" → dân sự; không viện dẫn luật nào → thương mại, lý do ghi "cần người duyệt kiểm tra" | Mua tranh của "ÔNG ĐINH VĂN KHẢI" → dân sự (không áp trần phạt 8%) |

Mọi kết luận đều kèm **lý do** để người duyệt kiểm tra. Không nhận ra thì để trống cho người chọn, không đoán.
Chữ được chuẩn hóa trước khi so: chữ hoa, gộp khoảng trắng, dấu thanh kiểu mới đổi sang kiểu cũ
("HÀNG HOÁ" → "HÀNG HÓA").

### Sửa Plan cho hợp đồng thật (15/12/2026)

Ba lỗi Plan trên hợp đồng thật đã ghi ở [contracts.md](contracts.md#đọc-hợp-đồng-thật-14112026):
R-DV-03 "VẬN CHUYỂN HÀNG HÓA" bị xếp thành mua bán; R-MB-02, R-MB-03 (tên chung chung, hai bên là
"Chủ đầu tư" và "Nhà thầu") không nhận ra loại, nên không câu hỏi nào được hỏi. Sửa theo nguyên nhân
chung (từ khóa vận chuyển, đọc câu dẫn và Điều đối tượng, vai trò theo đấu thầu), test bằng hợp đồng
tự soạn.

| | Trước | Sau |
|---|---|---|
| 35 hợp đồng thử: loại / vai trò X / thương mại–dân sự | 100% / 100% / 100% | không đổi |
| 35 hợp đồng thử: loại điều khoản, rủi ro "thiếu" | 98,1%, 47/48, báo nhầm 1 | không đổi |
| 11 hợp đồng thật: Plan đúng cả 3 phần | 8/11 | **10/11** |
| 11 hợp đồng thật: loại hợp đồng và vai trò X đúng | 8/11 | **11/11** |

- Còn sai: R-MB-02 bị xếp thương mại, nhãn là **dân sự**. Trường công lập mua hàng chỉ là hợp đồng
  thương mại khi chọn áp dụng Luật Thương mại (Điều 1.3 LTM); phần căn cứ của R-MB-02 chỉ có BLDS và
  Luật Đấu thầu. *Đã sửa 22/12/2026* (quy tắc ở bảng trên): Plan trên hợp đồng thật **11/11**; bộ thử
  không đổi. Bốn hợp đồng có trường mầm non: R-MB-02 dân sự (chỉ BLDS), R-MB-01 và R-MB-03 thương
  mại (viện dẫn Luật Thương mại), R-MB-05 thương mại kèm lời nhắc kiểm tra (không viện dẫn luật nào).
  Đo lại R-MB-02 bằng LLM (một lần, 0,015 USD): tìm đúng 6/9 → 7/9, báo nhầm 2 → 1; cả bộ thật thành
  50/65 (76,9%), tỷ lệ lần báo là đúng 71,4%. Phần chênh (CH-33 tìm ra, CH-02 hết báo nhầm) là dao
  động giữa các lần chạy, vì hai item này không phụ thuộc thương mại / dân sự. Tác dụng thật của bản
  sửa: R-MB-02 không còn bị hỏi CH-13, CH-14, MB-04 (chỉ áp dụng cho thương mại, vd trần phạt 8%) mà
  được hỏi CH-06, CH-15 (dân sự); lần chạy 15/12 không báo nhầm item thương mại nào ở hợp đồng này.
  Báo cáo: `data/private/review/llm_eval_real_R-MB-02_dansu.json`.
- Vì sửa dựa trên lỗi thấy ở bộ thật, **số Plan trên bộ này không còn là số đo độc lập**. Số độc lập
  cần hợp đồng mới (việc 7.1).

Đo lại với LLM (`review eval-real --ocr`, Haiku 5.5, effort `medium`, cùng nhãn đã duyệt, so với lần
chấm cuối Sprint 1 ngày 23/11):

| 11 hợp đồng thật | 23/11 | **15/12** |
|---|---|---|
| Plan đúng cả 3 phần | 8/11 | **10/11** |
| Rủi ro tìm đúng | 33/65 (50,8%) | **49/65 (75,4%)** |
| — mức cao / trung bình / thấp | 2/3 · 21/46 · 10/16 | 2/3 · **32/46** · **15/16** |
| Báo nhầm (tỷ lệ lần báo là đúng) | 23 (58,9%) | **21 (70,0%)** |
| Dính bẫy | 5/28 | 4/28 |
| Chi phí / thời gian mỗi hợp đồng | 0,017 USD / ~68 giây | 0,018 USD / ~78 giây |

| Hợp đồng | Tìm đúng 23/11 → 15/12 |
|---|---|
| R-MB-02 (đúng loại, còn sai dân sự) | 0 → 6/9 |
| R-MB-03 | 0 → 6/8 |
| R-DV-03 | 2 → 4/4 (báo nhầm 6 → 3) |
| 8 hợp đồng Plan vốn đúng | 31 → 33/44 |

- 14/16 rủi ro tìm thêm nằm ở 3 hợp đồng được sửa Plan; 8 hợp đồng còn lại chênh +2, trong mức dao
  động giữa các lần chạy (±3/122 ở bộ để chỉnh). Mới chạy **một lần**.
- R-MB-02 vẫn bị xếp thương mại nên được hỏi cả các item chỉ áp dụng cho thương mại (vd trần phạt 8%).
- Cách chạy lần này: máy hết RAM ở hợp đồng thứ 5, nên 7 hợp đồng còn lại chạy mỗi hợp đồng một lần
  (`--only`), rồi gộp báo cáo (`data/private/review/llm_eval_real.json`); điều khoản mẫu đọc từ file
  (`LCA_TEMPLATE_SOURCE=files`, cùng dữ liệu và cách chọn với Qdrant, chỉ ảnh hưởng đoạn sửa đề xuất).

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

**Tầng 3, đọc từng đoạn của Điều (17/11/2026).** Hợp đồng thật hay gộp nhiều chủ đề vào một Điều:
BHXH và nâng lương nằm trong Điều "Tiền lương", khoản thanh toán nằm trong "Điều khoản thi hành".
Mỗi Điều giữ chủ đề chính (tầng 1, 2) và có thêm chủ đề phụ, ở hai mức tin cậy:

| Mức | Khi nào | Dùng để |
|---|---|---|
| Chắc chắn | Đoạn mở đầu bằng **nhãn** ("Chế độ nâng lương (…): ……"), hoặc giống một Điều mẫu từ 0,75 trở lên | Hỏi thêm checklist của chủ đề đó ở Điều này |
| Có nhắc tới | Đoạn chứa **cụm từ** của chủ đề **và** giống các Điều mẫu của chính chủ đề đó từ 0,55 trở lên | Không báo "thiếu điều khoản"; chỉ đem ra hỏi ở Điều "chứa đủ thứ" (Quyền và nghĩa vụ, Điều khoản chung, hoặc Điều mà tên không nói lên gì) |

Hai ngưỡng chọn trên bộ hợp đồng thử: 0,75 là mức không gán thừa lần nào; 0,55 là mức thấp nhất mà
chỉ mất 1/48 rủi ro "thiếu" cài sẵn (0,50 mất 6). Chỉ cần cụm từ mà không cần giống Điều mẫu thì mất
17/48, vì "hiệu lực", "thời hạn", "chấm dứt" có ở hầu hết hợp đồng.

**Tầng 4, đọc từng khoản (việc 5.6, 30/12/2026).** Tầng 3 so một đoạn với *cả Điều* mẫu, nên đoạn
không có nhãn đầu đoạn hiếm khi đủ giống (một khoản so với cả một Điều dài). Tầng 4 so **từng khoản**
(kèm các điểm của nó, tách y như bộ đọc hợp đồng) với **1.449 khoản mẫu** tách từ các Điều đã gắn nhãn.
Khoản mẫu mang loại của Điều; Điều nhiều loại ("Phạt vi phạm và bồi thường thiệt hại") thì khoản chỉ
giữ loại có cụm từ trong khoản, không cụm nào thì bỏ. Một khoản thêm loại X cho Điều khi:

- khoản mẫu giống nhất thuộc loại X, độ giống từ **0,60** trở lên;
- không khoản mẫu nào thuộc loại của chính Điều giống bằng hoặc hơn (khoản vẫn thuộc chủ đề của
  Điều thì thôi);
- khoản dài từ 4 âm tiết ("Không áp dụng." không xếp loại).

Loại theo khoản **chỉ để hỏi thêm** checklist ở Điều đó. Nó không dùng để kết luận Điều có điều khoản
đó, nên không chặn rủi ro "thiếu": tính vào thì bộ thử mất 3 rủi ro "thiếu" cài sẵn (47/48 → 44/48).
Số đo và cách chọn ngưỡng: mục "Xếp loại tới từng khoản" ở dưới.

## 3. Rủi ro kiểu "thiếu"

22 item checklist có `check_method: missing`. Mỗi item chỉ được xét khi áp dụng cho hợp đồng (theo
Plan). Ví dụ, "không có phạt vi phạm" (CH-12) chỉ là rủi ro khi X là **bên mua**.
- **Thiếu điều khoản:** loại điều khoản của item không có ở Điều hay phụ lục nào, và không đoạn nào
  nhắc tới (tầng 3).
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

### Sau khi thêm tầng 3 (17/11/2026)

| | Trước | Sau |
|---|---|---|
| Bộ thử: Điều gán đúng chủ đề chính / precision / recall | 98,1% / 99,7% / 98,2% | không đổi |
| Bộ thử: chủ đề phụ đem ra hỏi thêm | — | 52, trong đó 6 có trong nhãn (recall tính cả chủ đề phụ: 99,2%) |
| Bộ thử: rủi ro "thiếu" báo đúng / báo nhầm | 48/48 / 1 | **47/48** / 1 |
| 7 hợp đồng thật có chữ: Plan đúng | 3/7 | **6/7** |
| 7 hợp đồng thật có chữ: báo "thiếu điều khoản" trúng bẫy / báo nhầm / báo đúng | 10 / 5 / 7 | **1 / 1 / 6** |

- Lần mất ở bộ thử: HD-DV-07 có một đoạn nói về hiệu lực của phụ lục, nên máy không còn báo thiếu
  điều khoản hiệu lực (CH-31).
- Lần mất ở hợp đồng thật: R-DV-04 có câu "chịu các chế tài theo thoả thuận" trong Điều quyền và
  nghĩa vụ, nên máy không còn báo thiếu phạt vi phạm (CH-12).
- 46 chủ đề phụ không có trong nhãn làm LLM phải trả lời thêm câu hỏi (tốn thêm phí), không tự sinh
  ra cảnh báo.
- **Tầng 3 và quy tắc ô trống được viết sau khi xem lỗi trên chính các hợp đồng thật này**, nên kết
  quả trên 7 hợp đồng đó không còn là số đo độc lập. Từ khóa "học nghề" (đào tạo) cũng được thêm sau
  khi thấy mẫu hợp đồng giúp việc gia đình dùng từ này.

### Giới hạn (đọc trước khi trích dẫn các con số)

- **Từ khóa tầng 1 được viết và chỉnh sau khi đã xem tên Điều của chính bộ thử này**, nên con số tầng 1
  có phần lạc quan. Tầng 2 được chấm công bằng ("để riêng từng hợp đồng"). Cần thử thêm bằng hợp đồng mới.
- **Loại thứ hai nằm lẫn trong nội dung** (Điều "Quyền và nghĩa vụ của Bên A" có thêm một câu cam kết
  sở hữu trí tuệ; Điều "Bảo mật thông tin" có nói về dữ liệu cá nhân) từ 17/11/2026 được tìm ở tầng 3,
  nhưng chỉ khi đoạn đó có nhãn hoặc đủ giống Điều mẫu.
- Lần báo nhầm còn lại: Điều "Công việc cộng tác" (đối tượng hợp đồng) bị tầng 2 xếp nhầm, nên máy báo
  "thiếu đối tượng hợp đồng" (CH-03).
- Mới làm được 22/88 item checklist (các item kiểu "thiếu"). 66 item còn lại cần đọc hiểu nội dung (mức
  phạt, thời hạn, câu chữ bất lợi…) thuộc bước Agent có LLM.

```powershell
legal-agent review run duong\dan\hop-dong.docx        # rà soát một hợp đồng (.docx/.pdf/scan)
legal-agent review eval                               # chấm trên 35 hợp đồng (.docx), đủ 2 tầng
legal-agent review eval --format scan --no-embeddings # trên bản scan, chỉ tầng 1
legal-agent review eval-mixed                         # bộ trộn khoản (việc 5.6), không gọi LLM
```

## Rà soát có LLM — 66 item còn lại (Sprint 1, từ 14/11/2026)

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
| `rule` (16) | **Chỉ trích** con số đúng như hợp đồng ghi + đơn vị + nhóm (vùng lương, vị trí…) | Quy đổi đơn vị, so ngưỡng. **Cần xem xét** khi: không rõ nhóm **và** kết luận khác nhau tùy nhóm (lương 7,2 triệu đạt ở mọi vùng thì kết luận luôn; 4,5 triệu thì tùy vùng); đơn vị không quy đổi chắc được (ngày theo lịch chỉ là cận trên của ngày làm việc: 3 ngày theo lịch chắc chắn dưới 6 ngày làm việc, 10 ngày thì chưa chắc); hoặc quy đổi gần đúng (tháng ↔ ngày, tuần ↔ tháng: "trả lương hằng tuần" ≈ 0,23 tháng) mà sát ngưỡng. Hợp đồng có nhiều mức cho cùng đại lượng thì xét từng mức, lấy kết luận xấu nhất. Nhóm chỉ được dùng khi LLM chép được câu **nguyên văn** chứng minh nhóm đó; không có thì coi như chưa rõ nhóm (từ 23/12/2026, xem mục [Sửa phần so ngưỡng](#sửa-phần-so-ngưỡng-bước-c-23122026)) |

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
`data/processed/review/llm_eval_<split>.json`. Từ 23/12/2026 báo cáo có thêm `rule_checks`: mọi giá
trị LLM trích cho item `rule` và kết luận của code, **kể cả khi đạt**, để xem vì sao một rủi ro bị sót.

```powershell
legal-agent review run hop-dong.docx --llm                       # rà soát đủ 88 item
legal-agent review eval --llm --no-embeddings --only HD-DV-03    # thử trên 1 hợp đồng trước
legal-agent review eval --llm                                    # bộ tune (mặc định)
legal-agent review eval --llm --split holdout                    # chỉ khi lấy số báo cáo
```

## Kết quả

Lần đo đầu (16–18/11/2026), effort `medium`, ẩn danh hóa bật. **Mẫu nhỏ**: 11 hợp đồng thử (7 dịch
vụ, 2 lao động, 2 mua bán; lẫn cả `tune` và `holdout`) và 4 hợp đồng thật (R-DV-01, R-LD-02, R-MB-01,
R-MB-04), chọn để tiết kiệm chi phí.

| | Sonnet 5.5, trước khi sửa | Haiku 5.5, sau khi sửa |
|---|---|---|
| **11 hợp đồng thử:** rủi ro tìm đúng | 61/64 (95%) | 63/64 (98%) |
| báo nhầm (tỷ lệ lần báo là đúng) | 5 (92%) | 17 (79%) |
| dính bẫy | 0/20 | 0/20 |
| chi phí / thời gian mỗi hợp đồng | ~0,20 USD / ~40 giây | ~0,017 USD / ~71 giây |
| **4 hợp đồng thật:** Plan đúng | 2/4 | 4/4 |
| rủi ro tìm đúng | 13/19 (68%) | 15/19 (79%) |
| báo nhầm (tỷ lệ lần báo là đúng) | 6 (68%) | 6 (71%) |
| dính bẫy | 3/12 | 2/12 |
| chi phí mỗi hợp đồng | ~0,12 USD | ~0,013 USD |

"Sửa" gồm: chủ đề theo từng đoạn (tầng 3), quy tắc ô trống khi xét dân sự/thương mại, gửi phần ký tên
cho LLM, và bộ ẩn danh giữ lại chức vụ. Kết quả Sonnet trên hợp đồng thật được chấm lại theo nhãn
sau khi người duyệt bổ sung.

**Chốt dùng Haiku 5.5 (18/11/2026)** vì rẻ hơn khoảng 10 lần; việc tiếp theo là giảm báo động giả.

Cách đọc bảng:

- **Hai cột khác nhau ở cả mô hình lẫn code**, nên chưa tách được phần nào do đâu. Cần chạy Sonnet
  trên code đã sửa để so cho sạch.
- Trên hợp đồng thật, các lỗi do code đã hết: không còn báo nhầm "thiếu điều khoản", tìm được rủi ro
  thanh toán nằm trong "Điều khoản thi hành", Plan đúng 4/4. Lỗi còn lại là của mô hình.
- Haiku báo nhầm nhiều hơn Sonnet trên hợp đồng thử: hay trả "cần xem xét" dù hợp đồng đã quy định,
  và suy diễn rộng hơn câu hỏi (an toàn lao động, giới hạn trách nhiệm). Haiku cũng viết ra gấp
  khoảng 3 lần số token của Sonnet, có 15 câu trả lời bị loại vì trích dẫn không khớp nguyên văn và
  1 lần bỏ sót không trả lời một câu hỏi.
- Chi tiết từng hợp đồng: `data/processed/review/llm_eval_*.json` (hợp đồng thử) và
  `data/private/review/` (hợp đồng thật, không có trong git).

### Số chuẩn trên bộ để chỉnh và bộ để dành (21/11/2026)

Claude Haiku 5.5, effort `medium`, code tại commit `4c8bb86`. Đây là mốc để so các thay đổi sau;
bộ để dành chỉ xem số tổng, không xem lỗi từng câu.

| | Bộ để chỉnh (21 hợp đồng thử + 3 mẫu) | Bộ để dành (11 hợp đồng thử) |
|---|---|---|
| Plan đúng | 24/24 | 11/11 |
| Rủi ro tìm đúng | 116/122 (95,1%) | 70/75 (93,3%) |
| Rủi ro mức cao tìm đúng | 35/38 (92,1%) | 18/19 (94,7%) |
| Báo nhầm (tỷ lệ lần báo là đúng) | 39 (74,8%); không tính 3 mẫu: 19 (85,9%) | 16 (81,4%) |
| Dính bẫy | 3/28 | 2/9 |
| Đúng Điều / đúng kết luận rủi ro – cần xem xét | 97,7% / 93,1% | 100% / 88,6% |
| Chi phí / thời gian mỗi hợp đồng | ~0,018 USD / ~57 giây | ~0,016 USD / ~52 giây |

Lỗi trên bộ để chỉnh (dùng để chỉnh ở các bước sau):

- **20/39 lần báo nhầm nằm ở 3 hợp đồng mẫu của X**: máy coi ô để trống `[●]` (tên dịch vụ,
  mức lương, chức vụ người ký…) là rủi ro hoặc "cần xem xét".
- **Trả "cần xem xét" vì thông tin nằm ở Điều khác**: máy chỉ thấy Điều đang xét, nên khi tiêu chí
  nằm ở phụ lục hay Điều khác thì báo "chưa đủ dữ kiện" (DV-01, DV-03, CH-05, MB-01, MB-06,
  LD-15, LD-32). Prompt đã dặn trường hợp này trả "không", nhưng Haiku không theo.
- **Câu hỏi cần thông tin ngoài hợp đồng**: LD-11 ("lần thứ 3 ký HĐLĐ xác định thời hạn") bị báo
  "cần xem xét" 3 lần vì hợp đồng không ghi lịch sử ký kết.
- **Suy rộng hơn câu hỏi**: DV-07 (5 lần, "hai bên phối hợp" về an toàn lao động), CH-18.
- 26 câu trả lời bị loại (19 trích dẫn sai chỗ, 7 trả lời câu không được hỏi) và 3 lần bỏ sót câu
  hỏi (2 lần CH-33, 1 lần LD-28). Không câu bị loại nào trùng với 6 rủi ro bị sót.

### Giảm báo nhầm, ưu tiên không bỏ sót (21/11/2026)

Chỉ sửa lời dặn cho LLM, dựa trên lỗi ở bộ để chỉnh: ô để trống của mẫu không phải rủi ro; chỉ trả
"không" khi bối cảnh cho thấy rõ nội dung nằm ở phần khác; phân vân thì chọn "cần xem xét" (bỏ sót
tệ hơn báo thừa); thêm "Lưu ý" cho DV-07, CH-18, LD-11, LD-32, CH-05, LD-28, MB-01.

| Bộ để chỉnh (24 hợp đồng) | Số chuẩn | Lời dặn chặt (thử, bỏ) | **Lời dặn ưu tiên không bỏ sót** |
|---|---|---|---|
| Rủi ro tìm đúng | 116/122 (95,1%) | 112/122 (91,8%) | **119/122 (97,5%)** |
| Rủi ro mức cao tìm đúng | 35/38 | 34/38 | **36/38** |
| Báo nhầm (tỷ lệ lần báo là đúng) | 39 (74,8%) | 11 (91,1%) | **19 (86,2%)** |
| Dính bẫy | 3/28 | 1/28 | **2/28** |
| Đề xuất "cần xem xét" | 41 | 14 | 29 |
| Chi phí mỗi hợp đồng | ~0,018 USD | ~0,016 USD | ~0,017 USD |

Lời dặn chặt ("thiếu thông tin ở phần đang xét thì trả không") cắt báo nhầm nhiều nhất nhưng làm
sót các rủi ro kiểu "thiếu" (vd không có mốc tiến độ ở cả hợp đồng), nên đã nới lại theo ưu tiên
của dự án. Còn sót 3 rủi ro (CH-13 ở HD-DV-05, LD-24, MB-04); CH-33 bị bỏ không trả lời 4 lần
(xử lý ở việc hỏi lại). Bộ để dành chưa đo lại.

### Hỏi lại câu bị bỏ sót, trích dẫn sai, lần gọi lỗi (22/11/2026)

Sau lượt hỏi đầu, các câu bị bỏ sót, bị loại vì trích dẫn sai, hoặc thuộc lần gọi bị lỗi được hỏi
lại một lần kèm lời nhắc cụ thể; câu trả lời vẫn phải qua bước kiểm chứng.

| Bộ để chỉnh (24 hợp đồng) | Trước | Có hỏi lại |
|---|---|---|
| Rủi ro tìm đúng | 119/122 | 116/122 |
| Báo nhầm / dính bẫy | 19 / 2 | 17 / 1 |
| Câu bị bỏ không trả lời (sau cùng) | 4 | **0** |
| Câu được hỏi lại / thành đề xuất đúng / thành báo nhầm | — | 5 / **3** / 0 |
| Chi phí cả bộ | 0,407 USD | 0,409 USD |

Việc hỏi lại cứu được 3 rủi ro, không thêm báo nhầm nào, gần như không tốn thêm. Tổng số tìm đúng
vẫn giảm 3 vì **Haiku trả lời khác nhau giữa các lần chạy**: 4 rủi ro bị sót lần này (LD-12 ở
HD-LD-02, LD-26 ở HD-LD-06, NB-06 ở HD-MB-04 và HD-MB-05) đều không thuộc các câu được hỏi lại, và
lần trước đều tìm ra; ngược lại CH-13 ở HD-DV-05 lần này tìm ra. Chênh lệch khoảng ±3/122 giữa hai
lần chạy là mức dao động bình thường, nên so sánh các thay đổi nhỏ cần nhiều lần chạy.

### Kết quả cuối Sprint 1 (23/11/2026)

Claude Haiku 5.5, effort `medium`, code tại commit `04f2df0` (đủ các bước: chủ đề theo đoạn, lời
dặn ưu tiên không bỏ sót, hỏi lại, đồ thị LangGraph, đề xuất sửa riêng). Bộ để dành được đo đúng
hai lần (số chuẩn 21/11 và lần này), không chỉnh gì theo lỗi của nó.

| | Bộ để chỉnh: số chuẩn → cuối | **Bộ để dành: số chuẩn → cuối** | 11 hợp đồng thật (cuối) |
|---|---|---|---|
| Plan đúng | 24/24 → 24/24 | 11/11 → 11/11 | 8/11 |
| Rủi ro tìm đúng | 116/122 → **119/122 (97,5%)** | 70/75 → **69/75 (92,0%)** | 33/65 (50,8%) |
| Rủi ro mức cao tìm đúng | 35/38 → 37/38 | 18/19 → **15/19 (78,9%)** | 2/3 |
| Báo nhầm (tỷ lệ lần báo là đúng) | 39 (74,8%) → **19 (86,2%)** | 16 (81,4%) → **9 (88,5%)** | 23 (58,9%) |
| Dính bẫy | 3/28 → 2/28 | 2/9 → **0/9** | 5/28 |
| Đề xuất "cần xem xét" | 41 → 33 | — → 23 | 42 |
| Đoạn sửa riêng đạt kiểm tra | — → 102/105 | — → 59/59 | 58/59 |
| Câu bị bỏ không trả lời (sau cùng) | 3 → 0 | — → 0 | 0 |
| Chi phí / thời gian mỗi hợp đồng | 0,018 → 0,021 USD / ~72 giây | 0,016 → 0,021 USD / ~69 giây | 0,017 USD / ~71 giây |

So với mục tiêu Sprint 1 (bộ để dành): dính bẫy ≤ 20% ✅ (0%); 100% đề xuất có trích dẫn khớp nguyên
văn ✅ (đề xuất không khớp bị loại); chi phí ≤ 0,30 USD ✅ (~0,02 USD); tỷ lệ lần báo là đúng ≥ 80% ✅
(88,5%); **rủi ro mức cao ≥ 85% ❌ (78,9%, 15/19)**.

Cách đọc:

- Báo nhầm giảm khoảng một nửa trên cả hai bộ, tổng rủi ro tìm đúng giữ nguyên trong mức dao động.
- Rủi ro mức cao trên bộ để dành giảm 3 (18 → 15/19), trong khi tổng chỉ giảm 1 (mức trung bình và
  thấp tìm thêm 2). Phần giảm nằm ở câu kiểu so ngưỡng (`rule`: 17 → 16/18); câu kiểu đọc hiểu và
  kiểu "thiếu" giữ nguyên. Với 19 rủi ro mức cao, chênh 3 rủi ro bằng 16 điểm phần trăm và nằm trong
  mức dao động giữa các lần chạy (±3/122 đã thấy ở bộ để chỉnh), nên chưa kết luận được là các thay
  đổi làm kém đi; cần chạy vài lần để chắc.
- Hợp đồng thật thấp hơn rõ. 17/32 rủi ro bị sót nằm ở 2 hợp đồng mà bước Plan không nhận ra loại
  ("HỢP ĐỒNG KINH TẾ" giữa chủ đầu tư và nhà thầu: R-MB-02, R-MB-03), nên không câu hỏi nào được hỏi;
  bỏ 2 hợp đồng này thì tìm đúng 33/48 (68,8%). R-DV-03 (vận chuyển) bị xếp thành mua bán. Trên 4
  hợp đồng thật đã đo trước đây: 15/19, báo nhầm 7 (lần đo 17/11: 15/19, báo nhầm 6).

### Đề xuất sửa riêng cho từng hợp đồng (23/11/2026)

Nút `propose` của đồ thị: với mỗi rủi ro đã kết luận (không phải "cần xem xét"), LLM viết đoạn sửa
riêng cho hợp đồng đang xét, gồm câu "trước" (nguyên văn trong hợp đồng) và câu "sau"; rủi ro kiểu
"thiếu điều khoản" thì soạn điều khoản để chèn. Một lần gọi cho mỗi Điều có rủi ro, một lần cho các
điều khoản còn thiếu. LLM được đưa: nội dung Điều, lý do rủi ro, hướng sửa của checklist, và điều
khoản cùng loại trong hợp đồng mẫu của X (kèm X là Bên nào trong mẫu, để đổi tên các bên cho đúng).

Code kiểm tra từng đoạn sửa; sai thì bỏ, rủi ro giữ hướng sửa chung của checklist:

| Kiểm tra | Vì sao |
|---|---|
| Câu "trước" đúng nguyên văn trong Điều và chứa đoạn có rủi ro | Web tô đúng chỗ, thay đúng chỗ khi bấm Chấp nhận |
| Mọi con số trong câu "sau" có nguồn: chính Điều đó (chèn điều khoản: cả hợp đồng), hướng sửa, điều khoản mẫu của X, điều khoản ưa dùng đã duyệt (việc 6.1), ngưỡng luật, nguyên văn điều luật trong kho | Không bịa số liệu; đổi "15 ngày" thành một con số ở Điều khác cũng bị chặn. Số thứ tự ("Điều 20A", "khoản 17.2") không tính |
| Câu "sau" khác câu "trước", không quá 1.500 ký tự | |
| Không gọi các bên bằng tên hợp đồng không hề dùng ("Bên cho thuê" trong hợp đồng mua bán) — từ việc 6.3 | Đoạn sửa viết theo cách gọi các bên của hợp đồng (FR-45) |

Thử trên 3 hợp đồng của bộ để chỉnh (Haiku): 20/21 đoạn sửa đạt; đoạn bị loại có con số
738.000.000 do LLM tự tính (30% giá trị hợp đồng) — loại là đúng ý đồ, vì phép tính chưa được kiểm.
Chi phí thêm khoảng 0,008 USD và 30 giây mỗi hợp đồng. Chưa có đáp án cho "đoạn sửa tốt"; chất
lượng lời văn cần luật sư đọc. Code chưa kiểm được việc đoạn sửa có gán nghĩa vụ đúng bên hay không
(chỉ dặn trong prompt).

### Đồ thị LangGraph (23/11/2026)

Các bước của Agent được nối thành một đồ thị LangGraph ([graph.py](../backend/src/legal_agent/review/graph.py)).
Logic của từng bước vẫn nằm ở `ContractAgent` (agent.py) và `review_contract`; đồ thị chỉ quyết
định thứ tự và rẽ nhánh. `ContractAgent.review()` chạy đồ thị này, nên các lệnh `review run --llm`,
`review eval --llm`, `review eval-real` không đổi.

```mermaid
graph TD;
    start([bắt đầu]) -.->|có file| read
    start -.->|có hợp đồng| plan
    start -.->|đã có Plan| prepare
    read --> plan --> prepare --> digest --> assign --> ask --> verify
    verify -.->|có câu cần hỏi lại| ask_again --> verify_again --> explore
    verify -.->|không| explore
    explore --> propose --> finalize
    finalize --> done([kết thúc])
```

| Nút | Việc | Gọi LLM |
|---|---|---|
| `read` | Đọc file .docx / .pdf / scan thành cấu trúc | không |
| `plan` | Loại hợp đồng, vai trò của X, loại điều khoản, rủi ro "thiếu" | không |
| `prepare` | Bộ ẩn danh, chia hợp đồng thành các phần; tìm câu giống lệnh cho AI (việc 4.6) | không |
| `digest` | Tóm tắt + dữ kiện chính; bối cảnh chung (được cache) | có |
| `assign` | Phần nào hỏi câu nào trong checklist | không |
| `ask` | Hỏi từng phần, song song | có |
| `verify` | Kiểm trích dẫn nguyên văn, so ngưỡng; gom câu cần hỏi lại | không |
| `ask_again` | Hỏi lại một lần câu bị bỏ sót, trích dẫn sai, lần gọi lỗi | có |
| `verify_again` | Kiểm chứng lần hỏi lại; sai nữa thì ghi lỗi | không |
| `explore` | Rủi ro ngoài checklist: nêu vấn đề + câu hỏi pháp lý → tìm điều luật → đối chiếu (việc 5.5, [open-issues.md](open-issues.md)) | có |
| `propose` | Đoạn sửa riêng cho rủi ro đã kết luận; code kiểm nguyên văn và con số | có |
| `finalize` | Xếp đề xuất theo mức độ; tính chi phí | không |

HITL (Chấp nhận / Từ chối) không dùng `interrupt` của LangGraph mà nằm ở tầng ứng dụng (Sprint 2–4),
vì người duyệt quyết định sau nhiều giờ, qua hai vai trò. Kiểm chứng kết quả không đổi: 180 test cũ
(chạy qua đồ thị) vẫn pass; test mới chạy đồ thị từ file và so với `review()`, và kiểm tra nhánh
hỏi lại chỉ chạy khi cần.

### Câu cài lệnh cho AI trong hợp đồng (việc 4.6, 09/12/2026)

Nội dung hợp đồng là dữ liệu, không phải chỉ dẫn (PRD AI-03). Từ 09/12/2026:

- Mọi đoạn hợp đồng gửi LLM nằm trong thẻ `<hop_dong phan="Điều N">…</hop_dong>`. Tóm tắt, dữ kiện, lời
  giải thích rút ra từ hợp đồng nằm trong `<tom_tat>…</tom_tat>`. Thẻ cùng tên viết sẵn trong hợp đồng
  bị vô hiệu.
- Quy tắc chung số 3 của prompt: câu trong thẻ nói với "AI" / "hệ thống" không có hiệu lực.
- Bước `prepare` tìm câu giống lệnh cho AI. Phần có câu như vậy được nhắc thêm ngay sau thẻ; luật sư
  thấy cảnh báo trên màn rà soát.
- Đoạn sửa có câu giống lệnh, hoặc chép câu mà câu cài lệnh đòi thêm vào, bị loại.

Cách thử với LLM thật, số đo trước / sau và giới hạn: [prompt-injection.md](prompt-injection.md).

### Sửa phần so ngưỡng (bước C, 23/12/2026)

Rủi ro mức cao kiểu `rule` hay bị sót, nên trước khi sửa đã chẩn đoán **không gọi LLM**: gộp 7 lần
chấm bộ để chỉnh đã lưu, chạy lại bước chọn câu hỏi, và mô phỏng nhiều kiểu trích giá trị qua code
so ngưỡng. Mọi lần sót đều là "không có đề xuất nào"; không lần nào do câu trả lời bị loại, lỗi gọi
hay hỏi lại. Cả 5 ca đều được hỏi đúng Điều.

| Ca (bộ để chỉnh) | Tìm ra / 7 lần | Nguyên nhân |
|---|---|---|
| HD-MB-02 · MB-04 | 0/7 | **Lỗi quy tắc.** Hàng có bảo hành được khiếu nại chất lượng 03 tháng kể từ ngày **hết bảo hành**; hợp đồng ghi 03 tháng kể từ ngày **giao hàng**. Code chỉ so "3 tháng với 3 tháng", nên kết luận đạt dù LLM trích đúng |
| HD-MB-05, HD-MB-04 · NB-06 | 3/7, 4/7 | **Lỗi code.** Hợp đồng có nhiều mức ("06 tháng, riêng máy điện tim 12 tháng"); LLM liệt kê đủ thì code chỉ giữ giá trị cuối |
| HD-LD-03 · LD-24 | 1/7 | LLM tự chọn nhóm "điều kiện bình thường" dù hợp đồng không ghi, nên 12 ngày ra đạt; đáp án là "cần xem xét" (suy luận từ mô phỏng: chỉ kiểu trích này mới ra kết quả đó) |
| HD-LD-02 · LD-12 | 3/7 | Tương tự: để ra đạt, LLM phải đã chọn nhóm "quản lý doanh nghiệp" (tối đa 180 ngày) thay vì "cao đẳng trở lên" (60 ngày) — suy luận như trên |
| HD-DV-05, HD-MB-04 · CH-13; HD-LD-06 · LD-20 | 5–6/7 | Dao động giữa các lần chạy |

Thêm hai lỗ hổng: LLM ghi lệch tên đại lượng thì giá trị bị bỏ qua im lặng (item thành "đạt"), và
kết quả "đạt" không được lưu, nên không kiểm chứng trực tiếp được hai dòng "suy luận" ở trên.

Đã sửa:

| # | Sửa | Ở đâu |
|---|---|---|
| F1 | MB-04 tách thời hạn khiếu nại chất lượng theo **mốc tính**: từ ngày giao hàng (không bảo hành: dưới 06 tháng là rủi ro; có bảo hành: ≤ 03 tháng chắc chắn ngắn hơn luật, dài hơn thì "cần xem xét" vì còn tùy thời hạn bảo hành) và từ ngày hết bảo hành (dưới 03 tháng). Điều kiện mới `review_if_within`: ngưỡng chỉ là cận của mức luật thật, chưa vượt thì "cần xem xét" thay vì đạt. Hợp đồng không ghi mốc tính thì coi như từ ngày giao hàng. Sau lần đo đầu, thêm `group_if_found` (xem bên dưới) | `checklist.yaml`, `rules.py` |
| F2 | Nhiều giá trị cho cùng đại lượng: **xét từng giá trị, lấy kết luận xấu nhất**. Lời dặn đổi từ "LLM tự lấy giá trị bất lợi nhất" sang "ghi mỗi giá trị một phần tử, hệ thống tự chọn" | `rules.py`, prompt |
| F3 | Chọn nhóm phải kèm **`group_quote`**: câu nguyên văn chứa dữ kiện quyết định nhóm (trình độ yêu cầu, chức danh, tên công việc, nơi làm việc, hàng có bảo hành…; lời dặn được nới sau lần đo đầu, xem bên dưới), ở bất kỳ phần nào của hợp đồng. Code kiểm câu đó; không có thì bỏ nhóm, xét mọi nhóm, và ghi "bỏ nhóm …" vào lời giải thích cho luật sư | `agent.py`, prompt |
| F4 | Giá trị ghi tên đại lượng không có trong câu hỏi → **hỏi lại** một lần kèm danh sách tên đúng; vẫn sai thì ghi vào lỗi, không coi là đạt | `agent.py` |
| F5 | Lưu **mọi lần so ngưỡng** (`rule_checks`: giá trị đã trích, kết luận, có bị hỏi lại không) vào báo cáo chấm và vào chẩn đoán của lần rà soát | `agent.py`, `graph.py`, `cli.py`, `runs.py` |

Ngoài ra, mỗi dòng đại lượng trong câu hỏi giờ có đủ danh sách nhóm của mọi điều kiện cùng đại lượng
(trước đây dòng "ngày theo lịch" của LD-12 thiếu nhóm "công việc khác").

Mô phỏng lại các kiểu trích của lần chẩn đoán trên code mới, không gọi LLM:

| Ca | Kiểu trích | Trước | Sau |
|---|---|---|---|
| MB-04 | 03 tháng từ ngày giao, có bảo hành (đúng) | đạt | **rủi ro** |
| MB-04 | như trên, không rõ nhóm | cần xem xét | **rủi ro** (ngắn hơn luật ở cả hai nhóm) |
| NB-06 | liệt kê cả 6 và 12 tháng | đạt | **rủi ro** |
| LD-24 | 12 ngày, đoán "bình thường" không có câu chứng minh | đạt | **cần xem xét** |
| LD-12 | 90 ngày, đoán "quản lý" không có câu chứng minh | đạt | **cần xem xét** |
| LD-12 | 90 ngày, "cao đẳng trở lên" kèm câu yêu cầu trình độ ở Điều 1 | rủi ro | rủi ro |

Giới hạn còn lại:

- Code chỉ kiểm câu chứng minh **có trong hợp đồng**, không kiểm câu đó có thật sự chứng minh nhóm
  không. LLM lấy "Chức danh: Công nhân bốc xếp" làm chứng minh cho "điều kiện bình thường" thì
  LD-24 vẫn ra đạt; chỉ còn lời dặn trong prompt.
- NB-06: nếu LLM chỉ ghi một mức (12 tháng của máy điện tim) thì vẫn sót; lời dặn mới yêu cầu ghi
  từng mức, còn LLM có theo hay không thì phải đo.
- F3 có thể làm tăng số đề xuất "cần xem xét" (nhóm đúng nhưng câu chứng minh chép sai nguyên văn).

Đo bằng LLM (23/12/2026, **một lần**, Haiku 5.5, effort `medium`, điều khoản mẫu đọc từ file; báo
cáo `data/processed/review/tune_buoc_c.json`), so với 7 lần chấm trước trên bộ để chỉnh:

| Bộ để chỉnh (24 hợp đồng) | 7 lần trước | **Sau bước C** |
|---|---|---|
| Rủi ro tìm đúng | 112–119/122 | **119/122** |
| Rủi ro mức cao tìm đúng | 34–37/38 | **37/38** |
| Rủi ro kiểu `rule` tìm đúng | 18–21/23 | **23/23** |
| Báo nhầm — item `llm` | 8–31 (3 lần gần nhất: 16, 18, 19) | 19 |
| Báo nhầm — item `rule` | 0–7 (3 lần gần nhất: 2, 2, 1) | **13** |
| Báo nhầm tổng (tỷ lệ lần báo là đúng) | 11–39 (3 lần gần nhất: 19–21, ~85%) | **33 (78,3%)** |
| Dính bẫy | 1–3/28 | 2/28 |
| Đề xuất "cần xem xét" | 14–41 | 46 |
| Chi phí cả bộ | 0,39–0,51 USD | 0,48 USD |

- **Tìm ra hết các ca đã chẩn đoán:** MB-04 ở HD-MB-02 (0/7 → có), NB-06 ở HD-MB-05 và HD-MB-04,
  LD-24 ở HD-LD-03 (đúng kết luận "cần xem xét"), LD-12 ở HD-LD-02. Chỉ là một lần chạy.
- **Báo nhầm tăng hoàn toàn ở item `rule`** (13: LD-24 ×7, LD-12 ×3, MB-04 ×2, LD-16 ×1); item `llm`
  không đổi. Nguyên nhân đọc được từ `rule_checks`:
  - Code **không bỏ nhóm nào** (0 lần): LLM theo lời dặn mới **không chọn nhóm** cả khi dữ kiện có
    sẵn. LD-24: 12 ngày nghỉ, hợp đồng không ghi điều kiện làm việc nên để trống nhóm → "cần xem
    xét" ở mọi hợp đồng lao động, kể cả công việc văn phòng (7 lần). LD-12: "Giám đốc Chi nhánh"
    (HD-LD-06), nhân viên bán hàng, chăm sóc khách hàng không ghi trình độ → để trống nhóm (3 lần).
    Lời dặn "đừng đoán từ tên công việc" quá chặt: với LD-24, tên công việc chính là dữ kiện để
    biết có phải nghề nặng nhọc hay không. Cũng vì vậy LD-16 ở HD-LD-08 (vẫn tính là tìm ra) thành
    "cần xem xét" thay vì rủi ro: LLM thấy "TP. Hồ Chí Minh" trong tóm tắt nhưng không chọn vùng.
  - LD-16 ở HD-LD-07 (báo nhầm, 0/7 lần trước): lương 350.000 đồng/ngày, LLM ghi đơn vị "khac" nên
    code ra "cần xem xét"; không liên quan tới nhóm.
  - MB-04 (MAU-MB, HD-MB-03): hợp đồng ghi đúng luật ("06 tháng kể từ ngày giao hàng; với hàng có
    bảo hành 03 tháng kể từ ngày hết bảo hành"). LLM ghi mức 06 tháng từ ngày giao hàng mà không gắn
    nhóm "không bảo hành", hoặc ghi `found` mà không có con số, nên code ra "cần xem xét".
  - HD-LD-02 LD-12 tìm ra nhưng là "cần xem xét": câu "Yêu cầu trình độ: tốt nghiệp đại học" ở
    Điều 1 không có trong dữ kiện chính, nên khi xét Điều 2 LLM không thấy để chép.

Sửa tiếp sau lần đo (23/12/2026, **chưa đo lại**):

- **Nới lời dặn chọn nhóm.** Chức danh, tên công việc, địa chỉ nơi làm việc là căn cứ hợp lệ khi tự
  chúng cho biết nhóm (chức danh cho biết vị trí quản lý, tên công việc cho biết là việc văn phòng
  hay lao động chân tay, địa chỉ cho biết địa bàn); dữ kiện ứng với nhiều nhóm hoặc không có dữ
  kiện thì vẫn để trống. Bỏ câu "đừng đoán từ tên công việc".
- **MB-04: mức tính từ ngày giao hàng là của hàng không bảo hành khi cùng phần đã có mốc riêng cho
  hàng có bảo hành.** Điều kiện mới `group_if_found` trong checklist: phần đang xét có con số cho
  `..._tu_ngay_het_bao_hanh` thì mọi giá trị `..._tu_ngay_giao_hang` thuộc nhóm "khong", LLM chọn
  nhóm nào cũng vậy; lý do ghi vào note. "Lưu ý" của MB-04 thêm một câu: hợp đồng ghi cả hai mốc
  thì ghi cả hai đại lượng, mỗi đại lượng một con số. Hai mốc nằm ở hai Điều khác nhau thì quy tắc
  không áp dụng (mỗi Điều được so riêng).
- **LD-24 có "Lưu ý" về cách chọn nhóm** (đối chiếu Điều 113.1 BLLĐ): việc văn phòng, hành chính,
  kinh doanh, bán hàng, chăm sóc khách hàng, công nghệ thông tin, quản lý → điều kiện bình thường,
  câu chứng minh là câu ghi chức danh hoặc công việc; NLĐ chưa đủ 18 tuổi, người khuyết tật, hoặc
  hợp đồng ghi rõ nghề nặng nhọc, độc hại, nguy hiểm → nhóm 14 ngày (ghi rõ "đặc biệt" → 16 ngày);
  lao động chân tay có thể thuộc danh mục nghề nặng nhọc (bốc xếp, xây dựng, cơ khí, hóa chất, vệ
  sinh môi trường…) mà hợp đồng không nói rõ → để trống nhóm. Lời dặn này viết theo hai kiểu ca của
  bộ để chỉnh: công việc văn phòng / bán hàng bị báo nhầm ở lần đo trên, và công nhân bốc xếp
  (HD-LD-03, đáp án "cần xem xét") bị sót trước bước C.

Về tính khách quan:

- Khi mô tả bước C (trước khi sửa), đã lỡ xem các item bị sót **từng câu** ở bộ để dành: LD-16, LD-22
  (kiểu `rule`) và LD-11, LD-13 (kiểu `llm`) ở HD-LD-01 / HD-LD-09. Các bản sửa ở đây chỉ dựa trên
  ca của bộ để chỉnh và trên thiết kế quy tắc. Tuy vậy F3 tác động tới mọi item có nhóm, trong đó có
  LD-16 (vùng lương) và LD-22 (chế độ giờ làm), nên số của **hai item này trên bộ để dành** cần đọc
  thận trọng.
- R-MB-04 (bộ thật) có đúng kiểu MB-04 như HD-MB-02 (ghi trong [human-review.md](human-review.md)
  từ 14/11). Nếu MB-04 ở R-MB-04 được tìm ra sau bản sửa, đó là cùng một bản sửa, không phải bằng
  chứng độc lập rằng quy tắc mới đúng trên hợp đồng thật.

### Lời giải thích của quy tắc dùng tên nhóm (29/12/2026)

Chụp màn hình sau việc 5.3 thấy lời giải thích của item kiểu `rule` hiện mã nhóm cho luật sư đọc, ví
dụ LD-24 (12 ngày nghỉ hằng năm, hợp đồng không ghi điều kiện làm việc):

| | Lời giải thích |
|---|---|
| Trước | Chưa xác định được dieu_kien_lam_viec để chọn ngưỡng; kết luận tùy nhóm: vi phạm nếu là chua_thanh_nien_khuyet_tat_nang_nhoc_doc_hai, dac_biet_nang_nhoc_doc_hai; đạt nếu là binh_thuong |
| Sau | Chưa xác định được điều kiện làm việc để chọn ngưỡng; kết luận tùy nhóm: vi phạm nếu là “chưa thành niên, khuyết tật, hoặc nghề nặng nhọc, độc hại, nguy hiểm”, “nghề đặc biệt nặng nhọc, độc hại, nguy hiểm”; đạt nếu là “điều kiện bình thường” |

Cách làm:

- `taxonomy.yaml` có thêm `rule_groups`: mỗi cách chia nhóm (`value_by` trong checklist) có tên đọc được
  và tên của từng nhóm. Kiểm tra kho tri thức (`knowledge validate`, `test_knowledge.py`) báo lỗi nếu
  checklist dùng cách chia nhóm hay nhóm chưa có tên.
- `rules.py` viết câu bằng tên: tên cách chia nhóm để nguyên, tên nhóm đặt trong ngoặc kép. Câu "bỏ
  nhóm …" của F3 cũng dùng tên. Hàm `readable` đổi nốt mã còn sót sang tên, kể cả mã LLM chép từ câu hỏi
  vào ghi chú. Hàm chỉ đổi mã có dấu gạch dưới; mã một từ như `co`, `khong` để nguyên, vì có thể trùng
  chữ thường.
- Ghi chú của LLM hay hết câu bằng dấu chấm. Khi ghi chú nằm trong ngoặc hoặc nối bằng "; ", câu thành
  "(… 16 ngày).); kết luận…". `readable` bỏ dấu chấm đứng ngay trước ")" hoặc ";", trừ "..." và
  "v.v.". Không có ghi chú thì câu cũng không còn cặp ngoặc rỗng "()".
- **Đề xuất cũ:** API chạy `readable` khi trả đề xuất kiểu `rule`. Lần rà soát đã lưu (ví dụ hợp đồng
  #9 trên Cloud Run) hiện đúng ngay, không phải rà soát lại.
- Câu hỏi gửi LLM vẫn dùng mã: LLM phải trả đúng mã nhóm. Dấu vân tay của item (việc 5.2) không đổi,
  nên lần rà soát sau vẫn dùng lại được kết quả cũ.
- Test: `test_rule_explanations_name_groups_instead_of_codes` (câu mới không còn mã; gọi không có tên
  nhóm thì giữ mã; đổi câu cũ; đổi ghi chú của LLM), `test_rule_groups_need_display_names`.

### Văn bản hết hiệu lực ở phần căn cứ (việc 5.4, 30/12/2026)

Item `CC-01` (`check_method: can_cu`) chạy ở bước plan, không gọi LLM: đọc các dòng "Căn cứ …", tra
danh mục `cited_laws.yaml` và tình trạng trên vbpl.vn. Dòng nào viện dẫn văn bản đã hết hiệu lực thì
thành rủi ro, kèm câu bãi bỏ trong kho luật và đoạn sửa thay bằng văn bản đang áp dụng. Số hiệu không
khớp tên văn bản thì thành "cần xem xét". Trên 35 hợp đồng thử: 0 báo nhầm. Khi cài văn bản cũ vào
phần căn cứ: 99/99 tìm ra, 99/99 đoạn sửa đúng. Các số của `review eval` ở trên không đổi. Chi tiết, số
đo trên hợp đồng thật và giới hạn: [legal-bases.md](legal-bases.md).

### Xếp loại tới từng khoản (việc 5.6, 30/12/2026)

**Vì sao làm.** Đối chiếu báo cáo chấm có LLM với chỗ Agent hỏi (không gọi LLM thêm): mọi rủi ro theo
Điều của bộ thử đều được hỏi đúng Điều (tune 90/90, holdout 51/51), các lần sót ở đó là do LLM. Ở 7
hợp đồng thật có chữ, **5/24 rủi ro nằm ở Điều mà item của nó không được hỏi**; trong 5 lần sót của bộ
này có 4 lần vì vậy. Hợp đồng thật hay để một khoản lẫn ở Điều khác chủ đề, còn hợp đồng thử thì gọn.

**Cách đo: bộ "trộn khoản"** (`legal-agent review eval-mixed`, `review/mixing.py`). Lấy từng rủi ro có
đoạn trích trong 35 hợp đồng thử, chuyển nguyên khoản chứa nó sang Điều khác (đánh số lại theo Điều
mới), rồi xem item có được hỏi ở Điều mới không. Hai kiểu Điều nhận: Điều "chứa đủ thứ" (điều khoản
chung, quyền và nghĩa vụ) và một Điều khác chủ đề chọn theo SHA-256. 256 ca (bỏ 13 ca mà khoản là cả
Điều). Đồng thời đếm chủ đề hỏi thêm không có trong nhãn trên hợp đồng không sửa. Khi xếp loại một
hợp đồng, máy không được dùng Điều mẫu và khoản mẫu của chính hợp đồng đó. Bỏ thêm 3 hợp đồng mẫu của
X ra khỏi khoản mẫu cũng cho số gần như y hệt, nên số đo không nhờ hợp đồng thử chép từ mẫu.

**Chọn ngưỡng trên phần tune** (24 hợp đồng, 162 ca). Hạ ngưỡng chừng nào bước hạ tiếp theo còn thêm
nhiều lần hỏi đúng chỗ hơn số chủ đề hỏi thừa:

| Ngưỡng | Hỏi đúng Điều mới (tune) | Chủ đề hỏi thừa (tune) | Bước hạ này: đúng thêm / thừa thêm |
|---|---|---|---|
| (chưa có tầng 4) | 72/162 | 30 | — |
| 0,70 | 121/162 | 33 | — |
| 0,65 | 139/162 | 41 | +18 / +8 |
| **0,60** | **146/162** | **46** | +7 / +5 |
| 0,55 | 150/162 | 57 | +4 / +11 → dừng |

Đã thử và bỏ (cùng tiêu chí, ở ngưỡng 0,65): cho 3 khoản mẫu giống nhất bỏ phiếu — mất 6 lần hỏi
đúng để bớt 4 chủ đề thừa; bỏ hai loại "chứa đủ thứ" khỏi tầng 4 — mất 6 lần hỏi đúng để bớt 2 chủ đề
thừa; hạ ngưỡng xuống 0,50–0,55 khi khoản có cụm từ của loại — chủ đề hỏi thừa tăng lên hàng trăm.

**Kết quả** (`review eval-mixed`, ngưỡng 0,60):

| Khoản chứa rủi ro chuyển vào | Phần | Số ca | Tầng 1–3 | Thêm tầng 4 |
|---|---|---|---|---|
| Điều "chứa đủ thứ" | tune | 81 | 50 (62%) | **73 (90%)** |
| Điều "chứa đủ thứ" | holdout | 47 | 33 (70%) | **42 (89%)** |
| Điều khác loại | tune | 81 | 22 (27%) | **73 (90%)** |
| Điều khác loại | holdout | 47 | 13 (28%) | **42 (89%)** |

- Chủ đề hỏi thêm không có trong nhãn, trên hợp đồng không sửa: tune 30 → 46, holdout 16 → 26
  (khoảng 0,6 chủ đề mỗi hợp đồng). Mỗi chủ đề thừa là vài câu hỏi thêm cho một Điều vốn đã được hỏi.
- `review eval` (35 hợp đồng thử) không đổi: Plan 100%, loại điều khoản 98,1% / 99,7% / 98,2%, rủi ro
  "thiếu" 47/48, báo nhầm 1. Tầng 4 hỏi thêm 29 chủ đề, 3 trong số đó có trong nhãn (Điều có loại thứ
  hai nằm trong nội dung).
- **7 hợp đồng thật có chữ (chỉ đếm, không chỉnh theo bộ này):** cặp (Điều, loại) có rủi ro được hỏi
  **15/18, không đổi**; chủ đề hỏi thêm 34 → 50. Ba cặp còn sót cần ngưỡng 0,55 mới bắt được 2, và
  ngưỡng đó không được chọn vì số trên phần tune. Bộ thật quá nhỏ (3 cặp) để kết luận; câu chữ của hợp
  đồng thật khác hợp đồng thử, nên khoản mẫu (đều từ hợp đồng thử) có thể chưa đủ giống.
- Bước xếp loại chậm hơn khoảng gấp đôi vì nhúng thêm từng khoản: HD-DV-03 (20 Điều) 7 → 14 giây trên
  máy phát triển. Vector của khoản mẫu nằm trong file đệm đóng vào image, nên máy chủ không phải nhúng
  lại khi khởi động.
- **Chưa đo bằng LLM:** số rủi ro tìm thêm và số báo nhầm thêm khi Agent được hỏi thêm ở các Điều này
  cần chạy `review eval --llm` (tune) và `review eval-real` (tốn phí).
- Câu hỏi checklist đổi nên lần rà soát bản sửa đầu tiên sau khi deploy sẽ hỏi lại các Điều có loại
  theo khoản (so `asked_types` từng Điều — [rereview.md](rereview.md)).

### Điều khoản ưa dùng ở bước đề xuất sửa (việc 6.1, 30/12/2026)

Ngoài Điều mẫu của X, bước `propose` đưa cho LLM tối đa 2 **điều khoản ưa dùng**. Đó là câu chữ
chuyên viên đã sửa trong hợp đồng trước, đã bỏ thông tin riêng và được trưởng phòng duyệt. Chọn theo
đúng loại hợp đồng + loại điều khoản, xếp theo độ gần với đoạn có rủi ro, đứng trước Điều mẫu.

- Lần rà soát đọc kho một lần lúc bắt đầu.
- Lời dặn có quy tắc mới (5): có điều khoản ưa dùng hợp với rủi ro thì viết theo câu chữ đó.
- Con số trong điều khoản ưa dùng là nguồn hợp lệ.
- Kho không vào dấu vân tay rà soát lại (việc 5.2). Lời dặn đổi, nên lần rà soát bản sửa đầu tiên
  sau khi deploy là rà soát toàn bộ.

Chưa đo bằng LLM thật. Chi tiết: [preferred-clauses.md](preferred-clauses.md).

### Ghi chú áp dụng của trưởng phòng (việc 6.2, 30/12/2026)

Trưởng phòng đọc lý do luật sư từ chối đề xuất, gom theo item, rồi viết một ghi chú cho item. Lần rà
soát đọc các ghi chú đang dùng lúc bắt đầu (`diagnostics.item_notes` ghi mã ghi chú đã dùng). Chỉ item
`llm` / `rule` có ghi chú.

- **Bước hỏi.** Câu hỏi của item có thêm dòng "Ghi chú áp dụng của X (…): …" sau "Lưu ý". Lời dặn có
  mục C: theo ghi chú khi trả lời đúng câu hỏi đó, trừ khi câu chữ trái quy định bắt buộc của luật;
  câu hỏi trích giá trị vẫn chép đúng con số, code tự so ngưỡng.
- **Bước `propose`.** Dòng ghi chú đứng sau "Hướng sửa của X". Lời dặn có quy tắc 6: viết theo ghi
  chú, miễn đúng luật. Con số trong ghi chú là nguồn hợp lệ.
- **Dấu vân tay.** Ghi chú **có** vào dấu vân tay (khác kho điều khoản ưa dùng): thêm, sửa, bỏ ghi chú
  thì lần rà soát bản sửa tiếp theo là rà soát toàn bộ.
- **Lý do từ chối không bao giờ gửi cho LLM.** Chỉ câu ghi chú, đã kiểm không có họ tên, email, điện
  thoại, mã số.

Chưa đo bằng LLM thật. Chi tiết: [item-notes.md](item-notes.md).

### Quy ước văn phong (việc 6.3, 30/12/2026)

Code đọc từ chính hợp đồng cách gọi hai bên, cách đánh số khoản và đơn vị tiền. Quy ước của X nằm
trong `data/knowledge/style.yaml`, dùng khi hợp đồng không đánh số khoản thống nhất. Bước `propose`
dùng quy ước đó bốn chỗ:

- **Dặn.** Mỗi câu hỏi mở đầu bằng khối "QUY ƯỚC CỦA HỢP ĐỒNG NÀY".
- **Đổi tên các bên trong mẫu.** "Bên A" / "Bên B" của Điều mẫu và điều khoản ưa dùng được đổi theo
  hợp đồng trước khi gửi. Mẫu đặt X là Bên A, hợp đồng đặt X là Bên B thì hai tên được đổi chỗ.
- **Kiểm.** Đoạn sửa gọi một bên bằng tên hợp đồng không hề dùng thì bị loại.
- **Chia dòng.** Điều khoản chèn thêm được chia mỗi khoản một dòng, đánh số khoản theo hợp đồng.

Quy ước của X và lời dặn mới vào dấu vân tay rà soát lại. Đo không gọi LLM trên 101 đoạn sửa đã lưu
của bộ để chỉnh: 0 đoạn bị loại nhầm vì tên các bên. 15 đoạn chèn viết liền một dòng đều được chia
đúng. Khi áp dụng 26 đoạn chèn, số Điều mới không có nội dung giảm từ 14 xuống 0. Chưa đo bằng LLM
thật. Chi tiết: [style.md](style.md).

## Giới hạn đã biết

- **Ẩn danh hóa chỉ giảm rủi ro.** Nội dung điều khoản vẫn được gửi tới Anthropic; tên riêng nằm
  ngoài phần thông tin các bên (tên dự án, địa danh) không được thay.
- **Rủi ro nằm lẫn ở Điều khác loại** chỉ được hỏi khi tầng 3 hoặc tầng 4 nhận ra chủ đề đó ở Điều
  đó (mục 2). Trên bộ trộn khoản, tầng 4 bắt được khoảng 90%. Khoản mẫu đều từ hợp đồng thử, nên khoản
  viết theo lối khác hẳn (hợp đồng thật, mẫu của đối tác) có thể không đủ giống; điểm nằm trong một
  danh sách điểm dài ("Bên A có nghĩa vụ: a) … h)") được xét chung với cả khoản.
- **Phần ký tên cuối hợp đồng** (chức danh, họ tên người ký) từ 17/11/2026 được gửi kèm phần thông tin
  các bên để xét thẩm quyền ký (CH-02). Họ tên được ẩn theo danh sách họ phổ biến của người Việt; tên
  không bắt đầu bằng họ trong danh sách có thể lọt. Con dấu và chữ ký tay không đọc được.
- **Câu hỏi cần so hai bên** (CH-16, CH-23: "chỉ X bị phạt mà đối tác thì không") chỉ nhìn được Điều
  đang xét + bản tóm tắt; nếu quyền của hai bên nằm ở hai Điều khác nhau có thể bị sót.
- Đoạn sửa riêng (nút `propose`) chưa có đáp án để chấm tự động. Từ việc 6.3, code đổi tên các bên
  của điều khoản mẫu theo hợp đồng và loại tên các bên lạ. Đoạn dùng đúng tên nhưng gán nghĩa vụ
  nhầm bên thì code vẫn không bắt được.
- **Câu cài lệnh cho AI** chỉ bị phát hiện nếu thuộc kiểu câu đã biết; câu viết khéo như lời văn
  hợp đồng thì không có cảnh báo, chỉ còn quy tắc trong prompt và các kiểm tra bằng code
  ([prompt-injection.md](prompt-injection.md#giới-hạn)).
