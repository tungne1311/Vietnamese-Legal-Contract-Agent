# Trình – duyệt hợp đồng (việc 4.1–4.3)

Chuyên viên quyết định từng đề xuất ([decisions.md](decisions.md)) rồi **trình** trưởng phòng; trưởng
phòng **duyệt** hoặc **trả lại kèm nhận xét** (PRD FR-33, FR-02). Duyệt xong, hệ thống sinh **phiên bản
mới chỉ gồm các thay đổi đã chấp nhận** và cho tải file Word (FR-34). Mã: `backend/src/legal_agent/review/approvals.py`
(quy tắc), `review/apply.py` + `review/versions.py` + `docx_writer.py` (bản đã duyệt), `api/approvals.py`
(API), `frontend/src/lib/approvals.ts` và màn rà soát (giao diện).

## Trạng thái hợp đồng

```
dang_ra_soat ──trình──▶ da_trinh ──duyệt──▶ da_duyet
                          │  ▲
   trả lại (có nhận xét)  ▼  │ trình lại
                         tra_lai
```

| Trạng thái | Nhãn trên giao diện | Chuyên viên quyết định / rà soát lại | Ai làm bước tiếp |
|---|---|---|---|
| `dang_ra_soat` | Chưa trình | Được | Chuyên viên phụ trách: trình |
| `da_trinh` | Đã trình | **Khóa** | Trưởng phòng: duyệt hoặc trả lại |
| `tra_lai` | Trả lại | Được | Chuyên viên phụ trách: sửa rồi trình lại |
| `da_duyet` | Đã duyệt | **Khóa** | — (đã có bản đã duyệt để tải, xem bên dưới) |

## API

| Endpoint | Ai | Việc |
|---|---|---|
| `POST /contracts/{id}/approvals` `{action, comment?}` | Xem bảng dưới | Chuyển trạng thái; trả `{status, approval, approved_version_no}` (số phiên bản đã duyệt, chỉ khi `duyet`) |
| `GET /contracts/{id}` | Ai xem được hợp đồng | Mỗi phiên bản có `origin` (`upload` / `ap_dung` / `du_thao`), `parent_version_no`, `applied_changes` (bản `ap_dung`), `draft` (bản `du_thao`, [drafting.md](drafting.md)) |
| `GET /contracts/{id}/versions/{n}/file` | Ai xem được hợp đồng | Tải file; với bản `ap_dung` là file Word đã áp dụng thay đổi |
| `GET /contracts/{id}/approvals` | Ai xem được hợp đồng | Các lần trình / duyệt / trả lại, cũ trước, kèm người làm, phiên bản, nhận xét |
| `GET /contracts?status=da_trinh` | Trưởng phòng (thấy mọi hợp đồng) | Hàng chờ. Mỗi hợp đồng có `last_approval` (lần trình / duyệt / trả lại gần nhất: ai, lúc nào, ghi chú) và `latest_review.decision_counts` (số đề xuất theo quyết định hiện hành) — một câu truy vấn cho cả danh sách |

| `action` | Ai | Trạng thái trước → sau | Điều kiện |
|---|---|---|---|
| `trinh` | Chuyên viên **phụ trách** (người tải lên) | `dang_ra_soat` / `tra_lai` → `da_trinh` | Phiên bản mới nhất đã rà soát xong, không có lần rà soát đang chạy, **mọi** đề xuất của lần rà soát xong gần nhất (kể cả "cần xem xét") đã có quyết định. `comment`: ghi chú cho trưởng phòng, không bắt buộc |
| `duyet` | Trưởng phòng | `da_trinh` → `da_duyet` | `comment` không bắt buộc. Cùng giao dịch: sinh phiên bản đã duyệt (bên dưới); không ghi được file → 503, **chưa duyệt**, bấm lại được |
| `tra_lai` | Trưởng phòng | `da_trinh` → `tra_lai` | **Bắt buộc** `comment` (khoảng trắng không tính) |

| Lỗi | Mã |
|---|---|
| Chuyên viên duyệt / trả lại (kể cả hợp đồng của mình), trưởng phòng trình thay chuyên viên | 403 |
| Chuyên viên khác (không thấy hợp đồng) | 404 |
| Sai trạng thái (vd duyệt khi chưa trình, bấm trình hai lần), còn đề xuất chưa quyết định, chưa rà soát, đang rà soát | 409, câu báo nói rõ lý do, vd "Còn 2 đề xuất chưa quyết định — …" |
| Trả lại không có nhận xét, `action` lạ, nhận xét quá 4.000 ký tự | 422 |

Trưởng phòng tự tải hợp đồng lên thì cũng là người phụ trách hợp đồng đó, nên trình được.

## Đảm bảo

- **Một giao dịch:** mỗi lần chuyển = một dòng `approvals` (bảng **chỉ thêm**, trigger chặn sửa /
  xóa) + đổi `contracts.status` + một dòng `audit_log` (`trinh` / `duyet` / `tra_lai`: mã phê duyệt,
  phiên bản, trạng thái trước / sau, lần rà soát khi trình). Nhận xét có thể nhắc nội dung hợp đồng nên
  chỉ nằm ở bảng `approvals`, không vào nhật ký.
- **Không chen ngang:** trình / duyệt, ghi quyết định và bắt đầu rà soát đều khóa dòng hợp đồng
  (`SELECT … FOR UPDATE`) trong lúc kiểm tra. Vì vậy không thể trình đúng lúc một quyết định đang ghi,
  không thể bắt đầu rà soát lại ngay sau khi vừa trình, hai trưởng phòng bấm cùng lúc thì một người
  nhận 409. Có test giữ khóa ở một phiên và kiểm tra phiên kia phải chờ.
- **Khóa khi đã trình / đã duyệt:** ghi quyết định → 409 "… — không đổi quyết định được"; bắt đầu rà
  soát → 409 "… — không rà soát lại được" (kiểm tra cả ở API lẫn lúc tạo lần rà soát).

## Bản đã duyệt (việc 4.3)

Khi trưởng phòng duyệt, trong **cùng giao dịch** (hợp đồng vẫn đang khóa):

1. Lấy quyết định **hiện hành** của từng đề xuất trong lần rà soát xong gần nhất của bản được trình.
2. Đề xuất bị **từ chối** hoặc chưa quyết định: không đụng tới văn bản. **Chấp nhận**: dùng đoạn sửa
   hệ thống đề xuất; **Sửa rồi chấp nhận**: dùng câu luật sư sửa. Chấp nhận một đề xuất không có đoạn
   sửa nào: văn bản giữ nguyên, ghi "Chấp nhận nhưng không có đoạn sửa".
3. **Thay câu** (`review/apply.py`): tìm câu gốc (câu "trước" của đoạn sửa; đề xuất không có đoạn
   sửa thì là đoạn trích) trong đúng Điều / phụ lục / phần thông tin các bên / phần căn cứ (`"CC"`,
   mỗi dòng căn cứ là một đoạn — việc 5.4, [legal-bases.md](legal-bases.md)) của đề xuất, so như bước
   kiểm chứng (khoảng trắng, xuống dòng, ngoặc kép cong / thẳng coi như nhau), rồi thay. Khoản / điểm
   của Điều được xếp lại như khi đọc file.
4. **Chèn điều khoản** (rủi ro "thiếu", đề xuất chèn): đặt đúng chỗ màn rà soát hiển thị, theo số Điều
   mà đoạn chèn tự đánh. Chèn ở cuối thì lấy số tiếp theo ("Điều 21" sau Điều 20). Chèn vào giữa thì đánh
   số **"Điều 18a"** sau Điều 18, kể cả các khoản ("19.1." → "18a.1."): số của các Điều phía sau và mọi
   chỗ dẫn chiếu tới chúng giữ nguyên. Đoạn chèn không có tiêu đề thì lấy tên loại điều khoản làm tên
   Điều. Đoạn chèn viết liền một dòng ("Điều 9A. Phạt vi phạm 9A.1. … 9A.2. …") được tách thành tên
   Điều và từng khoản; "Điều [●]" (chưa đánh số) nhận số Điều khi chèn (việc 6.3,
   [style.md](style.md#ở-bước-áp-dụng-khi-duyệt)). Trước đó cả đoạn một dòng thành tên Điều, Điều mới
   không có khoản nào.
5. Lưu phiên bản mới: `origin = ap_dung`, `parent_version_id` = bản được trình, nội dung đã đọc
   (`parsed`) là bản đã áp dụng, file `.docx` (`docx_writer.py`) trong kho file như file tải lên.
   `applied_changes` (migration 0004): từng đề xuất đã chấp nhận có vào văn bản không, ở Điều nào, vì
   sao không — chỉ mã và số, không chép nội dung hợp đồng. Nhật ký `ap_dung`: số phiên bản, bản gốc,
   lần rà soát, số thay đổi đã / chưa áp dụng.

**Không đoán khi không chắc.** Thay đổi không áp dụng tự động được thì câu gốc được giữ nguyên và ghi
lý do để luật sư sửa tay trong file Word:

| Trường hợp | Lý do ghi lại |
|---|---|
| Câu gốc không còn nguyên văn trong phần đó | "Không còn tìm thấy nguyên văn câu gốc trong Điều 9" |
| Câu gốc xuất hiện nhiều lần | "Câu gốc xuất hiện 2 lần trong Điều 9, không rõ sửa chỗ nào" |
| Hai đề xuất được chấp nhận cùng sửa một chỗ | Đề xuất xếp trước được áp dụng; đề xuất sau: "Trùng chỗ với thay đổi của đề xuất MB-06 đã áp dụng" |
| Đoạn trích có lược bớt "…" | "Câu gốc có lược bớt (…) nên không thay tự động được" |
| Đoạn sửa đổi cả tiêu đề Điều | "Đoạn sửa đổi cả tiêu đề Điều 9" |

**File Word** là bản sạch đã áp dụng thay đổi, không có track-changes của Word (ngoài phạm vi theo
PRD); so sánh từng chỗ sửa xem trên web. Kiểu chữ giống hợp đồng thử (Times New Roman 13, lề 3/2 cm);
khối ký tên dựng lại thành bảng hai cột khi nhận ra. Thông tin tác giả của file để trống. Đọc lại file
sinh ra cho **đúng cấu trúc đã ghi** (số Điều, khoản, các bên, phụ lục): đã thử trên 35 hợp đồng thử
và mẫu, và 14 hợp đồng thật đọc được trên máy (bản scan không tính) — tải file này lên lại không làm
lệch cấu trúc.

Bản đã duyệt **không rà soát**: danh sách hợp đồng hiện tên file của bản mới nhất (bản đã duyệt) nhưng
"Rà soát gần nhất" vẫn là lần rà soát của bản tải lên; màn rà soát vẫn hiện bản được trình cùng các
quyết định.

## Giao diện (màn rà soát `/contracts/{id}`)

- Cạnh tiêu đề: nhãn trạng thái (Chưa trình / Đã trình / Đã duyệt / Trả lại), cùng nhãn với cột trạng
  thái ở danh sách.
- Chuyên viên phụ trách: nút **"Trình trưởng phòng"** cạnh "Rà soát lại" (nút này thành nút phụ khi đã
  có kết quả). Chưa quyết định hết thì nút tắt và có dòng "Còn N đề xuất chưa quyết định." Bấm thì mở hộp
  xác nhận, có ô ghi chú cho trưởng phòng (không bắt buộc).
- Đã trình: khung "… đã trình trưởng phòng lúc …" kèm ghi chú; nút quyết định và rà soát lại biến mất.
- Bị trả lại: khung màu vàng "… trả lại lúc …" kèm **nhận xét** của trưởng phòng; quyết định mở lại, nút
  thành **"Trình lại trưởng phòng"**.
- Đã duyệt: khung "… đã duyệt lúc …", bên dưới là khung **"Bản đã duyệt — phiên bản N"**: câu tóm tắt
  ("Gồm 3 thay đổi đã chấp nhận: sửa 2 chỗ, chèn 1 điều khoản (Điều 18a)."), nút **"Tải file Word"**, và
  danh sách "Chưa đưa vào văn bản (N) — sửa tay trong file Word" kèm tên đề xuất, vị trí, lý do. Hộp xác
  nhận Duyệt báo trước là hệ thống sẽ tạo phiên bản mới.
- "Lịch sử trình duyệt (N)" mở ra xem mọi lần trình / duyệt / trả lại kèm ghi chú.
- Lọc đề xuất theo quyết định hiện hành (Tất cả / Chưa quyết định / Chấp nhận / Đã sửa / Từ chối, kèm
  số lượng) — hiện khi có từ hai loại trở lên. Trưởng phòng xem riêng phần bị từ chối / đã sửa; chuyên
  viên tìm phần còn chưa quyết định.

## Màn hình của trưởng phòng (việc 4.2)

- **Hàng chờ** ở đầu trang `/contracts`: "Chờ duyệt (N)", trình sớm nhất lên trước. Mỗi dòng: tên hợp
  đồng (cả dòng bấm được), ai trình lúc nào, số rủi ro, chuyên viên đã quyết định ra sao ("chấp nhận 5,
  sửa rồi chấp nhận 1, từ chối 2"), ghi chú khi trình. Không có gì thì "Không có hợp đồng nào chờ
  duyệt." Bên dưới vẫn là bảng mọi hợp đồng.
- **Màn rà soát** khi hợp đồng đang chờ: khung trạng thái nhắc "xem các quyết định … rồi duyệt hoặc trả
  lại"; mỗi đề xuất hiện quyết định của chuyên viên kèm lý do / câu đã sửa (việc 3.4); bộ lọc ở trên.
- Nút **Duyệt** (hộp xác nhận, nhận xét không bắt buộc) và **Trả lại** (nút xác nhận tắt cho tới khi có
  nhận xét). Xong thì trang tải lại: nhãn "Đã duyệt" / "Trả lại", hai nút biến mất, hợp đồng rời hàng
  chờ.

## Kiểm tra

- `backend/tests/test_approvals.py` — 13 test: trình rồi duyệt (khóa quyết định và rà soát lại, hàng
  chờ `?status=da_trinh`, lịch sử, nhật ký không chép ghi chú); trả lại bắt buộc nhận xét rồi trình
  lại; chưa quyết định hết / rà soát lại / đang rà soát thì chưa trình được; không có đề xuất nào thì
  trình được; phiên bản mới chưa rà soát; ai được làm gì (403 / 404 / 409); yêu cầu sai (422 / 401);
  `start_run` từ chối hợp đồng đã trình; khóa dòng hợp đồng; danh sách có `last_approval` và
  `decision_counts` (đổi quyết định chỉ tính quyết định hiện hành); duyệt sinh phiên bản 2 đúng nội dung
  (thay câu, chèn Điều, file Word đọc lại đúng, danh sách, nhật ký); **không có Chấp nhận thì nội dung
  không đổi** (FR-34); không ghi được file thì chưa duyệt (503) và bấm lại được.
- `backend/tests/test_apply.py` — 7 test áp dụng thay đổi: không có Chấp nhận thì bản mới y hệt; thay
  qua chỗ xuống dòng và ngoặc kép khác kiểu; câu gốc kèm tiêu đề; trùng chỗ / nhiều lần / không còn / có
  "…" thì để sửa tay; thông tin các bên, khối ký tên, phụ lục; đánh số Điều chèn (4, 2a, 2b, khoản
  "3.1." → "2b.1.").
- `backend/tests/test_docx_writer.py` — mọi hợp đồng thử đọc lại từ file Word sinh ra cho đúng cấu trúc.
- `backend/tests/test_db.py` — `applied_changes` chỉ có (và bắt buộc có) ở bản `ap_dung`.
- `frontend/src/lib/approvals.test.ts`, `review.test.ts` — điều kiện trình, lần chuyển hiện hành, thứ tự
  hàng chờ, câu tóm tắt quyết định, bộ lọc, chọn bản được rà soát / bản đã duyệt, câu tóm tắt bản đã
  duyệt.
- `frontend/e2e/main-flow.spec.ts` — trình kèm ghi chú → trưởng phòng thấy trong hàng chờ, lọc "Từ chối",
  trả lại (nút xác nhận tắt khi chưa có nhận xét) → chuyên viên thấy nhận xét, đổi quyết định, trình lại
  → trưởng phòng duyệt từ hàng chờ, khung "Bản đã duyệt — phiên bản 2" ("sửa 1 chỗ, chèn 1 điều khoản
  (Điều 18a)"), tải file Word đúng tên, hàng chờ trống, danh sách "Đã duyệt".
