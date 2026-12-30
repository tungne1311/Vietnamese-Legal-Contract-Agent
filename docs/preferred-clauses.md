# Kho điều khoản ưa dùng

Việc 6.1 (Sprint 6, 30/12/2026). Chuyên viên sửa một đề xuất trong hợp đồng thật, câu đã sửa đưa
được vào kho của phòng. Trưởng phòng duyệt xong, các lần rà soát sau dùng câu đó khi viết đoạn sửa
cho hợp đồng cùng loại. Việc 6.5 thêm phần quản lý: tìm theo chữ, sửa điều khoản đang dùng, gộp điều
khoản gần giống ([Quản lý kho](#quản-lý-kho-việc-65)). Kho là một phần của "Bộ nhớ tổ chức"
([frontend.md](frontend.md#bộ-nhớ-tổ-chức-việc-65)).

Mã nguồn:

- [review/library.py](../backend/src/legal_agent/review/library.py): quy tắc đề nghị / duyệt, ẩn
  thông tin riêng, chống trùng.
- [api/library.py](../backend/src/legal_agent/api/library.py): API.
- `WithPreferred` trong [retrieval/templates.py](../backend/src/legal_agent/retrieval/templates.py):
  bước đề xuất sửa lấy điều khoản từ kho.
- Giao diện: [propose-clause.tsx](../frontend/src/app/(app)/contracts/[id]/propose-clause.tsx) (trên
  thẻ đề xuất), trang [/preferred-clauses](../frontend/src/app/(app)/preferred-clauses/page.tsx) với
  [revise-form.tsx](../frontend/src/app/(app)/preferred-clauses/revise-form.tsx) (sửa) và
  [merge-actions.tsx](../frontend/src/app/(app)/preferred-clauses/merge-actions.tsx) (gộp).

## Luồng

```text
Chuyên viên bấm "Sửa" một đề xuất ──► "Đề nghị đưa vào kho"
        │  máy chủ soạn bản nháp: tên các bên → "Bên A" / "Bên B", thông tin riêng → "[…]"
        ▼
Chuyên viên đọc lại, sửa, gửi ──► cho_duyet ──► trưởng phòng ──► da_duyet ──► ngung_dung
                                                     │                 (bắt buộc lý do)
                                                     └──► tu_choi (bắt buộc lý do)

Việc 6.5, trưởng phòng với điều khoản đang dùng:
  Sửa  ──► bản sửa mới (da_duyet, replaces_id = bản cũ); bản cũ ──► ngung_dung "Thay bằng bản sửa #N"
  Gộp  ──► điều khoản bỏ ──► ngung_dung (merged_into_id = điều khoản giữ) "Gộp vào điều khoản #N"
```

| Trạng thái | Giao diện | Bước đề xuất sửa dùng? |
|---|---|---|
| `cho_duyet` | Chờ trưởng phòng duyệt | Không |
| `da_duyet` | Đang dùng | **Có** |
| `tu_choi` | Bị từ chối (kèm lý do) | Không |
| `ngung_dung` | Ngừng dùng (kèm lý do) | Không, từ lần rà soát sau. Vẫn ở kho để tra lại |

Ví dụ: ở Điều 17 của HD-DV-03, chuyên viên sửa đề xuất CH-23 thành "Mỗi Bên có quyền đơn phương
chấm dứt Hợp đồng khi Bên kia vi phạm nghiêm trọng nghĩa vụ và không khắc phục trong 30 ngày, thông
báo qua email phaply@doitac.vn." Bản nháp đưa vào kho có "… thông báo qua email […]." Kho ghi điều
khoản này với loại hợp đồng `dich_vu`, loại điều khoản `cham_dut`, item CH-23, "X là Bên A". Sau khi
trưởng phòng duyệt, mỗi lần rà soát hợp đồng dịch vụ có rủi ro về chấm dứt đều được LLM thấy câu này
trước điều khoản mẫu của X.

## Ai làm được gì

Máy chủ kiểm tra mọi quyền. Gọi thẳng API cũng không lách được.

| Việc | Ai | Điều kiện |
|---|---|---|
| Đề nghị | Chuyên viên phụ trách hợp đồng, đúng người đã sửa | Quyết định "Sửa rồi chấp nhận" **hiện hành** của đề xuất (đổi ý sau đó thì không đề nghị được nữa). Đề xuất có loại điều khoản (không phải rủi ro ngoài checklist), hợp đồng thuộc 3 loại của kho, biết X là Bên nào |
| Duyệt / từ chối | Trưởng phòng | Đề nghị đang chờ |
| Ngừng dùng | Trưởng phòng | Điều khoản đang dùng |
| Sửa (việc 6.5) | Trưởng phòng | Điều khoản đang dùng. Câu mới qua cùng bộ chặn thông tin riêng và chống trùng như lúc đề nghị |
| Gộp (việc 6.5) | Trưởng phòng | Hai điều khoản đang dùng, cùng loại hợp đồng và loại điều khoản |
| Xem, tìm | Mọi người | Trưởng phòng thấy hết. Chuyên viên thấy điều khoản đang dùng / ngừng dùng và đề nghị của chính mình. Tên hợp đồng gốc chỉ hiện với người xem được hợp đồng đó |

Hợp đồng đã trình hoặc đã duyệt vẫn đề nghị được: lúc đã chốt câu chữ thường là lúc nên đưa vào kho.

## Ẩn thông tin riêng

Câu đã sửa lấy từ hợp đồng thật. Kho dùng cho mọi hợp đồng cùng loại, nên tên, mã số của đối tác
không được nằm trong kho.

1. **Bản nháp**: chạy bộ ẩn danh của hợp đồng gốc (cùng bộ dùng trước khi gửi LLM,
   [llm/redact.py](../backend/src/legal_agent/llm/redact.py)). Tên các bên thành "Bên A" / "Bên B".
   Mọi chỗ khác bộ ẩn danh đã che (họ tên người đại diện, người ký, người liên hệ; dãy từ 9 chữ số;
   email; điện thoại; địa chỉ) thành "[…]".
2. **Lúc gửi**: chuyên viên có thể gõ lại thông tin. Máy chủ chạy lại bộ ẩn danh trên tên + câu chữ
   và trả 422 nếu còn tên các bên, họ tên người, email, số điện thoại, hoặc mã số thuế / số tài khoản /
   số giấy tờ. Lời báo ví dụ: "Câu còn thông tin riêng của hợp đồng (email): thay bằng “[…]” hoặc
   “Bên A” / “Bên B” trước khi đề nghị".
3. **Không chặn địa chỉ, địa danh.** Bản nháp đã thay. Chuyên viên gõ lại thì coi là có chủ ý, ví dụ
   "giao hàng tại kho Bên A ở Hà Nội".

Bộ ẩn danh chỉ biết những gì đọc được từ hợp đồng gốc: tên một bên thứ ba chỉ nhắc trong thân hợp
đồng thì không bắt được. Vì vậy trưởng phòng vẫn phải đọc lại trước khi duyệt.

## Chống trùng

- Mỗi quyết định chỉ đề nghị một lần (UNIQUE `decision_id`). Quyết định giữ từ lần rà soát bản trước
  (việc 5.2) tính là cùng quyết định gốc.
- Kho đã có đúng câu này (bỏ khác biệt khoảng trắng, chữ hoa) cho cùng loại hợp đồng + loại điều
  khoản, đang chờ hoặc đang dùng: 409.
- Bị từ chối thì đề nghị lại được: sửa lại đề xuất (thêm quyết định mới) rồi đề nghị câu mới.

## Bước đề xuất sửa dùng kho thế nào

- **Đọc một lần lúc bắt đầu rà soát.** Lần rà soát nhận ảnh chụp các điều khoản đang dùng. Trưởng
  phòng duyệt hay ngừng dùng giữa chừng không làm đổi lần đang chạy.
- **Chọn.** Lọc đúng loại hợp đồng + loại điều khoản của item, xếp theo độ gần với đoạn có rủi ro
  (cùng mô hình nhúng với kho mẫu, [templates.md](templates.md)). Lấy tối đa 2 điều khoản ưa dùng,
  rồi tới tối đa 2 Điều mẫu của X.
- **Câu hỏi cho LLM.** Mỗi điều khoản ghi rõ nguồn: "Điều khoản ưa dùng của X, trưởng phòng đã duyệt
  (đã đổi cách gọi các bên theo hợp đồng này: X là "Bên A"): …". Từ việc 6.3, "Bên A" / "Bên B" của
  điều khoản được đổi theo cách gọi của hợp đồng đang xét trước khi gửi ([style.md](style.md)). Điều khoản ưa dùng không bị cắt bớt (tên tối đa 200 ký
  tự, câu chữ tối đa 1.500). Quy tắc 5 của lời dặn: có điều khoản ưa dùng hợp với rủi ro thì viết
  đoạn sửa theo câu chữ đó, chỉ đổi cho khớp hợp đồng đang xét. "[…]" thì điền bằng thông tin của
  hợp đồng đang xét nếu có, không thì giữ "[…]".
- **Con số.** Con số trong điều khoản ưa dùng là nguồn hợp lệ cho đoạn sửa, như con số trong Điều
  mẫu. Ví dụ: kho có "không khắc phục trong 45 ngày" thì đoạn sửa ghi 45 ngày được nhận. Không có
  điều khoản đó trong kho thì bị loại vì "con số không rõ nguồn: 45".
- **Rà soát bản sửa (việc 5.2).** Kho không nằm trong dấu vân tay của lần rà soát. Kho đổi thì phần
  không đổi của hợp đồng vẫn giữ đề xuất cũ, không hỏi lại LLM. Lời dặn thì có đổi (quy tắc 5), nên
  lần rà soát bản sửa đầu tiên sau khi deploy việc 6.1 là rà soát toàn bộ.

## Quản lý kho (việc 6.5)

Câu chữ trong kho **không bao giờ sửa tại chỗ**. Sửa hay gộp đều để lại điều khoản cũ (ngừng dùng)
cùng liên kết tới điều khoản thay nó, nên tra lại được câu nào đã dùng lúc nào. Hai cột mới của
`preferred_clauses` (migration 0012, [database.md](database.md)):

| Cột | Nghĩa | Ràng buộc |
|---|---|---|
| `replaces_id` | Bản sửa này thay cho điều khoản nào | UNIQUE: mỗi điều khoản chỉ có một bản sửa (bấm hai lần cùng lúc: 409). Khác chính nó |
| `merged_into_id` | Điều khoản này đã gộp vào điều khoản nào | Chỉ khi `ngung_dung`; khác chính nó |

Cả hai là khóa ngoại tới chính bảng, `ON DELETE RESTRICT`: điều khoản đã được tham chiếu thì không
xóa được (điều khoản đang dùng / ngừng dùng vốn không xóa theo hợp đồng).

### Tìm

Ô tìm trên trang kho (`?q=`). Mọi từ của câu tìm phải là đầu một từ trong tên, câu chữ, "vì sao nên
dùng", item, tên loại hợp đồng, tên loại điều khoản hoặc mã điều khoản. Bỏ dấu và không phân biệt
hoa thường: "cham dut khac phuc" khớp "Chấm dứt khi vi phạm không khắc phục", "pha" khớp "Phạt" (đang
gõ dở), "hat" thì không. Tìm trong bộ nhớ máy chủ sau khi lọc theo quyền và trạng thái, đủ nhanh với
kho vài chục điều khoản.

### Sửa

Trưởng phòng bấm "Sửa" trên một điều khoản đang dùng, đổi tên, câu chữ hoặc loại điều khoản, ghi lý do
(không bắt buộc). Máy chủ:

1. Từ chối nếu không đổi gì (409 "Chưa sửa gì so với điều khoản #N"; so như chống trùng: bỏ khác
   biệt khoảng trắng, chữ hoa).
2. Loại điều khoản phải có trong checklist của **loại hợp đồng** của điều khoản (409). Danh sách chọn
   lấy từ `GET /clause-types`, đã lọc theo loại hợp đồng.
3. Chạy lại bộ chặn thông tin riêng: các mẫu nhận ra được không cần hợp đồng (email, điện thoại, dãy
   từ 9 chữ số, họ tên sau "Ông" / "Bà") và, nếu hợp đồng gốc còn, thông tin riêng của hợp đồng đó
   (tên các bên, họ tên người đại diện…) như lúc đề nghị (422).
4. Chống trùng với các điều khoản khác của kho (409).
5. Thêm bản sửa: `da_duyet`, `replaces_id` = bản cũ, giữ nguồn của bản cũ (người đề nghị, lúc đề nghị,
   hợp đồng gốc, item, "vì sao nên dùng"); người duyệt là trưởng phòng, lý do sửa ghi ở `review_note`.
   Bản cũ thành `ngung_dung` với lý do "Thay bằng bản sửa #N: …".

Lần rà soát sau chỉ thấy bản sửa. Thẻ đề xuất của chuyên viên đã đề nghị câu cũ cho biết bản hiện nay:
`DecisionOut.preferred_clause` đi theo chuỗi sửa / gộp tới điều khoản đang thay cho câu đó.

### Gộp điều khoản gần giống

Hai chuyên viên đề nghị hai câu gần như nhau cho cùng một chỗ thì bước đề xuất sửa phí chỗ cho hai bản.
`GET /preferred-clauses/similar` liệt kê các cặp điều khoản **đang dùng**, cùng loại hợp đồng + loại
điều khoản, câu chữ giống từ 80% (`SIMILAR_MIN`). Độ giống: `difflib.SequenceMatcher` trên dãy từ đã bỏ
dấu, viết thường; giống nhất trước. Kho vài chục điều khoản nên so từng cặp trong mỗi nhóm.

Trang kho hiện các cặp này ở mục "Điều khoản gần giống nhau" (chỉ trưởng phòng, khi xem điều khoản
đang dùng mà không tìm gì): hai câu đặt chồng kiểu track-changes, chỗ khác tô màu, rồi hai nút "Giữ #A,
gộp #B vào" / "Giữ #B, gộp #A vào". Bấm thì hỏi lại kèm ô ghi chú (không bắt buộc). Điều khoản bỏ thành
`ngung_dung`, `merged_into_id` = điều khoản giữ, lý do "Gộp vào điều khoản #N: …". Điều khoản giữ không
đổi gì.

Ví dụ trong test đầu-cuối: câu ở trên (Điều 17, HD-DV-03) và câu "… không khắc phục trong 30 ngày,
thông báo bằng văn bản cho Bên kia." giống 88%.

### Trên thẻ điều khoản

Dòng "Liên quan" nối các điều khoản: "Bản sửa của #5", "Đã thay bằng bản sửa #9", "Đã gộp vào #3",
"Gộp từ #7, #8". Mỗi mã là liên kết tới thẻ đó ở bộ lọc "Tất cả". Bản sửa ghi "Sửa và duyệt: …" thay
cho "Duyệt: …".

## Vì sao chỉ lưu trong PostgreSQL

Kế hoạch ban đầu ghi "PostgreSQL + Qdrant". Đã đổi, với hai lý do:

1. **Riêng tư.** Câu chữ trong kho lấy từ hợp đồng thật, dù đã ẩn thông tin riêng. Trên cloud,
   Qdrant là Qdrant Cloud, nằm ngoài hạ tầng của X. Quy tắc từ việc 2.7: trên đó chỉ có dữ liệu giả
   định (hợp đồng mẫu) và văn bản luật công khai ([security.md](security.md)).
2. **Không cần.** Kho của một phòng có vài chục điều khoản. Máy chủ lọc và xếp hạng ngay trong bộ
   nhớ, mỗi điều khoản chỉ nhúng một lần mỗi máy (bộ nhớ đệm vector dùng chung giữa các lần rà soát).

Nguồn "mẫu của X" trong kế hoạch vẫn ở chỗ cũ: kho mẫu trong Qdrant (việc 2.6). Bước đề xuất sửa đọc
cả hai nguồn.

## Xóa hợp đồng theo yêu cầu

| Điều khoản từ hợp đồng bị xóa | Xử lý |
|---|---|
| Đang chờ, bị từ chối | Xóa cùng hợp đồng |
| Đang dùng, ngừng dùng | Giữ lại: đã ẩn thông tin riêng và đã được duyệt. Mất liên kết tới hợp đồng và quyết định gốc (`ON DELETE SET NULL`) |

## Nhật ký

| Hành động | Nhóm | Ví dụ câu mô tả |
|---|---|---|
| `de_nghi_kho` | Hợp đồng (nhật ký của hợp đồng gốc) | Đề nghị đưa điều khoản #5 (CH-23, Tạm ngừng, chấm dứt, đơn phương chấm dứt) vào kho điều khoản ưa dùng |
| `duyet_kho` | Kho điều khoản | Duyệt điều khoản #5 (CH-23, Tạm ngừng, chấm dứt, đơn phương chấm dứt) vào kho điều khoản ưa dùng |
| `tu_choi_kho` | Kho điều khoản | Từ chối đưa điều khoản #5 (…) vào kho điều khoản ưa dùng |
| `ngung_dung_kho` | Kho điều khoản | Ngừng dùng điều khoản #5 (…) trong kho điều khoản ưa dùng |
| `sua_kho` (việc 6.5) | Kho điều khoản | Sửa câu chữ trong kho điều khoản ưa dùng: điều khoản #9 (CH-23, …) thay cho điều khoản #5 |
| `gop_kho` (việc 6.5) | Kho điều khoản | Gộp điều khoản #7 (CH-23, …) vào điều khoản #5 |

`details` chỉ ghi mã: số điều khoản, item, loại điều khoản, loại hợp đồng, số hợp đồng gốc, số đề
xuất. Không ghi câu chữ hay lý do, như mọi dòng nhật ký khác ([audit.md](audit.md)).

## API

| Endpoint | Ai | Trả về |
|---|---|---|
| `GET /decisions/{id}/preferred-clause-draft` | Chuyên viên đã sửa | Bản nháp đã ẩn thông tin riêng, loại hợp đồng, loại điều khoản, X là Bên nào, giới hạn độ dài. Không ghi gì. Đã đề nghị: 409 |
| `POST /decisions/{id}/preferred-clause` | Chuyên viên đã sửa | 201 + điều khoản. Còn thông tin riêng: 422. Trùng: 409. Không phải quyết định "Sửa" hiện hành: 409 |
| `GET /preferred-clauses?status=&contract_type=&clause_type=&q=` | Mọi người | Danh sách, mới đề nghị trước, lọc theo quyền. `q` (≤ 200 ký tự): tìm theo chữ, bỏ dấu được. Mỗi điều khoản có `replaces_id`, `replaced_by_id`, `merged_into_id`, `merged_ids` |
| `POST /preferred-clauses/{id}/review` | Trưởng phòng | `{"action": "duyet" \| "tu_choi" \| "ngung_dung", "note": …}`. Từ chối, ngừng dùng thiếu lý do: 422. Sai trạng thái (kể cả bấm hai lần): 409 |
| `POST /preferred-clauses/{id}/revise` (6.5) | Trưởng phòng | `{"title", "body", "clause_type", "reason"}` → 201 + bản sửa. Không đang dùng, không đổi gì, trùng, sai loại điều khoản: 409. Còn thông tin riêng: 422 |
| `POST /preferred-clauses/{id}/merge` (6.5) | Trưởng phòng | `{"into_id", "note"}`: gộp `{id}` vào `into_id` → điều khoản đã gộp. Không cùng loại, không đang dùng: 409 |
| `GET /preferred-clauses/similar` (6.5) | Trưởng phòng | Các cặp gần giống `{first, second, similarity}`, giống nhất trước |
| `GET /clause-types` (6.5) | Mọi người | Loại điều khoản của checklist và các loại hợp đồng có nó (không có "Rủi ro ngoài checklist") |

`DecisionOut.preferred_clause` (trong kết quả rà soát và lịch sử quyết định) cho biết câu đã sửa đang
ở đâu trong kho: số điều khoản, trạng thái, lý do từ chối / ngừng dùng.

## Giao diện

- **Thẻ đề xuất.** Có quyết định "Sửa rồi chấp nhận" của chính mình thì có nút "Đề nghị đưa vào kho".
  Bấm nút mở biểu mẫu ngay trong thẻ, gồm tên, câu chữ (bản nháp) và "vì sao nên dùng". Đề nghị rồi
  thì thẻ ghi trạng thái, ví dụ "Trưởng phòng không đưa vào kho: Mức phạt riêng của đối tác này".
- **Trang "Kho điều khoản"** (`/preferred-clauses`). Từ việc 6.5 nằm dưới mục "Bộ nhớ" của thanh
  điều hướng (cả hai vai trò), trên thanh con "Tổng quan · Kho điều khoản · Ghi chú checklist". Ô tìm
  và bộ lọc trạng thái, cả hai nằm trên địa chỉ trang. Mặc định trưởng phòng xem đề nghị đang chờ,
  chuyên viên xem điều khoản đang dùng. Trưởng phòng có nút "Duyệt vào kho", "Từ chối" (đề nghị đang
  chờ), "Sửa", "Ngừng dùng" (điều khoản đang dùng); từ chối và ngừng dùng bắt buộc lý do. Mục "Điều
  khoản gần giống nhau" ở đầu trang khi có cặp cần gộp.
- **Trang "Bộ nhớ tổ chức"** (`/memory`) đếm điều khoản đang dùng theo loại hợp đồng, báo đề nghị đang
  chờ và số cặp gần giống ([frontend.md](frontend.md#bộ-nhớ-tổ-chức-việc-65)).
- **Nhật ký chung** có thêm nhóm "Kho điều khoản".

## Test

- 7 test quy tắc và API ([test_library.py](../backend/tests/test_library.py)): ẩn danh, chặn thông
  tin riêng, quyền, chuyển trạng thái, chống trùng (cả quyết định giữ từ bản trước), xóa hợp đồng,
  xếp hạng.
- 8 test quản lý kho ([test_library_manage.py](../backend/tests/test_library_manage.py), việc 6.5):
  sửa (quyền, liên kết, lý do, bấm hai lần, không đổi gì, sai loại điều khoản kể cả loại của hợp đồng
  khác, nhật ký); chặn thông tin riêng và tên các bên của hợp đồng gốc khi sửa; thẻ đề xuất đi theo
  bản sửa; cặp gần giống và gộp; gộp rồi sửa thì chuỗi vẫn tới điều khoản hiện nay; tìm bỏ dấu; danh
  sách loại điều khoản; quy ước văn phong. 2 dòng sai trong [test_db.py](../backend/tests/test_db.py)
  cho hai ràng buộc CHECK mới.
- 4 test bước đề xuất sửa ([test_agent.py](../backend/tests/test_agent.py)). Điều khoản ưa dùng đứng
  trước Điều mẫu và con số của nó được nhận. Không đúng loại hợp đồng hay loại điều khoản thì không
  đưa vào.
- 1 test API rà soát ([test_reviews.py](../backend/tests/test_reviews.py)): chỉ điều khoản đang dùng
  tới được LLM, điều khoản ngừng dùng thì không.
- 7 test giao diện ([library.test.ts](../frontend/src/lib/library.test.ts)) và 3 test đầu-cuối
  ([main-flow.spec.ts](../frontend/e2e/main-flow.spec.ts)). Chuyên viên sửa rồi đề nghị; điền lại
  email thì bị chặn; trưởng phòng duyệt; nhật ký ghi lại; thẻ đề xuất hiện "Đã vào kho". Việc 6.5:
  chuyên viên đề nghị câu gần giống, trưởng phòng thấy trên trang Bộ nhớ, duyệt, gộp; tìm không dấu
  ở bộ lọc đang dùng và "Tất cả"; sửa câu chữ thành bản sửa, bản cũ ghi "Thay bằng bản sửa"; nhật ký
  ghi việc sửa, gộp mà không chép câu chữ.

## Giới hạn

- **Chưa đo bằng LLM thật** việc đoạn sửa có theo câu chữ trong kho không, và tỷ lệ chấp nhận có tăng
  không. Trang "Ghi chú checklist" của việc 6.2 có tỷ lệ chấp nhận theo item
  ([item-notes.md](item-notes.md)).
- Chuyên viên không sửa được đề nghị đã gửi. Trưởng phòng thấy chưa ổn thì từ chối kèm lý do (chuyên
  viên đề nghị lại câu mới), hoặc duyệt rồi tự sửa (việc 6.5). Chỉ điều khoản đang dùng mới sửa được.
- Gộp không hoàn tác được trên giao diện: điều khoản đã gộp ở trạng thái ngừng dùng. Cần dùng lại thì
  đề nghị lại câu đó.
- Gợi ý gộp chỉ so câu chữ theo từ, không so nghĩa: hai câu cùng ý nhưng viết khác hẳn thì không được
  gợi ý; hai câu gần giống nhau về chữ nhưng khác một con số quan trọng (30 ngày / 15 ngày) thì vẫn
  được gợi ý. Trưởng phòng đọc phần tô màu trước khi gộp.
- Mỗi lần rà soát đọc toàn bộ kho đang dùng. Kho lên hàng nghìn điều khoản thì cần lọc ngay trong câu
  truy vấn (đã có index `status, contract_type`).
