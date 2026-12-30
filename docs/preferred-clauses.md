# Kho điều khoản ưa dùng

Việc 6.1 (Sprint 6, 30/12/2026). Chuyên viên sửa một đề xuất trong hợp đồng thật, câu đã sửa đưa
được vào kho của phòng. Trưởng phòng duyệt xong, các lần rà soát sau dùng câu đó khi viết đoạn sửa
cho hợp đồng cùng loại.

Mã nguồn:

- [review/library.py](../backend/src/legal_agent/review/library.py): quy tắc đề nghị / duyệt, ẩn
  thông tin riêng, chống trùng.
- [api/library.py](../backend/src/legal_agent/api/library.py): API.
- `WithPreferred` trong [retrieval/templates.py](../backend/src/legal_agent/retrieval/templates.py):
  bước đề xuất sửa lấy điều khoản từ kho.
- Giao diện: [propose-clause.tsx](../frontend/src/app/(app)/contracts/[id]/propose-clause.tsx) (trên
  thẻ đề xuất), trang [/preferred-clauses](../frontend/src/app/(app)/preferred-clauses/page.tsx).

## Luồng

```text
Chuyên viên bấm "Sửa" một đề xuất ──► "Đề nghị đưa vào kho"
        │  máy chủ soạn bản nháp: tên các bên → "Bên A" / "Bên B", thông tin riêng → "[…]"
        ▼
Chuyên viên đọc lại, sửa, gửi ──► cho_duyet ──► trưởng phòng ──► da_duyet ──► ngung_dung
                                                     │                 (bắt buộc lý do)
                                                     └──► tu_choi (bắt buộc lý do)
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
| Xem | Mọi người | Trưởng phòng thấy hết. Chuyên viên thấy điều khoản đang dùng / ngừng dùng và đề nghị của chính mình. Tên hợp đồng gốc chỉ hiện với người xem được hợp đồng đó |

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

`details` chỉ ghi mã: số điều khoản, item, loại điều khoản, loại hợp đồng, số hợp đồng gốc, số đề
xuất. Không ghi câu chữ hay lý do, như mọi dòng nhật ký khác ([audit.md](audit.md)).

## API

| Endpoint | Ai | Trả về |
|---|---|---|
| `GET /decisions/{id}/preferred-clause-draft` | Chuyên viên đã sửa | Bản nháp đã ẩn thông tin riêng, loại hợp đồng, loại điều khoản, X là Bên nào, giới hạn độ dài. Không ghi gì. Đã đề nghị: 409 |
| `POST /decisions/{id}/preferred-clause` | Chuyên viên đã sửa | 201 + điều khoản. Còn thông tin riêng: 422. Trùng: 409. Không phải quyết định "Sửa" hiện hành: 409 |
| `GET /preferred-clauses?status=&contract_type=&clause_type=` | Mọi người | Danh sách, mới đề nghị trước, lọc theo quyền |
| `POST /preferred-clauses/{id}/review` | Trưởng phòng | `{"action": "duyet" \| "tu_choi" \| "ngung_dung", "note": …}`. Từ chối, ngừng dùng thiếu lý do: 422. Sai trạng thái (kể cả bấm hai lần): 409 |

`DecisionOut.preferred_clause` (trong kết quả rà soát và lịch sử quyết định) cho biết câu đã sửa đang
ở đâu trong kho: số điều khoản, trạng thái, lý do từ chối / ngừng dùng.

## Giao diện

- **Thẻ đề xuất.** Có quyết định "Sửa rồi chấp nhận" của chính mình thì có nút "Đề nghị đưa vào kho".
  Bấm nút mở biểu mẫu ngay trong thẻ, gồm tên, câu chữ (bản nháp) và "vì sao nên dùng". Đề nghị rồi
  thì thẻ ghi trạng thái, ví dụ "Trưởng phòng không đưa vào kho: Mức phạt riêng của đối tác này".
- **Trang "Kho điều khoản"** (`/preferred-clauses`, trên thanh điều hướng của cả hai vai trò). Lọc
  theo trạng thái. Mặc định trưởng phòng xem đề nghị đang chờ, chuyên viên xem điều khoản đang dùng.
  Trưởng phòng có nút "Duyệt vào kho", "Từ chối", "Ngừng dùng"; hai nút sau bắt buộc lý do.
- **Nhật ký chung** có thêm nhóm "Kho điều khoản".

Giao diện quản lý đầy đủ (tìm kiếm, sửa điều khoản đã duyệt, gộp điều khoản gần giống) để việc 6.5.

## Test

- 7 test quy tắc và API ([test_library.py](../backend/tests/test_library.py)): ẩn danh, chặn thông
  tin riêng, quyền, chuyển trạng thái, chống trùng (cả quyết định giữ từ bản trước), xóa hợp đồng,
  xếp hạng.
- 4 test bước đề xuất sửa ([test_agent.py](../backend/tests/test_agent.py)). Điều khoản ưa dùng đứng
  trước Điều mẫu và con số của nó được nhận. Không đúng loại hợp đồng hay loại điều khoản thì không
  đưa vào.
- 1 test API rà soát ([test_reviews.py](../backend/tests/test_reviews.py)): chỉ điều khoản đang dùng
  tới được LLM, điều khoản ngừng dùng thì không.
- 4 test giao diện ([library.test.ts](../frontend/src/lib/library.test.ts)) và 2 test đầu-cuối
  ([main-flow.spec.ts](../frontend/e2e/main-flow.spec.ts)). Chuyên viên sửa rồi đề nghị; điền lại
  email thì bị chặn; trưởng phòng duyệt; nhật ký ghi lại; thẻ đề xuất hiện "Đã vào kho".

## Giới hạn

- **Chưa đo bằng LLM thật** việc đoạn sửa có theo câu chữ trong kho không, và tỷ lệ chấp nhận có tăng
  không. Trang "Ghi chú checklist" của việc 6.2 có tỷ lệ chấp nhận theo item
  ([item-notes.md](item-notes.md)).
- Đề nghị xong không sửa được. Trưởng phòng thấy chưa ổn thì từ chối kèm lý do, chuyên viên đề nghị
  lại câu mới.
- Mỗi lần rà soát đọc toàn bộ kho đang dùng. Kho lên hàng nghìn điều khoản thì cần lọc ngay trong câu
  truy vấn (đã có index `status, contract_type`).
