# Nguồn dữ liệu văn bản pháp luật

Ghi lại nguồn nào được dùng, vì sao, và giới hạn đã biết. Khảo sát ngày 20/10/2026.

## Tóm tắt

| Việc | Nguồn | Cách lấy |
|---|---|---|
| Tìm văn bản, **tình trạng hiệu lực** | vbpl.vn — CSDL quốc gia về pháp luật (Bộ Tư pháp) | sitemap + khối JSON-LD trên trang chi tiết |
| **Toàn văn** | congbao.chinhphu.vn — Công báo Chính phủ | file .docx/.pdf đính kèm trang văn bản |

## vbpl.vn

- `robots.txt`: `Allow: /`, **`Disallow: /api/`**, `Disallow: /Pages/`.
- Trang chi tiết `/van-ban/chi-tiet/<slug>--<id>` là ứng dụng Next.js. HTML trả về **không có
  toàn văn** — trình duyệt tải nội dung sau qua API, mà API thuộc phần bị cấm. Vì vậy
  **không lấy toàn văn từ vbpl.vn**, kể cả qua API gateway ở tên miền khác.
- HTML có sẵn khối JSON-LD `schema.org/Legislation`:
  `legislationIdentifier` (số hiệu), `legislationType`, `legislationDate` (ngày ban hành),
  `legislationLegalForce` (`InForce` / `PartiallyInForce` / `NotInForce`).
- Tìm văn bản bằng `sitemap.xml`: chỉ quét nhóm sitemap "Trung ương" (~12 file × 4 MB), cache 7 ngày.
  Slug chứa số hiệu, vd `bo-luat-dan-su-so-91-2015-qh13--95942`. Bỏ qua bản dịch tiếng Anh (`--vbpqta_…`).
- Ngoài văn bản chính, crawler liệt kê **gợi ý** văn bản hợp nhất / sửa đổi tìm thấy trong
  sitemap (dựa trên slug — cần người kiểm tra).
- `legal-agent corpus status` (việc 5.4) đọc khối JSON-LD của 44 văn bản trong
  `data/knowledge/cited_laws.yaml` (link trang chi tiết ghi sẵn, không cần sitemap) và ghi tình trạng
  vào `cited_laws_vbpl.json`. Lệnh nghỉ 2 giây giữa 2 lần tải. vbpl.vn có khi chậm cập nhật: ngày
  30/12/2026 vẫn ghi "Còn hiệu lực" cho hai Nghị định đã bị Nghị định 145/2020 bãi bỏ từ 2021. Vì vậy
  danh mục ghi thêm nguyên văn câu bãi bỏ — [legal-bases.md](legal-bases.md).

## congbao.chinhphu.vn

- `robots.txt`: `Allow: /`. File tải từ CDN `g7.cdnchinhphu.vn` (không có robots.txt → theo
  RFC 9309 được phép).
- Mỗi trang văn bản có tiêu đề, ngày ban hành/hiệu lực và link tải theo **từng kỳ Công báo**
  (văn bản dài đăng nhiều kỳ). Crawler lấy đủ các kỳ theo thứ tự, mỗi kỳ chọn **.docx > .pdf**;
  bỏ .doc (Word 97 nhị phân).
- Ưu tiên **văn bản hợp nhất (VBHN) mới nhất** vì đã gộp các lần sửa đổi.
- Ngày hiệu lực của VBHN trên Công báo hay là `01/01/1900` (giá trị giữ chỗ) → bỏ qua.
- Kết quả tìm kiếm của Công báo tải bằng JavaScript nên URL trang văn bản được **khai báo sẵn**
  trong `data/knowledge/legal_sources.yaml`.

## Nguồn đã xem nhưng không dùng

| Nguồn | Lý do |
|---|---|
| vanban.chinhphu.vn | Cho phép crawl nhưng nhiều file là **PDF scan** (BLDS, BLLĐ, LDN, NĐ 145…) → cần OCR; bản luật cũ là RTF mã TCVN3 |
| thuvienphapluat.vn, luatvietnam.vn | Điều khoản sử dụng hạn chế thu thập tự động |

## Ứng xử của crawler

- User-Agent tự khai: `LegalContractAgent/0.1 (...)` — không giả làm trình duyệt.
- robots.txt đọc theo **RFC 9309** (luật khớp dài nhất thắng). Không dùng `urllib.robotparser`
  vì nó áp luật theo thứ tự: với robots.txt của vbpl.vn nó sẽ cho phép `/api/`.
- Nghỉ tối thiểu 2 giây giữa 2 request tới cùng host; thử lại có backoff khi lỗi mạng/429/5xx.
- Xác thực TLS bằng kho chứng chỉ của hệ điều hành (`truststore`): CDN của Công báo gửi thiếu
  chứng chỉ trung gian. **Không tắt kiểm tra TLS.**
- Bản tải về được lưu lại; chỉ tải lại khi chạy với `--refresh`.

## Xử lý văn bản

1. **Trích chữ**: .docx bằng `python-docx` (giữ thứ tự đoạn và bảng); .pdf bằng `pypdfium2`
   (pypdf làm vỡ âm tiết tiếng Việt kiểu "quy ền"; pdfplumber chậm hơn ~30 lần).
2. **Làm sạch PDF Công báo**: bỏ đầu trang, số trang, "(Tiếp theo/Xem tiếp Công báo số …)",
   trang "VĂN PHÒNG CHÍNH PHỦ XUẤT BẢN"; nối dòng bị ngắt; sửa chữ "Ð" (U+00D0) gõ nhầm thành "Đ".
3. **Tách chú thích của VBHN theo cỡ chữ**: chú thích in nhỏ hơn nội dung (Công báo: 12 so với 14).
   Vùng chú thích = chuỗi dòng chữ nhỏ liên tiếp ở cuối trang, phía trên còn nội dung cỡ chuẩn.
   Cách này bắt được cả chú thích tràn từ trang trước (không có số thứ tự đầu dòng). Cỡ chữ lấy từ
   ma trận văn bản vì PDF đặt font size = 1. Nhận diện theo mẫu câu "N Điều này được bãi bỏ…"
   chỉ dùng dự phòng.
4. **Tách cấu trúc** Phần → Chương → Mục → Tiểu mục → Điều → Khoản → Điểm, có kiểm tra số thứ tự
   để không nhầm câu dẫn chiếu thành tiêu đề, và bỏ số chú thích dính vào tiêu đề
   (vd "Điều 5.19 (được bãi bỏ)" = Điều 5 + chú thích 19).

## Kết quả lần chạy 20/10/2026

| Mã | Bản dùng | Số Điều | Ghi chú |
|---|---|---|---|
| BLDS2015 | Văn bản gốc | 689 | khớp |
| LTM2005 | VBHN 113/VBHN-VPQH (2025) | 309 | Điều 102–116 (Mục 2) đã bị bãi bỏ |
| BLLD2019 | VBHN 18/VBHN-VPQH (2026) | 220 | khớp |
| ND145_2020 | Văn bản gốc | 115 | khớp |
| LBHXH2024 | VBHN 19/VBHN-VPQH (2026) | 141 | khớp |
| ND_LTTV | NĐ 293/2025/NĐ-CP | 5 | kèm phụ lục danh mục địa bàn |
| LTTTM2010 | VBHN 60/VBHN-VPQH (2025) | 82 | khớp |
| LDN2020 | VBHN 67/VBHN-VPQH (2025) | 218 | khớp; 45 chú thích |
| LSHTT | VBHN 155/VBHN-VPQH (2025) | 237 | gồm các Điều bổ sung dạng "Điều 4a"; 232 chú thích |
| LBVDLCN2025 | Văn bản gốc | 39 | khớp |
| TT10_2020 | — | — | **chưa có nguồn** — không thấy trên Công báo |

## Giới hạn đã biết

- **TT10_2020** cần tải thủ công rồi khai báo `text_source: {file: raw/manual/<tên file>}`.
- Tách chú thích dựa vào cỡ chữ và vị trí cuối trang; phần "Ghi chú" chữ nhỏ của mẫu biểu
  trong phụ lục cũng được xếp vào `footnotes`. Xem `warnings` và `footnotes` trong file kết quả.
- Phụ lục (bảng, danh mục, mẫu biểu) nằm trong `closing`, chưa tách riêng. Một số mẫu biểu dùng
  font khác nên chữ trích ra bị vỡ âm tiết.
- Gợi ý văn bản sửa đổi/hợp nhất từ sitemap dựa trên slug, có thể thiếu hoặc thừa.
- Đây là dữ liệu tham khảo cho hệ thống tư vấn — **không thay thế việc tra cứu văn bản gốc**.
