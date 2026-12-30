# Đọc hợp đồng upload

Biến file hợp đồng thành cấu trúc để Agent làm việc: **các bên (bên nào là X) → Điều → khoản →
điểm, phụ lục**. Code: [contract_reader/](../backend/src/legal_agent/contract_reader/).

```
.docx ───────────────► dòng + bảng ─┐
.pdf có chữ ─► gộp dòng ─► dòng ────┤
.pdf scan, ảnh ─► Google Document AI ┘──► tách cấu trúc ──► ParsedContract
                  (gửi ra ngoài!)
```

| Định dạng | Cách đọc | Nội dung có rời máy không |
|---|---|---|
| `.docx` | python-docx: đoạn văn và bảng, đúng thứ tự | Không |
| `.pdf` có lớp chữ | pypdfium2, sau đó gộp các dòng bị ngắt do khổ giấy | Không |
| `.pdf` scan, `.png/.jpg/.tif` | **Google Document AI** (OCR) | **Có, gửi lên Google Cloud** |
| `.doc` (Word cũ) | Chưa hỗ trợ; báo người dùng lưu lại thành `.docx` | — |

> **Bảo mật:** dùng Document AI là lựa chọn **tạm thời** của dự án. Chỉ bản scan và ảnh mới được
> gửi đi; `.docx` và PDF có chữ luôn được đọc trên máy. Chưa cấu hình Document AI thì bản scan bị
> từ chối kèm thông báo rõ ràng, không lặng lẽ đọc ra rỗng.

## Cách tách cấu trúc

Bộ tách chỉ dựa vào **chữ**, không dựa vào in đậm hay cỡ chữ, vì bản PDF và OCR không còn giữ được
định dạng. Nó đi lần lượt qua 5 phần của một hợp đồng Việt Nam:

| Phần | Nhận ra bằng | Ví dụ |
|---|---|---|
| Đầu | quốc hiệu (bỏ qua), `HỢP ĐỒNG …`, `Số: …` / `SỐ: …`, `Căn cứ …` / `Xét …` (kể cả có gạch đầu dòng — từ việc 5.4, trước đó dòng `- Căn cứ …` bị bỏ mất; kể cả OCR đọc sai thành `Cân cử`, `Cần cử` — việc 7.3), `Hôm nay … chúng tôi gồm:` | `- Căn cứ Bộ luật Dân sự số 91/2015/QH13;` |
| Các bên | nhãn bên (có thể có số đứng trước): dòng VIẾT HOA bắt đầu bằng `BÊN` / `NGƯỜI SỬ DỤNG LAO ĐỘNG` / `NGƯỜI LAO ĐỘNG` (OCR đọc sai `BẾN A`, `BEN B` vẫn nhận khi ngay sau là A/B — việc 7.3); `Bên A :` chữ thường; vai trò bất kỳ kèm `(… Bên A)` rồi `:` hoặc hết dòng. Vai trò lấy từ chữ “Bên A/B”, không có thì theo thứ tự. Sau đó là tên (ngay sau nhãn, hoặc dòng `Tên …:`, `Ông/bà:`, `Cơ quan, đơn vị:`) và các dòng `Khóa: giá trị` (`Nghề nghiệp:` của bên là cá nhân là một mục riêng từ việc 7.3) | `BÊN MUA (sau đây gọi là “Bên A”):`, `1.BÊN MUA (BÊN A) : …`, `Chủ đầu tư (sau đây gọi là Bên A)` |
| Thân | `Điều 5. Tên` hoặc `ĐIỀU 5: TÊN` (tên có thể ở dòng sau) → khoản `5.1.` / `1.` / `(1)` → điểm `a)`. Khoản của Điều chèn thêm `5A.1.` cũng là khoản (từ việc 6.3). Chữ "Điều" OCR đọc sai dấu (`Diều`, `ĐIÊU`, `DIỆU` — việc 7.3) vẫn là tiêu đề, vẫn phải đúng số thứ tự tiếp theo | |
| Chữ ký | bảng hoặc dòng VIẾT HOA `ĐẠI DIỆN BÊN …`, `NGƯỜI LAO ĐỘNG` — giữ riêng trong `signature` (tối đa 30 dòng) để rà soát thẩm quyền người ký; không lẫn vào Điều cuối | |
| Phụ lục | `PHỤ LỤC …`: các đoạn + bảng | |

**Bên nào là X:** bên có mã số thuế thuộc X (`LCA_X_TAX_CODES`) hoặc tên có chữ “X” đứng riêng
(`LCA_X_NAME_PATTERN`). Đây là dữ liệu giả định của đồ án.

Bốn tình huống khó đã được xử lý, đều phát hiện nhờ bộ thử PDF:

1. **Trích dẫn bị ngắt dòng:** "…tại khoản 2 / **Điều 35.**". Một dòng chỉ là tiêu đề Điều khi có
   tên Điều (hoặc viết hoa toàn bộ) **và** đúng số thứ tự tiếp theo (sau Điều 12 phải là Điều 13).
2. **Số không phải số khoản:** "…ngày 30 tháng 9 năm / **2027.** Bên A…". Số khoản chỉ có tối đa 2
   chữ số.
3. **Bảng chữ ký thành dòng chữ** trong PDF: "NGƯỜI SỬ DỤNG LAO ĐỘNG NGƯỜI LAO ĐỘNG" được nhận ra
   là chữ ký, không bị gộp vào Điều cuối.
4. **Tên công ty hoặc tên phụ lục xuống 2 dòng:** dòng VIẾT HOA tiếp theo được nối vào tên.

**Gộp dòng PDF:** một dòng (không phải đầu Điều, khoản, điểm…) được nối vào đoạn trước khi: nó bắt
đầu bằng chữ thường; **hoặc** dòng trước gần kín khổ (từ 90% độ dài dòng đầy); **hoặc** dòng trước
khá dài (từ 75%) và không kết thúc bằng dấu câu. "Độ dài dòng đầy" là phân vị 90 của các dòng dài
(từ nửa dòng dài nhất trở lên) — không tính các ô bảng ngắn: hợp đồng có phụ lục toàn bảng thì các ô
ngắn kéo ước lượng xuống, làm tên Điều bị nối vào nội dung (việc 7.3, xem dưới).

## Kết quả (22/10/2026)

Đo bằng 35 hợp đồng trong `data/contracts/` (3 mẫu + 32 hợp đồng thử, **578 Điều**), so với YAML gốc:

| Chỉ số | `.docx` | `.pdf` (Word xuất) | scan, 35 bản | scan, 32 hợp đồng thử |
|---|---|---|---|---|
| Điều: đúng số và tên | 100% | 100% | 100% | 100% |
| Điều: đúng nguyên văn | 100% | 100% | 96,9% | 99,6% |
| Điều: đúng cách chia đoạn | 100% | 99,7% | 96,5% | 99,2% |
| Tên hợp đồng | 100% | 100% | 100% | 100% |
| Số hợp đồng | 100% | 100% | 91,4% | 100% |
| Hai bên: đúng tên **và đủ từng mục thông tin** | 100% | 97,1% | 94,3% | 96,9% |
| Nhận ra X là Bên nào | 100% | 100% | 100% | 100% |
| Phụ lục | 100% | 100% | 94,3% | 100% |
| Hợp đồng không sai chỗ nào | 100% | 91,4% | 77,1% | 84,4% |

Chỉ số "hai bên" được chấm chặt hơn từ 22/10: phải đọc ra đủ và đúng từng mục ("Mã số doanh nghiệp",
"Địa chỉ", "Người đại diện"…), vì phần rà soát cần các mục này để phát hiện thiếu thông tin (CH-01, LD-01).

- **PDF** còn 2/578 Điều lệch 1 đoạn: một đoạn bị tách đôi, một đoạn bị gộp nhầm. Nội dung vẫn đủ.
- **Scan** (Google Document AI, 208 trang, ảnh 150 DPI xoay lệch tới 0,8°, mất 4 phút 15 giây): trên 32
  hợp đồng thử chỉ còn 2 lỗi ký tự do OCR đọc sai ("nghiệm thu" → "nghiệm thư", "ΔE" → "∆E"). Số liệu
  của cả 35 bản thấp hơn chủ yếu vì 3 hợp đồng mẫu có rất nhiều ô trống `[●]`, và OCR đọc thành `[•]`.

### Bài học từ OCR thật

1. **Dùng dòng, không dùng "đoạn" của Document AI.** "Đoạn" được gom theo bố cục trang nên hay gộp
   nhầm, ví dụ "…như sau: **Điều 1.** Thiết bị…" (mất Điều 1) hay "đ) … **e)** …". Ngược lại, có chỗ
   lại cắt đôi một dòng thông tin. Lấy từng dòng rồi chạy qua bộ gộp dòng giống PDF: 578/578 Điều đúng.
2. **Chữ Hy Lạp/Kirin trông giống hệt chữ Latin:** OCR đọc "CHÍ MINH" thành "CHÍ **ΜΙΝΗ**", "XĐN" thành
   "X**Ð**N". Mắt người không thấy khác biệt, nhưng tìm kiếm và so khớp sẽ trượt. Khi cả văn bản chủ yếu
   là chữ Latin, những từ chỉ gồm các chữ "trông giống" được đổi về chữ Latin; từ có chữ Hy Lạp thật
   (Δ, Λ…) được giữ nguyên.
3. **Dòng thông tin các bên bị dính vào nhau** khi gộp dòng PDF/OCR, ví dụ "…Thành phố Hà Nội
   **Người đại diện:** …" hay "…khách hàng **Hai Bên thống nhất ký kết**…". Lỗi này chỉ lộ ra khi
   chạy phần rà soát (báo nhầm "thiếu người đại diện" 28 lần). Cách sửa: ở phần đầu hợp đồng (trước
   Điều 1), dòng dạng "Tên mục: giá trị" và câu dẫn "Hai bên…" luôn là dòng mới. Từ Điều 1 trở đi,
   quy tắc này không áp dụng, để không cắt nhầm câu.
4. **Lưu đệm kết quả OCR khi chấm điểm** (`data/processed/contracts/ocr_cache/`), nên chỉnh code rồi
   chấm lại không phải trả tiền lại. Khi đọc hợp đồng thật thì **không** lưu đệm, để nội dung hợp đồng
   không bị giữ trên ổ đĩa.

## Hợp đồng dài và bản scan mờ (việc 7.3, 30/12/2026)

**Bộ thử mới** (chỉ dữ liệu giả, không dùng hợp đồng thật):

- **Hợp đồng dài** `data/contracts/long/HD-MB-DAI.yaml` — sinh bằng `scripts/make_long_contract.py`
  từ HD-MB-03: chèn 12 Điều trung tính (lắp đặt, bảo trì, nhân sự, bảo hiểm…), đánh số lại Điều cũ
  và mọi trích dẫn "Điều N", "khoản N.M"; thêm 7 phụ lục toàn bảng (207 hàng). **31 Điều, 8 phụ lục,
  39 trang** khi Word xuất PDF. Đặt riêng thư mục để không lẫn vào bộ 35 hợp đồng (các bài chấm rà
  soát giữ nguyên).
- **Bản scan mờ** `scan_mo/` (`scripts/make_scans.py --mo`): 110 DPI, chữ nhòe (Gauss σ 0,85), mực
  nhạt, sáng tối không đều, nhiễu, đốm, lệch tới 1,5°, JPEG chất lượng 45 — như bản photo nhiều lần
  rồi chụp bằng điện thoại. 208 trang (35 hợp đồng) + 39 trang (hợp đồng dài).

**Chỉ số mới của bộ chấm:** *phần căn cứ đủ các dòng* (bước kiểm tra văn bản hết hiệu lực — việc
5.4 — chỉ thấy văn bản nằm trong dòng căn cứ đọc ra), *tỷ lệ ký tự đọc sai (CER)* trên chữ của mọi
Điều — tách chất lượng OCR khỏi chuyện tách cấu trúc — và *số bản có cảnh báo scan mờ*.

| Chỉ số (35 hợp đồng, 578 Điều) | `.docx` | `.pdf` | scan rõ | scan mờ |
|---|---|---|---|---|
| Điều: đúng số và tên | 100% | 100% | 100% | 93,9% (trước sửa: 87,9%) |
| Điều: đúng nguyên văn | 100% | 100% | 96,9% | 20,4% |
| Tên hợp đồng | 100% | 100% | 100% | 100% (97,1%) |
| Số hợp đồng | 100% | 100% | 91,4% | 22,9% |
| Hai bên: đúng tên và đủ từng mục | 100% | **100%** (97,1%) | **97,1%** (94,3%) | 37,1% |
| Nhận ra X là Bên nào | 100% | 100% | 100% | 100% (97,1%) |
| Phần căn cứ: đủ các dòng | 100% | 100% | 100% | **100%** (90/106 dòng) |
| Phụ lục | 100% | 100% | 94,3% | 88,6% |
| Hợp đồng không sai chỗ nào | 100% | **94,3%** (91,4%) | **80,0%** (77,1%) | 0% |
| Ký tự đọc sai (CER) | 0% | 0% | 0,01% | **0,50%** |
| Có cảnh báo bản scan mờ | — | — | 0/35 | 35/35 |

| Hợp đồng dài (31 Điều, 8 phụ lục) | `.docx` | `.pdf` | scan rõ | scan mờ |
|---|---|---|---|---|
| Không sai chỗ nào | ✅ | ✅ (trước sửa: 4 lỗi) | chỉ sai tên PL06: OCR đọc "SỰ CỐ" → "SỰ CÓ" | CER 0,46%, 30/31 tên Điều đúng |
| OCR (Document AI) | — | — | 40 giây, 3 lần gọi | 51 giây |
| Cảnh báo scan mờ | — | — | không | có |

**Lỗi đã sửa:**

1. **PDF dài, phụ lục toàn bảng:** hàng trăm ô bảng ngắn kéo "độ dài dòng đầy" xuống, nên dòng
   thường bị coi là "gần kín khổ" và bị nối nhầm: tên Điều 26 dính vào nội dung, tên phụ lục nuốt
   dòng "(Kèm theo…)", các dòng thông tin của một bên dính nhau. Ước lượng độ dài dòng đầy giờ chỉ
   tính các dòng dài (`_full_width` trong `readers.py`). Bộ 35 hợp đồng không đổi chỉ số nào.
2. **Một chữ "Điều" đọc sai làm mất cả loạt Điều:** Điều sau phải đúng số tiếp theo, nên khi OCR đọc
   "Điều 4" thành "Diều 4", mọi Điều 4–18 của HD-MB-01 bị gộp vào Điều 3. Tiêu đề Điều giờ nhận
   "Điều" với mọi dấu đọc sai ở chữ i, ê, u (`Diều`, `ĐIÊU`, `DIỆU`) — vẫn phải đúng số thứ tự tiếp
   theo và có tên Điều, nên trích dẫn và câu "Đều …" không lọt vào. Bản scan mờ không còn thiếu Điều
   nào (trước: 7 hợp đồng mất từ 1 tới 16 Điều).
3. **"BẾN A" thay cho "BÊN A":** mất cả một bên (HD-DV-07), nên không nhận ra X. Nhãn bên đọc sai
   dấu vẫn nhận khi ngay sau là A/B (không nhận nhầm tên riêng "BẾN THÀNH …").
4. **"Cân cử" thay cho "Căn cứ":** dòng căn cứ bị bỏ (16/106 dòng) và văn bản trong đó không được
   kiểm hiệu lực. Bộ tách và bước kiểm tra văn bản (việc 5.4) dùng chung một mẫu `BASIS_WORD`. Bước
   5.4 trên bản scan mờ tìm đúng các văn bản như trên PDF ở 33/35 hợp đồng (trước sửa 23/35); 2 hợp
   đồng còn lại do OCR đọc sai chính số hiệu ("QH15" → "QHIS") — không nới, để không khớp nhầm.
5. **"SỐ:" viết hoa toàn bộ** bị nối vào tên hợp đồng như dòng thứ hai của tên — giờ nhận số hợp đồng
   trước. **"Nghề nghiệp:"** (bên là cá nhân) bị nối vào dòng "Tài khoản" phía trên — giờ là mục
   riêng; đây là lỗi duy nhất còn lại của PDF ở phần các bên.

**Phần sai còn lại của bản scan mờ là lỗi chữ của OCR**, bộ tách không sửa được: 54% là dấu thanh
(hỏi/sắc/huyền), 35% dấu câu (":" → ";" 143 lần), còn lại ngoặc kép và chữ. Hay rơi vào tên riêng
và mã số: "CỔ PHẦN" → "CÓ PHẦN" (gần hết lỗi "tên hai bên"), "HĐLĐ" → "HDLD" (gần hết lỗi "số hợp
đồng"). Vì vậy bộ đọc **cảnh báo** thay vì đoán:

**Cảnh báo bản scan mờ.** Document AI chấm độ tin cậy 0–1 cho từng dòng; bộ đệm OCR lưu kèm điểm này
(bộ đệm cũ chỉ có dòng chữ vẫn đọc được, chỉ là không có cảnh báo). Có từ **30%** số dòng dưới
**0,93** thì kết quả đọc có cảnh báo "Bản scan có vẻ mờ: OCR không chắc chắn ở N% số dòng — tên, số
tiền, ngày tháng có thể bị đọc sai; hãy đối chiếu với bản gốc hoặc tải lên bản scan rõ hơn"; giao diện
hiện nó trong khung "Lưu ý khi đọc file" ở đầu trang hợp đồng. Hiệu chỉnh trên đúng 35 cặp scan rõ /
scan mờ: bản rõ có tối đa 16% dòng dưới 0,93 (trung vị 4%), bản mờ tối thiểu 52% (trung vị 58%) — tách
hết, mỗi phía còn dư xa. Lấy ngưỡng 0,9 thì hai loại chồng nhau (bản rõ tới 13%, bản mờ từ 9%). Bản
scan thật (chụp điện thoại, con dấu, chữ viết tay) có thể nằm giữa — ngưỡng là lựa chọn ban đầu.

**Rà soát hợp đồng dài** (LLM giả của test, `fake_llm.OpenLlm`, không tốn tiền; máy phát triển):

| | HD-MB-03 (19 Điều, 1 phụ lục) | HD-MB-DAI (31 Điều, 8 phụ lục) |
|---|---|---|
| Bước plan (nhúng từng đoạn) | 12,8 giây | 30,7 giây |
| Lần gọi LLM | 22 | 45 (tóm tắt 3, hỏi theo phần 36, toàn hợp đồng 1, vấn đề mở 5) |
| Chữ gửi đi (không tính phần lưu đệm prompt) | 89.669 ký tự | 298.322 ký tự |

Lần đo thật của HD-MB-03 (việc 5.5): 27 lần gọi, 74,8 giây, 0,024 US$. Ước lượng HD-MB-DAI trên
Cloud Run (1 vCPU, bước plan chậm ~6–9 lần): **6–9 phút, khoảng 0,05–0,08 US$**. Hai thay đổi đi kèm:
giao diện báo thời gian theo độ dài (≤ 25 Điều + phụ lục: "2–3 phút"; ≤ 45: "5–10 phút"; hơn: "10–15
phút" — `reviewDuration`, [frontend.md](frontend.md)), và lần rà soát dài không còn bị đánh dấu "kẹt"
sau 15 phút — nhịp tim của lần rà soát ([review-api.md](review-api.md)). Timeout 15 phút của Cloud Run
chỉ cắt kết nối xem tiến độ; API để CPU luôn được cấp nên lần rà soát chạy nốt và lưu kết quả.

**Lưu ý khi đọc các con số:** các file `.docx` do chính dự án sinh ra, còn PDF do Word xuất từ chúng.
Bộ đọc đã được chỉnh trên đúng bộ này. Hợp đồng thật (do đối tác soạn bằng mẫu riêng, scan mờ,
có bảng phức tạp) sẽ khó hơn. Nên bổ sung hợp đồng thật đã che thông tin để thử, khi có điều kiện.

```powershell
legal-agent contracts read duong\dan\hop-dong.docx      # xem cấu trúc đọc được
legal-agent contracts read hop-dong.pdf --json          # toàn bộ kết quả dạng JSON
legal-agent contracts eval-read                         # chấm trên .docx
legal-agent contracts eval-read --format pdf            # … trên PDF
legal-agent contracts eval-read --format scan           # … trên bản scan (cần Document AI)
legal-agent contracts eval-read --format scan_mo        # … trên bản scan mờ (việc 7.3)
legal-agent contracts eval-read --long --format pdf     # hợp đồng dài (docx | pdf | scan | scan_mo)
```

Tạo lại bộ thử PDF và scan:

```powershell
legal-agent contracts render                                         # YAML → .docx
powershell -ExecutionPolicy Bypass -File scripts\docx_to_pdf.ps1     # .docx → .pdf (cần Word)
python scripts\make_scans.py                                         # .pdf → scan giả (ảnh 150 DPI, lệch ≤ 0,8°)
python scripts\make_scans.py --mo                                    # .pdf → scan mờ (scan_mo/, cần pillow)
```

Hợp đồng dài (việc 7.3):

```powershell
python scripts\make_long_contract.py                                 # HD-MB-03 → data/contracts/long/HD-MB-DAI.yaml
legal-agent contracts render                                         # cũng sinh processed/contracts/long/*.docx
powershell -ExecutionPolicy Bypass -File scripts\docx_to_pdf.ps1 -Long
python scripts\make_scans.py --long                                  # scan rõ; thêm --mo cho scan mờ
```

**Không sinh lại bộ `scan/` mặc định** khi không cần: ảnh sinh lại không giống từng byte, nên bộ đệm OCR
(khóa theo nội dung file) mất hiệu lực và phải trả tiền OCR lại.

## Cài Google Document AI (bạn tự làm)

Đã làm xong trên máy phát triển (22/10/2026): project `legal-contract-agent`, processor Enterprise
Document OCR ở vùng `us`, đăng nhập bằng `gcloud auth application-default`. Chi phí: khoảng 1,5 USD
cho 1.000 trang. Lần chấm 208 trang hết khoảng 0,31 USD, trừ vào tín dụng dùng thử.

Lưu ý khi đăng ký tài khoản dùng thử từ Việt Nam: có thể gặp lỗi thanh toán `OR_BACR2_31`. Cần bật
thanh toán trực tuyến quốc tế cho thẻ, và loại thuế trong hồ sơ thanh toán phải khớp với loại tài
khoản (cá nhân). Google có thể yêu cầu **nạp trước** một khoản (lần này là 800.000 đ); khoản này được
cộng vào số dư tài khoản. **Đừng bấm "Upgrade"**, vì nút đó chuyển sang tài khoản trả phí.

1. **Project và thanh toán:** vào <https://console.cloud.google.com>, tạo hoặc chọn một project, rồi
   bật **Billing**. Document AI yêu cầu bật thanh toán; tài khoản mới thường có tín dụng dùng thử.
   Ghi lại **Project ID**.
2. **Bật API:** *APIs & Services → Library* → tìm **Cloud Document AI API** → **Enable**.
3. **Tạo processor:** *Document AI → Processor gallery* → chọn **Document OCR** → **Create**. Đặt tên,
   chọn **Region** (`us` hoặc `eu`) → ghi lại **Processor ID** hiện trên trang chi tiết processor.
4. **Cấp quyền cho máy bạn**, chọn một trong hai cách:
   - **Cách A (khuyên dùng cho máy cá nhân):** cài [Google Cloud CLI](https://cloud.google.com/sdk/docs/install),
     rồi chạy `gcloud auth application-default login`. Không phải giữ file khóa nào.
   - **Cách B:** *IAM → Service Accounts* → tạo tài khoản, gán vai trò **Document AI API User** →
     *Keys → Add key → JSON*. Lưu file vào `backend\secrets\docai-key.json`. Thư mục này **đã được
     gitignore**, tuyệt đối không commit file khóa.
5. **Khai báo trong `backend\.env`** (sao chép từ `.env.example`):
   ```
   LCA_DOCAI_PROJECT_ID=<Project ID>
   LCA_DOCAI_LOCATION=us
   LCA_DOCAI_PROCESSOR_ID=<Processor ID>
   # chỉ khi dùng cách B (đường dẫn tuyệt đối):
   LCA_DOCAI_CREDENTIALS_FILE=E:\Vietnamese Legal Contract Agent\backend\secrets\docai-key.json
   ```
6. **Thử:** `legal-agent contracts read ..\data\processed\contracts\scan\HD-MB-05.pdf`, sau đó
   `legal-agent contracts eval-read --format scan` (35 file, 208 trang).

PDF dài hơn 15 trang được tự cắt thành nhiều lần gọi, vì giới hạn một lần gọi trực tuyến của Document
OCR là 15 trang.

## Việc tiếp theo

- **Nhận diện loại điều khoản** (taxonomy) cho từng Điều/khoản: tên Điều → tên gọi khác → embedding
  → LLM cho ca khó. Chấm bằng trường `clause_types` có sẵn trong 35 hợp đồng.
- Khoản có tiểu mục (`5.1.1.`) và gạch đầu dòng hiện được giữ nguyên trong nội dung khoản, chưa tách riêng.
