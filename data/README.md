# Dữ liệu

```
data/
├── knowledge/          # Tri thức do người soạn và duyệt — CÓ trong git
│   ├── taxonomy.yaml       35 loại điều khoản, loại hợp đồng, mức độ, loại rủi ro
│   ├── checklist.yaml      90 câu hỏi kiểm tra rủi ro — 90/90 đã chốt (75 đối chiếu luật, 15 chính sách đã duyệt)
│   ├── legal_sources.yaml  11 văn bản luật được trích dẫn + nguồn lấy toàn văn
│   ├── cited_laws.yaml     44 văn bản hay được viện dẫn ở phần "Căn cứ", văn bản thay thế (docs/legal-bases.md)
│   ├── style.yaml          quy ước văn phong của X: cách gọi các bên, đánh số khoản (docs/style.md)
│   ├── drafting.yaml       phiếu soạn dự thảo: thông tin hỏi người soạn, điền vào ô trống nào của mẫu (docs/drafting.md)
│   └── cited_laws_vbpl.json  tình trạng hiệu lực trên vbpl.vn — SINH bởi `legal-agent corpus status`
├── contracts/          # Hợp đồng mẫu của X + hợp đồng thử có nhãn (YAML) — CÓ trong git
│   ├── templates/          MAU-MB, MAU-DV, MAU-LD: mẫu chuẩn của X
│   ├── test/               HD-MB-xx, HD-DV-xx, HD-LD-xx: hợp đồng thử + nhãn đáp án
│   ├── splits.yaml         chia hợp đồng thử: tune (chỉnh prompt) / holdout (chỉ để báo cáo)
│   └── real/manifest.yaml  hợp đồng THẬT: nguồn, trang, bên đóng vai X (file ở private/)
├── private/            # Dữ liệu thật — KHÔNG đưa lên git
│   ├── …                   hợp đồng thật để đánh giá (scripts/fetch_real_contracts.py)
│   └── uploads/            file người dùng tải lên qua API khi chạy trên máy (docs/upload.md)
├── models/             # Trọng số mô hình embedding tải từ Hugging Face — KHÔNG đưa lên git
├── raw/                # Bản tải về (cache) — KHÔNG đưa lên git
│   └── legal/
│       ├── vbpl_sitemaps/  sitemap vbpl.vn (cache 7 ngày)
│       └── <MÃ>/           congbao.html, vbpl.html, files/*.pdf|docx
└── processed/          # Kết quả xử lý, tái tạo được — KHÔNG đưa lên git
    ├── contracts/          templates/, test/: .docx sinh từ data/contracts/ (contracts render);
    │                       pdf/, scan/: bộ thử đọc PDF và OCR (backend/scripts/);
    │                       ocr_cache/: kết quả OCR của bộ thử (chấm lại không tốn tiền)
    │                       embeddings/: vector các Điều đã gắn nhãn (tầng 2 của review, kho
    │                       điều khoản mẫu trong Qdrant — docs/templates.md)
    └── legal/
        ├── <MÃ>.json       văn bản đã tách Chương/Mục/Điều/Khoản/Điểm
        ├── chunks.jsonl    các chunk để nhúng vector (mỗi dòng một chunk)
        ├── embeddings/     vector đã nhúng, lưu đệm theo nội dung chunk (<mô hình>.npz)
        ├── retrieval_eval*.json kết quả `legal-agent index eval` gần nhất (theo --source)
        └── _report.json    báo cáo của lần crawl gần nhất
```

`<MÃ>` là khóa trong `legal_sources.yaml`, ví dụ `LTM2005`, `BLLD2019`.

## Quy ước trong `knowledge/`

- **X** = Tập đoàn X. Trong text đề xuất sửa, **Bên A = X**.
- Căn cứ luật viết dạng `LTM2005#D301` (Điều 301 Luật Thương mại 2005).
- Item `NB-xx` là **chính sách nội bộ giả định** do nhóm tự đặt, không phải quy định pháp luật.
- `verified: true` = căn cứ đã được đối chiếu với **nguyên văn** trong kho văn bản đã crawl
  (xem `legal-agent corpus cite`). Item chính sách/thông lệ (không có căn cứ luật) thì không
  "đối chiếu" được mà cần **phê duyệt** — ghi ở trường `approval` (ai duyệt, ngày, lý do).
  Hiện 15 chính sách được nhóm dự án duyệt ở dạng **chính sách giả định cho đồ án**.
  Tất cả **chưa qua thẩm định của luật sư**.
- Mỗi rule ghi rõ **đơn vị** (`unit`): ngày theo lịch khác ngày làm việc, tháng, %/năm…
- Biên bản rà soát checklist ngày 20/10/2026 nằm trong lịch sử git:
  `git show 61ac81f:docs/checklist-review.md`.

Sau mỗi lần sửa, chạy `legal-agent knowledge validate` (xem README ở thư mục gốc).

## Cấu trúc `processed/legal/<MÃ>.json`

| Trường | Ý nghĩa |
|---|---|
| `number`, `title`, `doc_type`, `version` | Số hiệu, tên, loại văn bản, bản đang dùng (vd văn bản hợp nhất nào) |
| `legal_force`, `vbpl_url` | Tình trạng hiệu lực theo vbpl.vn và link tra cứu |
| `issued`, `effective` | Ngày ban hành, ngày hiệu lực |
| `amended_by` | Các văn bản sửa đổi (liệt kê ở đầu văn bản hợp nhất) |
| `articles[]` | Mỗi Điều: `number`, `title`, `part`, `chapter(_title)`, `section(_title)`, `subsection(_title)`, `intro`, `clauses[]` → `points[]` |
| `preamble`, `closing` | Phần trước Điều 1; phần ký ban hành và **phụ lục** sau Điều cuối |
| `footnotes` | Chú thích của văn bản hợp nhất (Điều nào được sửa/bãi bỏ bởi văn bản nào) |
| `warnings` | Cảnh báo khi tách cấu trúc — cần xem lại |

## Cấu trúc `processed/legal/chunks.jsonl`

Sinh bằng `legal-agent corpus chunk`. Mỗi Điều là một chunk; Điều dài hơn 2000 ký tự tách theo
nhóm khoản liền nhau (khoản quá dài tách theo nhóm điểm), không cắt giữa khoản; câu dẫn ngắn
được lặp lại ở mỗi phần. Bỏ Điều đã bãi bỏ; phụ lục là chunk riêng (`kind: phu_luc`).

| Trường | Ví dụ | Ý nghĩa |
|---|---|---|
| `id` | `LTM2005#D301`, `LDN2020#D4.14-21`, `BLLD2019#D219.4.a-b`, `ND_LTTV#PL~1` | Mã chunk — cùng cú pháp với căn cứ trong checklist |
| `kind` | `dieu` / `phu_luc` | Loại chunk |
| `code`, `doc_number`, `doc_title`, `doc_type`, `version` | `LTM2005`, `36/2005/QH11`… | Văn bản nguồn |
| `legal_force` | Hết hiệu lực một phần | Tình trạng hiệu lực (vbpl.vn) |
| `applies_to` | `["mua_ban_hang_hoa", "dich_vu"]` | Loại hợp đồng dùng văn bản này (theo taxonomy) |
| `chapter`, `section`, `article`, `clauses`, `points` | `VII`, `1`, `301`, `[]`, `[]` | Vị trí; `clauses` rỗng = cả Điều |
| `citation` | `khoản 14–21 Điều 4 Luật Doanh nghiệp 59/2020/QH14` | Cách gọi khi trích dẫn |
| `heading` | `Luật Thương mại 36/2005/QH11 › Chương VII… › Điều 301. Mức phạt vi phạm` | "Địa chỉ" của chunk |
| `body` | nguyên văn nội dung | Dùng để trích dẫn nguyên văn |
| `text` | `heading` + `body` | Dùng để nhúng vector |

## Hợp đồng mẫu và hợp đồng thử (`contracts/`)

Định dạng YAML, quy ước gắn nhãn và cách chấm điểm: [docs/contracts.md](../docs/contracts.md).
Sau mỗi lần sửa, chạy `legal-agent contracts validate`.
