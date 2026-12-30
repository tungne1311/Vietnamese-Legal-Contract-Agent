# Quy ước văn phong: cách gọi các bên, cách đánh số

Việc 6.3 (Sprint 6, 30/12/2026), yêu cầu FR-45: đoạn sửa đề xuất phải viết đúng câu chữ và cách gọi
các bên của hợp đồng đang xét.

Trước việc này, lời dặn LLM chỉ có một câu "dùng đúng cách gọi các bên, cách đánh số của hợp đồng".
Code không kiểm gì. Điều khoản mẫu của X luôn đặt X là Bên A. Gặp hợp đồng đặt X là Bên B, LLM phải
tự đổi tên các bên trong đầu, đổi sai là nghĩa vụ chuyển nhầm sang bên kia. Điều khoản chèn thêm
thường viết liền một dòng ("Điều 9A. Phạt vi phạm 9A.1. … 9A.2. …"). Khi được chấp nhận, cả đoạn
thành tên Điều, Điều mới trong bản đã duyệt không có khoản nào.

Mã nguồn:

- [review/style.py](../backend/src/legal_agent/review/style.py): đọc quy ước của hợp đồng, đổi cách
  gọi các bên của điều khoản mẫu, kiểm đoạn sửa, chia dòng điều khoản chèn thêm, đối chiếu
  `style.yaml` với hợp đồng mẫu. Không gọi LLM.
- [data/knowledge/style.yaml](../data/knowledge/style.yaml): quy ước của X (bộ nhớ tổ chức).
- `ContractAgent(x_style=…)` trong [review/agent.py](../backend/src/legal_agent/review/agent.py):
  dùng ở bước đề xuất sửa (`propose`).
- [review/apply.py](../backend/src/legal_agent/review/apply.py): chèn điều khoản khi duyệt.

## Hai nguồn quy ước

| Nguồn | Ở đâu | Dùng khi nào |
|---|---|---|
| Hợp đồng đang xét | Code đọc từ chính hợp đồng mỗi lần rà soát | Luôn ưu tiên. Đoạn sửa là một phần của hợp đồng này, phải viết như hợp đồng này |
| Quy ước của X | `data/knowledge/style.yaml`, trong git | Hợp đồng không có quy ước riêng (vd không đánh số khoản). Soạn dự thảo X tự soạn (việc 6.4) |

Quy ước của X được rút từ 3 hợp đồng mẫu của X và có người chịu trách nhiệm như checklist (mục
`review`). Hiện do AI soạn, chưa qua luật sư.

## Code đọc gì từ hợp đồng

`read_style(contract)` trả về cách gọi hai bên, cách đánh số khoản và đơn vị tiền. Không đọc ra thì
để trống, và bước sau bỏ qua phần đó.

**Cách gọi các bên.** Lấy từ nhãn của từng bên, theo thứ tự:

1. Tên sau "gọi là" / "gọi tắt là": `BÊN BÁN (sau đây gọi là “Bên A”)` → "Bên A".
2. Tên trong ngoặc kép: `BÊN CUNG CẤP DỊCH VỤ (“Bên A”)` → "Bên A".
3. "Bên A/B/C" trong nhãn: `BÊN A – BÊN CUNG CẤP DỊCH VỤ` → "Bên A".
4. Nội dung trong ngoặc: `BÊN A (BÊN BÁN)` → "Bên bán".
5. Đầu nhãn: `BÊN MUA:` → "Bên mua".

Chữ in hoa được viết lại ("NGƯỜI LAO ĐỘNG" → "Người lao động"). Trong các tên đó, code chọn tên đầu
tiên mà thân hợp đồng thật sự dùng. Ví dụ "BÊN A (BÊN BÁN)": thân hợp đồng viết "Bên bán giao hàng"
thì chọn "Bên bán".

Chỉ nhận cách gọi chung chung: "Bên" + chữ cái hoặc chữ thường ("Bên A", "Bên mua", "Bên sử dụng dịch
vụ"), hoặc một trong vài từ như "Công ty", "Người lao động", "Khách hàng", "Nhà thầu". Tên doanh
nghiệp không bao giờ được coi là cách gọi một bên, kể cả khi hợp đồng viết `(sau đây gọi là "Minh
Anh")`. Hai bên ra cùng một tên thì bỏ, coi như không đọc được.

**Cách đánh số khoản.** Đếm số khoản của mọi Điều theo ba kiểu: "9.2." (số Điều + số khoản), "2."
(chỉ số khoản), "(2)". Kiểu chiếm từ 60% và có ít nhất 2 khoản thì là quy ước của hợp đồng.

**Đơn vị tiền.** Chữ đứng sau số tiền hay sau ô để trống: "VNĐ", "VND" hay "đồng". Phần "(bằng chữ:
… đồng)" không tính.

## Ở bước đề xuất sửa

1. **Dặn LLM.** Mỗi câu hỏi đề xuất sửa mở đầu bằng khối "QUY ƯỚC CỦA HỢP ĐỒNG NÀY", vd:

   ```
   - Cách gọi các bên: X là "Bên B", bên kia là "Bên A". Chỉ gọi các bên bằng hai tên này.
   - Đánh số khoản: "1.", "2." (chỉ số khoản, không kèm số Điều).
   - Số tiền viết kèm đơn vị "đồng" như hợp đồng.
   ```

   Hợp đồng không đánh số khoản thống nhất thì khối này nói rõ, rồi đưa cách đánh số của X. Khối
   được ẩn danh như mọi nội dung khác.

2. **Đổi cách gọi các bên của điều khoản mẫu trước khi đưa cho LLM.** Mẫu của X và điều khoản ưa dùng
   (việc 6.1) đều ghi X là bên nào. Code đổi "Bên A" / "Bên B" của mẫu thành cách gọi của hợp đồng
   đang xét, cả "BÊN A" viết hoa. Ví dụ: mẫu đặt X là Bên A, hợp đồng đặt X là Bên B, thì "Bên A có
   quyền yêu cầu Bên B" của mẫu thành "Bên B có quyền yêu cầu Bên A". Với HD-LD-10, hợp đồng gọi các
   bên là "Công ty" / "Người lao động", nên mẫu được đổi theo hai tên đó. Nhãn của mẫu ghi "đã đổi
   cách gọi các bên theo hợp đồng này". Không biết X là bên nào thì giữ nguyên mẫu và nhãn cũ.

3. **Loại đoạn sửa gọi các bên bằng tên hợp đồng không dùng.** Code tìm trong câu "sau" những cách
   gọi một bên: "Bên A/B/C", "Bên" + vai trò hay gặp (mua, bán, cho thuê, thuê, sử dụng dịch vụ, cung
   cấp, tư vấn, lao động…). Cách gọi nào không có ở bất kỳ đâu trong hợp đồng thì đoạn sửa bị loại,
   rủi ro giữ hướng sửa chung của checklist. Ví dụ: "Bên cho thuê" trong hợp đồng mua bán, "Bên A"
   trong hợp đồng chỉ gọi "Công ty". Lý do loại: "gọi các bên bằng tên hợp đồng không dùng: …".
   Phép kiểm này cố ý lỏng: hợp đồng có "BÊN MUA (sau đây gọi là Bên A)" thì "Bên mua" vẫn được
   dùng. "Công ty", "Người lao động" không bị kiểm, vì hai từ này hay dùng với nghĩa chung.

4. **Chia dòng điều khoản chèn thêm.** Đoạn chèn bắt đầu bằng "Điều <số>" được chia thành tên Điều
   và mỗi khoản một dòng. Code nhận số khoản theo ba kiểu: "9A.1." (số của chính Điều đó), "1."
   (liên tiếp từ 1, ít nhất 2 khoản), "(1)". Chỗ dẫn chiếu như "theo khoản 9A.2" không bị nhầm là
   đầu khoản. Số khoản được đánh lại theo hợp đồng. Hợp đồng không đánh số thì theo quy ước của X.
   Ví dụ HD-MB-04 đánh "1.", "2.": "9A.1." thành "1.", chỗ dẫn chiếu "khoản 9A.2" thành "khoản 2
   Điều 9A". Đoạn không có khoản thì tách tên Điều ở dấu chấm đầu tiên, nếu tên không quá 80 ký tự.
   Không chia được thì giữ nguyên. Phép chia chạy sau các phép kiểm con số, nên không có con số mới.

Lời dặn LLM cũng đổi: quy tắc 1 trỏ tới khối quy ước, và điều khoản chèn phải có dòng đầu "Điều
<số>. <Tên Điều>", mỗi khoản một dòng, đánh số như hợp đồng.

**Dấu vân tay.** Quy ước của X (`style.yaml`) và lời dặn mới đều vào dấu vân tay rà soát lại (việc
5.2). Lần rà soát bản sửa đầu tiên sau khi deploy là rà soát toàn bộ.

## Ở bước áp dụng khi duyệt

Đề xuất đã lưu từ trước việc này vẫn có thể là một dòng. Vì vậy `review/apply.py` cũng chia dòng đoạn
chèn trước khi dựng Điều mới, nhưng giữ nguyên số khoản như đoạn viết. Thêm ba sửa:

- "Điều [●]" (LLM chưa đánh số Điều) nhận số Điều khi chèn, các khoản "[●].1." thành "5.1.".
- Số khoản theo đúng số Điều mới, kể cả khi chỉ khác hoa thường ("7A.1." → "7a.1.").
- Cả điều khoản trên một dòng dài, không tách được tên Điều: nội dung vào thân Điều, tên Điều để
  "Điều khoản bổ sung". Trước đây cả đoạn thành tên Điều.

Bộ đọc hợp đồng
([contract_reader/structure.py](../backend/src/legal_agent/contract_reader/structure.py)) nhận thêm
khoản kiểu "9A.2." (khoản của Điều chèn thêm) là khoản 2. Trước đây đoạn đó là đoạn không đánh số.

## Quy ước của X: `style.yaml`

```yaml
numbering: dieu_khoan   # "9.1." — số Điều rồi số khoản
points: "(a)"           # đánh điểm trong khoản
blank: "[●]"            # ô để trống chờ điền
contract_types:
  dich_vu:
    x: Bên A
    other: Bên B
    x_label: Bên sử dụng dịch vụ
    other_label: Bên cung ứng dịch vụ
    currency: VNĐ
  # mua_ban_hang_hoa: Bên mua / Bên bán, VNĐ; lao_dong: Người sử dụng lao động / Người lao động, đồng
```

`legal-agent knowledge validate` dựng file Word từ từng hợp đồng mẫu, đọc lại như một file tải lên,
rồi so với từng trường:

- cách gọi X và bên kia;
- nhãn các bên có tên vai trò;
- cách đánh số khoản;
- đơn vị tiền;
- có ô để trống;
- không có điểm đánh kiểu khác, và ít nhất một mẫu có điểm đúng kiểu của X.

Loại hợp đồng trong `style.yaml` phải có trong `taxonomy.yaml`. Loại có trong taxonomy mà chưa có
quy ước thì vào mục "CẦN LÀM". Sửa mẫu thì phải sửa cả `style.yaml`, không thì lệnh báo lỗi.

Từ việc 6.5, quy ước hiện ở trang "Bộ nhớ tổ chức" (`/memory`, [frontend.md](frontend.md#bộ-nhớ-tổ-chức-việc-65)) qua `GET
/style`: cách đánh số, điểm, ô trống, bảng cách gọi các bên và đơn vị tiền theo loại hợp đồng, ai rà
soát, ngày nào. Trang **chỉ đọc**: quy ước lưu cùng mã nguồn và phải qua `knowledge validate` với các
mẫu, nên không sửa trên giao diện.

## Vì sao code, không để LLM tự làm

- **Kiểm được.** Cách gọi các bên và cách đánh số là dữ kiện trên giấy, đọc bằng code thì đúng hay
  sai đều thấy được và test được. Để LLM tự nhìn rồi tự theo thì không biết lần nào nó quên.
- **Đổi tên các bên trong mẫu là việc cơ học.** Đổi trước bằng code thì LLM chỉ còn chép theo câu
  chữ, không phải vừa viết vừa đổi bên.
- **Gần như không tốn thêm tiền API.** Khối quy ước dài khoảng 280 ký tự mỗi câu hỏi đề xuất
  sửa.

## Số đo (không gọi LLM)

Đo ngày 30/12/2026, chưa gọi LLM thật lần nào cho việc này.

| Đo gì | Kết quả |
|---|---|
| Đọc quy ước, 35 hợp đồng (32 hợp đồng thử + 3 mẫu), đáp án đọc tay | Cách gọi hai bên và X là bên nào: 35/35. Cách đánh số khoản: 35/35 (HD-MB-04, HD-MB-10 "1."; HD-DV-05 không đánh số khoản; còn lại "9.1."). HD-LD-10: "Công ty" / "Người lao động" |
| `style.yaml` so với 3 mẫu | Khớp hết |
| Kiểm lại 101 đoạn sửa đã lưu của lần đo trên bộ để chỉnh (Haiku, 22/12) | 0 đoạn bị loại vì tên các bên lạ: phép kiểm mới không loại nhầm đoạn nào |
| 26 đoạn chèn trong 101 đoạn đó | 15 đoạn viết liền một dòng đều được chia đúng; HD-MB-04 được đánh lại "1.", "2."; 11 đoạn đã chia dòng không đổi |
| Áp dụng 26 đoạn chèn đó như khi trưởng phòng duyệt | Điều mới không có nội dung: 14/26 trước, 0/26 sau. Sau khi sửa, 71 khoản nhận đúng số |

Lần đo trên bộ để chỉnh không có đoạn sửa nào cho HD-LD-10, nên phép đổi tên sang "Công ty" chỉ được
thử bằng test.

**Chưa đo:** LLM có theo khối quy ước hơn trước không, đoạn sửa cho hợp đồng đặt X là Bên B có gán
nghĩa vụ đúng bên hơn không. Hai câu này cần chạy lại `review eval --llm` trên bộ để chỉnh (lần đo 22/12 hết
0,48 USD). Tạm hoãn vì gần hết tiền API.

## Giới hạn

- Chỉ đổi "Bên A" / "Bên B" trong điều khoản mẫu. Mẫu gọi "Bên mua" / "Bên bán" mà hợp đồng gọi
  "Bên A" / "Bên B" thì không đổi; LLM vẫn được dặn đổi.
- Phép kiểm tên lạ chỉ bắt cách gọi bắt đầu bằng "Bên" và có trong danh sách vai trò hay gặp. Gán
  nghĩa vụ nhầm bên mà vẫn dùng đúng tên ("Bên A" thay vì "Bên B") thì code không bắt được.
- Cách đánh điểm ("(a)" hay "a)") chưa được đọc từ hợp đồng, chưa đánh lại.
- Đoạn chèn không phải một Điều ("Khoản bổ sung vào Điều 4: …") được giữ nguyên.

## Test

- [test_style.py](../backend/tests/test_style.py), 28 test:
  - đọc quy ước của 35 hợp đồng theo đáp án đọc tay;
  - các kiểu nhãn, kể cả tên doanh nghiệp không bị nhận là cách gọi;
  - ba kiểu đánh số và trường hợp không thống nhất;
  - đổi tên các bên, bắt tên lạ;
  - chia dòng điều khoản chèn, các trường hợp giữ nguyên;
  - `style.yaml` khớp mẫu, từng loại sai bị báo, loại hợp đồng lạ.
- [test_agent.py](../backend/tests/test_agent.py), 5 test mới:
  - khối quy ước có trong câu hỏi;
  - mẫu được đổi tên các bên khi X là Bên B;
  - đoạn sửa dùng "Bên cho thuê" bị loại;
  - đoạn chèn một dòng được chia;
  - `style.yaml` vào dấu vân tay.
- [test_apply.py](../backend/tests/test_apply.py), 1 test mới: đoạn chèn một dòng, "Điều [●]", đoạn
  dài không tách được tên.
