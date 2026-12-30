# Học từ quyết định: ghi chú áp dụng của checklist

Việc 6.2 (Sprint 6, 30/12/2026). Luật sư từ chối một đề xuất thì phải ghi lý do. Trưởng phòng xem
các lý do đó, gom theo từng item checklist. Đọc xong, trưởng phòng viết một **ghi chú áp dụng** cho
item, ví dụ "X chấp nhận mức phạt tới 8% trong hợp đồng dịch vụ đã đàm phán; chỉ coi là rủi ro khi
cao hơn". Từ lần rà soát sau, Agent đọc ghi chú này kèm câu hỏi của item đó. Hệ thống cũng đo tỷ lệ
chấp nhận của item trước và sau khi có ghi chú.

Mã nguồn:

- [review/item_notes.py](../backend/src/legal_agent/review/item_notes.py): quy tắc viết / bỏ ghi chú,
  gom quyết định theo item.
- [api/item_notes.py](../backend/src/legal_agent/api/item_notes.py): API.
- `ContractAgent(item_notes=…)` trong [review/agent.py](../backend/src/legal_agent/review/agent.py):
  đưa ghi chú vào câu hỏi và bước đề xuất sửa.
- Giao diện: trang [/checklist-notes](../frontend/src/app/(app)/checklist-notes/page.tsx).

## Luồng

1. Luật sư từ chối đề xuất trên màn rà soát, kèm lý do (đã có từ việc 3.4).
2. Trưởng phòng mở "Ghi chú checklist". Mỗi item có một thẻ: số đề xuất, số chấp nhận / sửa rồi
   chấp nhận / từ chối / chưa quyết định, tỷ lệ chấp nhận trước và sau khi có ghi chú. Thẻ cũng có
   20 lý do từ chối mới nhất, mỗi lý do kèm người từ chối, ngày và đường dẫn tới hợp đồng.
3. Thấy lý do lặp lại, trưởng phòng viết ghi chú cho item đó: một quy tắc chung, tối đa 600 ký tự.
4. Mỗi lần rà soát đọc các ghi chú đang dùng lúc bắt đầu. Đổi ghi chú giữa chừng không ảnh hưởng lần
   đang chạy. Agent thêm ghi chú vào câu hỏi của đúng item đó.
5. Lần rà soát ghi lại mã ghi chú đã dùng (`review_runs.diagnostics.item_notes`, vd
   `{"CH-13": 4}`). Quyết định trên lần rà soát đó được tính vào tỷ lệ "có ghi chú".

## Vì sao người viết, không để LLM tóm tắt

- **Không tốn tiền, không gửi thêm gì ra ngoài.** Lý do từ chối do luật sư viết tự do, có thể chứa
  tên đối tác hay con số của một hợp đồng cụ thể. Lý do không bao giờ được gửi cho LLM, cũng không tự
  vào prompt. Chỉ câu ghi chú trưởng phòng viết mới vào prompt, và câu đó được kiểm thông tin riêng
  trước khi lưu.
- **Có người chịu trách nhiệm.** Ghi chú đổi cách Agent trả lời ở mọi hợp đồng sau. Vì vậy chỉ trưởng
  phòng viết được, giống quy tắc duyệt kho điều khoản ưa dùng (việc 6.1). Nhật ký ghi ai viết, lúc
  nào.
- **Lý do từ chối thường riêng cho một hợp đồng.** Ví dụ "Khoản 12.5 sẽ sửa khi đàm phán vòng sau".
  Tự động gom những lý do như vậy dễ biến một quyết định riêng thành quy tắc chung.

## Ai làm được gì

| Việc | Chuyên viên | Trưởng phòng |
|---|---|---|
| Xem quyết định gom theo item, lý do từ chối (`GET /checklist-feedback`) | — | ✅ |
| Xem ghi chú, cả bản đã thôi dùng (`GET /item-notes`) | ✅ (ghi chú đi kèm mọi lần rà soát nên ai cũng cần biết) | ✅ |
| Viết / sửa ghi chú | — | ✅ |
| Bỏ ghi chú (bắt buộc lý do) | — | ✅ |

Quyền kiểm ở máy chủ: chuyên viên gọi thẳng API thì nhận 403.

## Item nào có ghi chú được

Chỉ item được hỏi LLM: `check_method` là `llm` (câu hỏi đánh giá) hoặc `rule` (LLM trích giá trị, code
so ngưỡng). Item khác không có câu hỏi nào để ghi chú đi kèm, nên máy chủ trả 422 kèm lý do:

- `missing` (thiếu điều khoản), `can_cu` (phần căn cứ): code kiểm. Muốn đổi thì sửa checklist.
- `ngoai_checklist`: không có câu hỏi riêng.

Trang vẫn hiện các item này cùng lý do từ chối, chỉ không có nút viết ghi chú.

## Kiểm thông tin riêng

Ghi chú đi kèm câu hỏi ở **mọi** lần rà soát, của mọi hợp đồng. Vì vậy máy chủ chặn (422) câu có:

- họ tên người sau "Ông" / "Bà";
- email;
- số điện thoại;
- dãy từ 9 chữ số (mã số thuế, số tài khoản, số giấy tờ).

Hàm kiểm là `private_patterns` trong [llm/redact.py](../backend/src/legal_agent/llm/redact.py). Hàm này
không biết hợp đồng nào, nên **không nhận ra tên công ty hay địa chỉ**. Ô nhập nhắc trưởng phòng tự bỏ
những thông tin đó.

## Agent dùng ghi chú thế nào

- **Bước hỏi.** Câu hỏi của item có thêm dòng "Ghi chú áp dụng của X (trưởng phòng viết, rút từ các
  lần luật sư từ chối đề xuất này): …", ngay sau "Lưu ý" của checklist. Lời dặn có mục mới (C):
  - Theo ghi chú khi trả lời đúng câu hỏi đó, trừ khi câu chữ trái quy định bắt buộc của luật. Khi
    đó vẫn trả lời theo luật.
  - Ghi chú không đổi câu hỏi và không áp dụng cho câu hỏi khác.
  - Với câu hỏi trích giá trị, vẫn chép đúng con số của hợp đồng; code tự so ngưỡng. Ví dụ CH-13
    "phạt vượt 8%" là ngưỡng luật nên ghi chú không làm mất cảnh báo trái luật.
- **Bước đề xuất sửa.** Thông tin rủi ro gửi cho bước này có thêm dòng ghi chú, sau "Hướng sửa của X".
  Lời dặn có quy tắc 6: viết đoạn sửa theo ghi chú, miễn vẫn đúng luật. Con số trong ghi chú là nguồn
  hợp lệ, như con số trong hướng sửa (quy tắc 3, kiểm bằng code).
- **Dấu vân tay** của Agent (việc 5.2) tính cả ghi chú. Thêm, sửa hay bỏ một ghi chú thì lần rà soát
  bản sửa tiếp theo là rà soát **toàn bộ**, không dùng lại kết quả cũ: câu trả lời có thể đã đổi theo
  ghi chú. Lần triển khai việc này cũng đổi lời dặn, nên lần rà soát bản sửa đầu tiên sau triển khai
  cũng là rà soát toàn bộ.

## Đo tỷ lệ chấp nhận trước / sau

Tỷ lệ chấp nhận của một item = (chấp nhận + sửa rồi chấp nhận) / số đề xuất đã quyết định. Tính từ
database, không gọi LLM:

- Chỉ tính lần rà soát đã xong (`xong`), theo **quyết định hiện hành**: đổi ý thì chỉ tính lần cuối.
- Đề xuất chép từ lần rà soát bản trước kèm quyết định chép theo (việc 5.2) không đếm lại. Luật sư
  quyết định lại trên đề xuất đó thì mới đếm.
- "Chưa có ghi chú": lần rà soát không dùng ghi chú nào cho item. "Có ghi chú": lần rà soát đã dùng
  một ghi chú bất kỳ của item (`diagnostics.item_notes`).

Đây là số quan sát, không phải thí nghiệm có đối chứng. Hai nhóm là các hợp đồng khác nhau, và lúc
đầu mỗi item chỉ có vài quyết định. Ghi chú cũng có thể khiến Agent ít nêu rủi ro hơn, điều mà tỷ lệ
chấp nhận không thấy. Cần đọc tỷ lệ cùng số đề xuất.

## Lưu trữ

Bảng `item_notes` (migration 0010, [database.md](database.md)):

- Mỗi item tối đa **một ghi chú đang dùng**: index UNIQUE một phần trên `item` khi `retired_at IS NULL`.
- **Sửa** là thêm bản mới, có `replaces_id` trỏ về bản cũ. Bản cũ có `retired_at` / `retired_by`,
  `retire_note` để trống. Câu giống hệt bản đang dùng (không tính khoảng trắng, hoa thường) thì 409.
- **Bỏ** là đóng bản đang dùng, không có bản mới; `retire_note` là lý do bắt buộc.
- Hai trưởng phòng cùng lưu: khóa dòng đang dùng (`FOR UPDATE`), người sau chờ người trước. Item chưa
  có ghi chú thì index UNIQUE chặn bản thứ hai (409, "tải lại trang").
- Ghi chú không gắn với hợp đồng nào. Xóa hợp đồng theo yêu cầu không ảnh hưởng ghi chú. Lý do từ
  chối nằm trong bảng quyết định nên bị xóa cùng hợp đồng.

## Nhật ký

| Hành động | Nhóm | Ví dụ câu mô tả |
|---|---|---|
| `ghi_chu_item` | Ghi chú checklist | Viết ghi chú áp dụng cho CH-13 (Phạt vi phạm) · Sửa ghi chú áp dụng cho CH-13 (Phạt vi phạm) |
| `bo_ghi_chu_item` | Ghi chú checklist | Bỏ ghi chú áp dụng của CH-13 (Phạt vi phạm) |

`details` chỉ ghi mã: item, số ghi chú, số bản được thay. Không ghi câu ghi chú hay lý do bỏ
([audit.md](audit.md)).

## API

| Endpoint | Ai | Trả về |
|---|---|---|
| `GET /checklist-feedback` | Trưởng phòng | Mọi item theo thứ tự checklist: câu hỏi, loại điều khoản, số đếm, `without_note` / `with_note` (`decided`, `accepted`, `rate`), tối đa 20 lý do từ chối mới nhất, ghi chú đang dùng, `note_blocker` (vì sao không ghi chú được) |
| `GET /item-notes?item=&active=` | Mọi người | Ghi chú, mới trước; `active=true` chỉ bản đang dùng |
| `POST /item-notes` | Trưởng phòng | `{"item": "CH-13", "body": …}` → 201. Item không hỏi LLM, câu rỗng hoặc còn thông tin riêng: 422. Không có item: 404. Trùng bản đang dùng: 409 |
| `POST /item-notes/{id}/retire` | Trưởng phòng | `{"reason": …}`. Thiếu lý do: 422. Đã thôi dùng: 409 |

## Giao diện

Trang "Ghi chú checklist" (`/checklist-notes`) chỉ có trên thanh điều hướng của trưởng phòng; từ
việc 6.5 nằm trên thanh con của mục "Bộ nhớ" ([frontend.md](frontend.md#bộ-nhớ-tổ-chức-việc-65)). Chuyên viên mở thẳng thì
thấy "Không có quyền xem"; trang "Bộ nhớ tổ chức" vẫn cho chuyên viên đọc các ghi chú đang dùng.

- **Lọc:** "Có từ chối" (mặc định), "Có ghi chú", "Tất cả item". Item bị từ chối nhiều lên đầu.
- **Thẻ item:** số đếm, tỷ lệ chấp nhận, 3 lý do từ chối mới nhất ("Xem thêm" cho phần còn lại),
  ghi chú đang dùng, "Các bản trước".
- **Nút:** "Viết ghi chú" / "Sửa ghi chú" (ô nhập có sẵn bản đang dùng và đếm ký tự), "Bỏ ghi chú"
  (bắt buộc lý do).
- **Nhật ký chung:** có thêm nhóm "Ghi chú checklist".

## Test

- 13 test ([test_item_notes.py](../backend/tests/test_item_notes.py)): kiểm thông tin riêng; viết /
  sửa / bỏ, quyền, nhật ký; 9 trường hợp bị chặn (item do code kiểm, item không có, họ tên, email,
  điện thoại, câu rỗng, quá dài); database giữ một bản đang dùng mỗi item; số đếm và tỷ lệ trước /
  sau. Phần số đếm có kiểm: chỉ quyết định hiện hành, không đếm bản chép theo, không đếm lần rà soát
  lỗi.
- 3 test Agent ([test_agent.py](../backend/tests/test_agent.py)):
  - Ghi chú vào đúng câu hỏi của item đó và bước đề xuất sửa; con số trong ghi chú được nhận.
  - Không có ghi chú thì con số đó bị loại.
  - Ghi chú đổi dấu vân tay.
- 1 test API rà soát ([test_reviews.py](../backend/tests/test_reviews.py)): ghi chú đang dùng tới
  được LLM, ghi chú đã bỏ thì không; lần rà soát ghi mã ghi chú đã dùng.
- 6 test giao diện ([item-notes.test.ts](../frontend/src/lib/item-notes.test.ts)) và 1 test đầu-cuối
  ([main-flow.spec.ts](../frontend/e2e/main-flow.spec.ts)). Trưởng phòng thấy lý do từ chối CH-13,
  viết ghi chú (bị chặn khi có họ tên), nhật ký ghi lại, bỏ ghi chú. Chuyên viên không mở được trang.

Mọi test dùng LLM giả. Không tốn tiền API.

## Giới hạn

- **Chưa đo bằng LLM thật** việc Claude Haiku có theo ghi chú không. Cách đo khi có ngân sách:
  1. Chọn các item có lý do từ chối lặp lại.
  2. Viết ghi chú cho các item đó.
  3. Rà soát lại cùng các hợp đồng thử (không dùng tập holdout).
  4. So câu trả lời của item đó trước và sau, rồi so tỷ lệ chấp nhận trên trang.
- Ghi chú theo item, không theo loại hợp đồng. Muốn giới hạn thì tự ghi trong câu, ví dụ "trong hợp
  đồng dịch vụ".
- Item `missing` / `can_cu` / `ngoai_checklist` không ghi chú được. Muốn đổi thì sửa checklist
  (`data/knowledge/checklist.yaml`).
- Tỷ lệ "có ghi chú" gộp mọi bản ghi chú của item. Muốn tách theo từng bản thì đọc
  `diagnostics.item_notes` của từng lần rà soát.
