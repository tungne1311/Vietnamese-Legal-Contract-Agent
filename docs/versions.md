# Phiên bản mới và so sánh hai phiên bản (việc 5.1)

Chuyên viên tải **bản sửa** của một hợp đồng đang có (vd bản đối tác gửi lại) thành phiên bản mới, rồi
xem bản mới **khác gì** bản trước: Điều nào sửa / thêm / bỏ / chỉ đổi số, từng đoạn đổi ra sao, và khi
cả hai bản đã rà soát xong thì **rủi ro nào mới phát sinh, rủi ro nào không còn** (PRD FR-40). Mã:
`backend/src/legal_agent/compare.py` (so sánh, không gọi LLM), `api/versions.py` (API),
`frontend/src/lib/versions.ts` và trang `/contracts/{id}/compare` (giao diện).

## API

| Endpoint | Ai | Việc |
|---|---|---|
| `POST /contracts/{id}/versions` (multipart, trường `file`) | Chuyên viên **phụ trách** hợp đồng | Tải bản sửa thành phiên bản `n+1` (`origin = upload`, `parent_version_id` = phiên bản mới nhất lúc tải). Kiểm tra và đọc file y như tải hợp đồng mới ([upload.md](upload.md)): `.docx` / `.pdf`, tối đa 20 MB, bản scan chờ đồng ý OCR. Trả chi tiết hợp đồng như `GET /contracts/{id}`. Giới hạn chung với tải hợp đồng mới: 30 lần / giờ |
| `GET /contracts/{id}/versions/{n}/compare?base=` | Ai xem được hợp đồng | So phiên bản `n` với phiên bản `base`. Mặc định `base` là bản mà `n` sửa từ đó; bản đó chưa đọc được (bản scan chưa OCR) thì lấy bản gần nhất trước `n` đã đọc được. `base` lớn hơn `n` cũng được (so ngược chiều) |

Kết quả so sánh:

| Trường | Nội dung |
|---|---|
| `sections` | Từng phần theo thứ tự bản mới: `mo_dau` (căn cứ, tên, số, các bên), từng `dieu`, từng `phu_luc` (`PL1`, `PL2`…), `ky_ten`. Phần bị bỏ đứng ngay sau phần đứng trước nó ở bản cũ. Mỗi phần có `status` (`giu_nguyen` / `sua` / `them` / `bo`), số và tên ở hai bản, `renumbered`, `similarity`, và `lines`: từng đoạn `giu` / `sua` / `them` / `bo` kèm câu trước / sau (phần giữ nguyên cũng kèm các đoạn, đều là `giu`) |
| `summary` | Câu tóm tắt: "Sửa 1 Điều: Điều 3 (Điều 2 cũ).", "Thêm 1 Điều: Điều 2 (Giao hàng).", "Bỏ 1 Điều của bản cũ: …", "Đánh số lại 3 Điều: 2–4 → 3–5.", "Sửa 1 phụ lục: …", "Sửa phần mở đầu (…).", "Sửa phần ký tên."; không khác gì: "Nội dung hai phiên bản giống nhau." |
| `warning` | Hai bản cùng có từ 3 Điều mà ghép được dưới một nửa: "Chỉ ghép được 2/12 Điều giữa hai bản — kiểm tra lại đây có đúng là hai phiên bản của cùng một hợp đồng không." |
| `findings` | Khi cả hai bản đã rà soát xong: `new` (rủi ro mới phát sinh), `resolved` (rủi ro không còn ở bản mới), `kept` (số rủi ro vẫn còn), kèm lần rà soát của mỗi bên. `null` khi một bản chưa rà soát |

| Lỗi | Mã |
|---|---|
| Người không phụ trách tải bản sửa (kể cả trưởng phòng với hợp đồng của chuyên viên) | 403 |
| Chuyên viên khác (không thấy hợp đồng), phiên bản không có | 404 |
| Hợp đồng đang chờ duyệt: "Hợp đồng đã trình trưởng phòng, đang chờ duyệt — không tải phiên bản mới được" | 409 |
| Đang rà soát: "Đang rà soát — chờ lần rà soát xong rồi tải phiên bản mới" | 409 |
| File giống hệt một phiên bản đã có (cùng SHA-256): "File này giống hệt phiên bản N — không có gì mới để so" | 409 |
| So với bản chưa đọc xong: "Phiên bản N chưa đọc xong (trạng thái …) — chưa so được" | 409 |
| So một bản với chính nó; so phiên bản 1 khi không chỉ `base` | 422 |

## Tải bản sửa

- **Ai, khi nào:** chỉ chuyên viên phụ trách; được khi hợp đồng **chưa trình**, **bị trả lại** hoặc **đã
  duyệt**. Đang chờ duyệt thì không (trưởng phòng đang xem bản được trình), đang rà soát thì chờ xong.
- **Đã duyệt thì mở lại:** tải bản sửa cho hợp đồng đã duyệt chuyển hợp đồng về "Chưa trình" để rà
  soát vòng mới. Bản đã duyệt vẫn nằm trong danh sách phiên bản và tải được; bản sửa tiếp từ bản đã duyệt
  (`parent_version_id` trỏ tới nó).
- **Chỉ rà soát bản mới nhất:** có phiên bản mới thì không bắt đầu rà soát bản cũ được nữa (409 "Đã có
  phiên bản mới hơn (phiên bản 2) — không rà soát lại được"), kiểm tra cả ở API lẫn lúc tạo lần rà soát.
  Quyết định và trình duyệt đã đi theo bản mới nhất sẵn rồi ([decisions.md](decisions.md),
  [approvals.md](approvals.md)).
- **Không chen ngang:** lưu file trước, rồi khóa dòng hợp đồng (`SELECT … FOR UPDATE`), kiểm tra lại
  trạng thái và lần rà soát đang chạy, đánh số phiên bản dưới khóa. Có lỗi ở bất kỳ bước nào thì hủy
  giao dịch và xóa file vừa lưu. Hai lần tải cùng lúc không thể cùng thành phiên bản 2.
- **Nhật ký** `upload`: số phiên bản, bản sửa từ đó, loại file, dung lượng, kết quả đọc, có mở lại hợp
  đồng đã duyệt không — không có tên file hay nội dung. Câu hiện ra: "Tải lên phiên bản 2 (Word, 42,3 KB),
  sửa tiếp từ phiên bản 1; mở lại hợp đồng đã duyệt để rà soát vòng mới".

## So sánh hai bản (`compare.py`)

Không gọi LLM, chỉ so chữ: HD-MB-02 so với bản sửa có một Điều chèn thêm, một Điều
bị bỏ, 11 Điều đổi số, một Điều sửa và giá trong phụ lục đổi: đúng cả, 6 ms.

1. **Chuẩn hóa từng đoạn** trước khi so: Unicode NFC, gộp khoảng trắng, **bỏ số khoản ở đầu** ("3.1. Giá
   …" → "Giá …", cùng quy tắc nhận số khoản như khi đọc file). Nhờ vậy một Điều chỉ đổi số (khoản "2.1."
   thành "3.1.") vẫn là "giữ nguyên", không phải "sửa" từng dòng.
2. **Ghép Điều theo nội dung, không theo số:**
   - Trước hết ghép các cặp giống hệt (tên và câu chữ), ưu tiên cặp cùng số.
   - Còn lại thì chấm điểm từng cặp = 60% câu chữ (so theo từ) + 40% tên Điều; thiếu tên ở một bên thì
     chỉ tính câu chữ. Ghép lần lượt cặp điểm cao nhất (cùng số được cộng thêm chút ít, gần vị trí nhau
     được ưu tiên). Dưới 0,45 thì không ghép: là Điều bị bỏ cộng Điều mới thêm.
   - Vì vậy ghép đúng khi Điều bị **đánh số lại**, **đổi chỗ**, **đổi tên** mà giữ nội dung, hoặc **viết
     lại** nội dung mà giữ tên.
   - Phụ lục ghép cùng cách. Phần mở đầu với phần mở đầu, phần ký tên với phần ký tên.
3. **So từng đoạn** trong một cặp: đoạn giống nhau là `giu`; chỗ khác thì ghép đoạn cũ với đoạn mới
   giống nó nhất (giữ thứ tự, từ 40% trở lên) thành `sua`, đoạn không ghép được là `bo` / `them`. Giao
   diện tô chữ xóa / chữ thêm trong đoạn `sua` theo từng từ (cùng cách với đoạn sửa đề xuất).
4. **Tóm tắt** gộp các Điều đổi số liền nhau ("2–4 → 3–5"), và cảnh báo khi hai bản khác nhau quá nhiều
   (có thể tải nhầm hợp đồng khác).

**Rủi ro so với lần rà soát trước:** lấy lần rà soát xong gần nhất của mỗi bản (bản đã duyệt không rà
soát, nên dùng lần rà soát của bản được trình). Một rủi ro của bản cũ được coi là "vẫn còn" nếu bản mới
có rủi ro **cùng item** ở **Điều tương ứng**, tức Điều mà bước ghép ở trên cho là cùng một Điều, dù đã
đổi số. Rủi ro "thiếu điều khoản" chỉ so theo item. Thiếu bên nào thì là "mới phát sinh" hoặc "không còn".
Chỉ tính "rủi ro" và "cần xem xét", không tính item đạt.

## Giao diện

- **Màn rà soát** `/contracts/{id}`:
  - Nút **"Tải phiên bản mới"** (chỉ chuyên viên phụ trách, khi được tải): mở ô kéo thả giống trang danh
    sách. Hợp đồng đã duyệt thì báo trước là sẽ mở lại vòng rà soát.
  - Tải xong và đọc được thì sang thẳng trang so sánh với bản trước. Bản scan thì hiện hộp đồng ý OCR như
    khi tải hợp đồng mới; không muốn gửi OCR thì tải bản có chữ thành phiên bản tiếp theo.
  - Dưới tiêu đề: "Phiên bản 2 là bản sửa tiếp từ phiên bản 1." kèm **"Xem khác gì phiên bản 1"**, và
    danh sách **"Các phiên bản (N)"**: nguồn gốc (bản tải lên đầu tiên / bản sửa tiếp từ … / bản đã duyệt),
    ngày, tên file, "Tải file", "So với bản trước"; bản đang hiện trên màn rà soát có nhãn "Đang xem".
- **Trang so sánh** `/contracts/{id}/compare?phien_ban=2&so_voi=1`:
  - Chọn "Bản cũ" / "Bản mới" (form thường, chạy cả khi chưa nạp JavaScript).
  - Tóm tắt thay đổi, cảnh báo khi hai bản khác nhau nhiều.
  - Khung **"Rủi ro so với lần rà soát trước"**: "2 rủi ro vẫn còn, 1 mới phát sinh, 1 không còn", hai
    danh sách "Mới phát sinh" / "Không còn ở bản mới" (tên loại điều khoản, item, Điều, mức độ). Bản mới
    chưa rà soát thì nhắc rà soát ở màn rà soát.
  - **Từng phần đã đổi** kiểu track-changes: nhãn Đã sửa / Thêm mới / Đã bỏ, "trước là Điều 2", "tên cũ:
    …". Đoạn giữ nguyên chỉ hiện đoạn sát chỗ sửa, còn lại gộp thành "… 3 đoạn giữ nguyên" (bấm để
    mở).
  - Các phần không đổi gộp thành một dòng ("Phần mở đầu và thông tin các bên, Điều 1–7: giữ nguyên.").
    **"Hiện cả phần giữ nguyên"** hiện từng phần, mở ra đọc được.

## Kiểm tra

- `backend/tests/test_compare.py` — 10 test, không cần database:
  - hai bản giống nhau;
  - chèn một Điều làm các Điều sau đổi số;
  - sửa một khoản;
  - bỏ một Điều (đứng đúng chỗ);
  - viết lại nội dung giữ tên; đổi tên giữ nội dung;
  - hai Điều đổi chỗ;
  - vừa sửa vừa thêm đoạn;
  - các bên và bảng trong phụ lục;
  - hai hợp đồng khác nhau thì có cảnh báo.
- `backend/tests/test_versions.py` — 7 test với PostgreSQL:
  - tải bản sửa rồi so (tóm tắt, nhật ký, so ngược chiều);
  - rủi ro mới / không còn / vẫn còn khi Điều đã đổi số;
  - ai được tải, ai được xem (403 / 404 / 401);
  - từ chối khi trùng file, đang chờ duyệt, đang rà soát, và không để lại file;
  - hợp đồng đã duyệt được mở lại;
  - chỉ rà soát bản mới nhất;
  - yêu cầu sai (422 / 404 / 409), bản scan chưa OCR thì mặc định so với bản trước đó đã đọc được.
- `frontend/src/lib/versions.test.ts` — 6 test: ai được tải, cặp phiên bản từ đường dẫn, gộp đoạn / phần
  giữ nguyên, ghi chú cạnh tiêu đề, tên rủi ro.
- `frontend/e2e/main-flow.spec.ts` — tải HD-DV-03 và rà soát, rồi:
  - tải lại đúng file đó thì bị từ chối;
  - tải bản sửa (thêm khoản 8.5) thì sang trang so sánh: "Sửa 1 Điều: Điều 8.", khoản 8.5 tô xanh, Điều
    1–7 gộp "giữ nguyên";
  - đổi chiều thì khoản 8.5 thành đoạn bị bỏ;
  - rà soát bản 2 rồi xem "2 rủi ro vẫn còn, 0 mới phát sinh, 0 không còn".

## Để sau

- Chỉ rà soát lại các Điều đã đổi và giữ quyết định cũ cho phần không đổi: việc 5.2 (cột `base_run_id`,
  `carried_from_id` đã có sẵn). Hiện bản mới được rà soát lại cả hợp đồng và quyết định từ đầu.
- Xếp loại điều khoản tới từng khoản (5.6) sẽ cho ghép rủi ro theo khoản thay vì theo Điều.
