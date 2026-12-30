# Soạn dự thảo từ mẫu của X

Việc 6.4 (Sprint 6, 30/12/2026), yêu cầu FR-44: soạn dự thảo từ yêu cầu bằng lời, dựa trên mẫu của
công ty. Thông tin chưa có thì để ô trống, không tự bịa. Dự thảo qua rà soát không còn rủi ro.

Luồng 3 của PRD: chuyên viên mô tả bằng lời ("hợp đồng thuê dịch vụ vệ sinh 12 tháng, X là bên
thuê"). Hệ thống hỏi lại thông tin còn thiếu, ghép dự thảo từ mẫu của công ty, tự rà soát rồi xuất
file Word.

Việc 6.5 thêm **soạn tiếp**: mở lại phiếu của một dự thảo để điền nốt thông tin còn thiếu, ghép lại
thành phiên bản mới của chính hợp đồng đó ([Soạn tiếp](#soạn-tiếp-việc-65)).

Mã nguồn:

- [drafting/values.py](../backend/src/legal_agent/drafting/values.py): đọc thông tin theo kiểu (tiền,
  phần trăm, số, năm, ngày, lựa chọn, chữ) và viết lại theo cách viết của mẫu; đọc số tiền bằng chữ.
- [drafting/build.py](../backend/src/legal_agent/drafting/build.py): kiểm phiếu với mẫu; ghép dự
  thảo (điền ô trống, thêm điều khoản ưa dùng); đếm ô trống.
- [drafting/intake.py](../backend/src/legal_agent/drafting/intake.py): đọc mô tả bằng lời (bước duy
  nhất có LLM, không bắt buộc).
- [drafting/service.py](../backend/src/legal_agent/drafting/service.py): soạn trọn một dự thảo: file
  Word, đọc lại, tự rà soát.
- [data/knowledge/drafting.yaml](../data/knowledge/drafting.yaml): phiếu thông tin của 3 loại hợp đồng.
- [api/drafts.py](../backend/src/legal_agent/api/drafts.py): API; trang `/drafts` của giao diện.

## Luồng

```
mô tả bằng lời (tùy chọn) ──LLM chép đoạn──► phiếu thông tin ◄── người soạn điền / sửa
                                                  │
                         thiếu thông tin bắt buộc? ──► hỏi lại: điền, hoặc chọn "để trống"
                                                  │
mẫu của X (MAU-DV/MB/LD) ──► code điền ô trống ◄──┘
điều khoản ưa dùng đã duyệt (chọn) ──► nối vào Điều cùng loại
                                                  │
                                file Word ──► đọc lại như file tải lên
                                                  │
                     tự rà soát (các bước không LLM của đồ thị rà soát)
                                                  │
                 hợp đồng mới, phiên bản 1 `du_thao` ──► nút "Rà soát" (LLM), trình, duyệt…
```

Dự thảo là một hợp đồng như mọi hợp đồng khác: rà soát, quyết định, trình, duyệt, tải bản sửa thành
phiên bản mới. Chỉ khác ở nguồn của phiên bản 1.

## Vì sao code điền, không để LLM viết

Để LLM viết cả dự thảo thì không kiểm được nó có giữ đúng câu chữ đã duyệt của mẫu hay không. Nó cũng
có thể tự thêm một con số, một tên đối tác "cho đủ câu". Ở đây LLM không viết chữ nào vào hợp đồng:

- **Câu chữ** là của hợp đồng mẫu, đã soạn theo checklist (docs/templates.md), và của điều khoản ưa
  dùng trưởng phòng đã duyệt (docs/preferred-clauses.md).
- **Thông tin** chỉ vào đúng ô trống mà phiếu chỉ định. `knowledge validate` chứng minh phiếu không
  sửa được câu chữ nào khác của mẫu (mục dưới).
- **Mô tả bằng lời** chỉ điền sẵn phiếu. Mỗi giá trị là một đoạn chép nguyên văn, code kiểm có thật
  trong mô tả. Người soạn xem lại phiếu rồi mới bấm soạn.

Chỉ một trong ba bước của kế hoạch cần LLM (đọc mô tả), và bước đó không bắt buộc. Không có khóa API
thì vẫn soạn được bằng cách điền thẳng phiếu.

## Phiếu thông tin: `drafting.yaml`

Mỗi loại hợp đồng X có mẫu có một phiếu (`forms.<loại hợp đồng>`) gồm:

- `template`: mã hợp đồng mẫu.
- `fields`: thông tin hỏi người soạn. Mỗi thông tin có mã, câu hỏi, kiểu, bắt buộc hay không, gợi ý,
  giới hạn `min` / `max`, đơn vị (với số đếm), các lựa chọn, và giá trị mẫu.
- `fill`: điền thông tin vào đâu. Mỗi chỗ điền có đúng một đích: một đoạn nguyên văn của mẫu
  (`anchor`), tên / người ký của một bên, giá trị một mục thông tin của bên đó, hoặc một ô của bảng
  trong phụ lục. `text` là chữ thay vào.

```yaml
- anchor: "Tổng giá trị Hợp đồng là [●] VNĐ (bằng chữ: [●] đồng), đã bao gồm thuế GTGT [●]%"
  text: "Tổng giá trị Hợp đồng là {gia_tri} VNĐ (bằng chữ: {gia_tri.chu} đồng), đã bao gồm thuế GTGT {thue_gtgt}%"
- {party: B, detail: Tài khoản số, text: "{doi_tac_so_tk} tại Ngân hàng {doi_tac_ngan_hang}"}
- {party: B, part: signer, text: "{doi_tac_dai_dien.ten}"}
- {cell: {appendix: 1, row: 2, column: "Giá trị (VNĐ, đã gồm GTGT)"}, text: "{gia_tri}"}
```

Trong `text`: `{mã}` là giá trị đã viết lại, `{mã.chu}` là số tiền bằng chữ, `{mã.ngay}` `{mã.thang}`
`{mã.nam}` là các phần của ngày, `{mã.ten}` là họ tên đã bỏ "Ông" / "Bà" ở đầu. Chữ của một lựa chọn
dẫn được tới thông tin khác: "xác định thời hạn {thoi_han_thang} tháng".

| Phiếu | Mẫu | Thông tin (bắt buộc) | Chỗ điền | Ô trống của mẫu |
|---|---|---|---|---|
| `dich_vu` | MAU-DV | 17 (bên cung ứng, dịch vụ, tổng giá trị) | 17 | 39 |
| `mua_ban_hang_hoa` | MAU-MB | 16 (bên bán, hàng hóa, tổng giá trị) | 16 | 36 |
| `lao_dong` | MAU-LD | 21 (họ tên người lao động, chức danh, loại hợp đồng, mức lương) | 18 | 24 |

Phiếu không hỏi những ô do văn thư hay luật sư điền: số hợp đồng, giấy ủy quyền, bảng chi tiết hạng
mục / hàng hóa, phạm vi dữ liệu cá nhân. Các ô đó giữ `[●]`.

Giới hạn của phiếu theo câu chữ của mẫu và luật: bảo lãnh thực hiện hợp đồng 3–10% (mẫu ghi "từ 3%
đến 10%"), thuế GTGT 0–10%, hợp đồng lao động xác định thời hạn tối đa 36 tháng, thử việc tối đa 180
ngày (mức trần của Điều 25 BLLĐ; mức đúng theo vị trí công việc thì rà soát bằng LLM kiểm).

### Kiểm phiếu với mẫu

`legal-agent knowledge validate` (và `load_kit` khi máy chủ nạp phiếu) báo lỗi khi:

- mẫu không có, hoặc mẫu khác loại hợp đồng;
- `anchor` không có đúng 1 lần trong mẫu; mục thông tin / phụ lục / cột / dòng không có;
- hai chỗ điền chồng lên nhau;
- **để trống mọi thông tin thì `text` khác chữ của mẫu**. Vì thông tin chưa có ra `[●]`, điều này
  nghĩa là phiếu chỉ được thay `[●]`, không được thêm, bớt hay sửa chữ nào khác. Ngoại lệ duy nhất:
  chỗ mà cả cụm là một ô ghi trong ngoặc vuông, như "[TÊN DOANH NGHIỆP BÊN BÁN]" hay "[không xác định
  thời hạn / xác định thời hạn [●] tháng, không quá 36 tháng]";
- `{mã}` không có trên phiếu, `{mã.phần}` không có với kiểu đó (vd `.chu` của một ngày), lựa chọn dẫn
  tới một lựa chọn khác;
- một thông tin không được điền vào đâu;
- giá trị mẫu không đọc được theo kiểu của nó.

## Đọc giá trị

Người soạn viết như thường viết; code đọc theo kiểu rồi viết lại theo cách viết của mẫu của X.
Không đọc được thì báo lỗi kèm tên thông tin, không đoán.

| Kiểu | Nhận | Viết vào hợp đồng |
|---|---|---|
| `money` | "600.000.000", "600 triệu", "1,2 tỷ", "1 tỷ 200 triệu", "1 tỷ 2", "1.200 triệu", "600tr", "730k", "730 nghìn"; bỏ "đồng", "VNĐ", "/tháng" | "1.200.000.000"; bằng chữ "Một tỷ hai trăm triệu" |
| `percent` | "8", "8%", "1,5", "8 phần trăm" | "8", "1,5" |
| `count` | "7", "07", "7 ngày" (đơn vị của phiếu) | "07" (số nhỏ hơn 10 có số 0 ở trước, như mẫu của X) |
| `year` | "2026", "năm 2026" | "2026" |
| `date` | "15/1/2027", "15-01-2027", "15.01.2027", "2027-01-15", "ngày 15 tháng 1 năm 2027" | "15/01/2027"; ngày 31/02 bị từ chối |
| `choice` | mã hoặc tên lựa chọn ("nu", "Nữ") | chữ của lựa chọn |
| `text` | tối đa 200 ký tự, khoảng trắng gộp lại | giữ nguyên; không nhận `[`, `]`, `{`, `}`, `●` |

**Số bằng chữ** theo cách đọc của hợp đồng tiếng Việt: "linh" (105 → "một trăm linh năm"), "mười" /
"mươi", "mốt" (21), "tư" (24), "lăm" (15, 25), nhóm không đứng đầu đọc đủ "không trăm" (1.005.000.000
→ "Một tỷ không trăm linh năm triệu"), nhóm bằng 0 bỏ qua, quá nghìn tỷ thì đọc lồng ("Một nghìn tỷ").

## Ghép dự thảo

`build_draft` đi qua từng chỗ điền của phiếu:

- Câu nào có ít nhất một `{mã}` đã có giá trị thì được điền. Thông tin còn thiếu trong cùng câu ra
  `[●]`: có số tài khoản mà chưa có ngân hàng thì ra "1903 4567 8901 tại Ngân hàng [●]".
- Câu không có thông tin nào thì giữ nguyên. Để trống cả phiếu thì dự thảo trùng từng chữ với mẫu
  (có test).
- Thông tin đã đưa mà không có chỗ điền thì ghi vào `unused`. Ví dụ: chọn "không xác định thời hạn"
  mà vẫn ghi thời hạn 12 tháng.
- Thông tin của X (Bên A trong cả 3 mẫu) không đổi: phiếu không có chỗ điền nào cho bên của X.

**Điều khoản ưa dùng.** Người soạn chọn trong các điều khoản đã duyệt cùng loại hợp đồng. Mỗi điều
khoản được nối vào cuối Điều đầu tiên của mẫu có loại điều khoản đó (vd "Phạt vi phạm" → Điều 12 của
MAU-DV), đánh số tiếp theo khoản cuối ("12.4."). Dòng "Điều 9A. …" ở đầu (điều khoản chèn cả một Điều)
bị bỏ, các khoản nhập vào Điều của mẫu. Số khoản cũ được thay bằng số mới, điểm "a)" giữ nguyên.
"[…]" (thông tin riêng đã bỏ khi vào kho) thành ô `[●]`. Điều khoản viết với X là Bên B thì được đổi
"Bên A" ↔ "Bên B" theo mẫu (`rename_parties`, docs/style.md). Mẫu không có Điều cho loại đó thì không
thêm được, giao diện không cho chọn.

**Ô trống** được đếm theo mỗi `[●]` và mỗi chỗ ghi trong ngoặc vuông ("[TÊN DOANH NGHIỆP …]").

## Tự rà soát

Dự thảo được xuất ra file Word (`contracts/render.py`, cùng bộ sinh file của hợp đồng thử), rồi
**đọc lại như một file tải lên** (`uploads.parse_upload`). Lần rà soát sau đọc đúng bản này, không
đọc bản trong bộ nhớ. Không nhận ra X thì coi X là bên của mẫu.

Sau đó máy chủ chạy các bước không cần LLM của đồ thị rà soát (`review_contract`), với đúng bộ công cụ
của máy chủ: Plan, xếp loại Điều, rủi ro "thiếu điều khoản / thiếu thông tin bắt buộc", phần "Căn
cứ". Kết quả (mã item, không có nội dung) lưu cùng phiên bản và hiện trên trang hợp đồng.

Rà soát đầy đủ bằng LLM (đọc hiểu từng item của checklist, so ngưỡng luật) là nút "Rà soát" như
mọi hợp đồng, không chạy tự động. Lý do: mỗi lần tốn khoảng 0,02–0,03 USD và hơn 1 phút (README), và
người soạn thường muốn điền nốt ô trống trước.

**Tiêu chuẩn "không còn rủi ro"** là tiêu chuẩn của hợp đồng mẫu: nhãn của 3 mẫu MAU-* có 0 rủi ro
(docs/review.md). Dự thảo lấy nguyên câu chữ của mẫu, chỉ thêm thông tin trong giới hạn của phiếu và
điều khoản đã duyệt, nên tự rà soát của dự thảo phải ra đúng như của mẫu (số đo bên dưới). Với LLM,
ô `[●]` còn lại không bị tính là rủi ro (lời dặn của bước rà soát, docs/review.md).

## Đọc mô tả bằng lời (LLM)

`POST /drafts/intake` gọi Claude một lần. Lời dặn và danh sách phiếu (mã, kiểu, câu hỏi, lựa chọn,
vai trò của X trong mẫu) giống nhau mọi lần nên được lưu đệm. Mô tả nằm trong thẻ `<mo_ta>`, quy tắc
nói rõ mọi thứ trong thẻ là dữ liệu (docs/prompt-injection.md).

LLM trả về loại hợp đồng, X có đúng vai trò của mẫu không, và các cặp {mã, đoạn chép}. Code kiểm:

- loại hợp đồng phải là một phiếu có thật, không thì trả `contract_type = null`;
- mã phải có trên phiếu đó, mỗi mã một lần;
- **đoạn chép phải có trong mô tả** (so sau khi gộp khoảng trắng, không phân biệt hoa thường). Đoạn
  không có trong mô tả (LLM tự thêm, tự tính, tự đổi đơn vị) bị bỏ và chỉ đếm số (`dropped`);
- lựa chọn phải là mã của một lựa chọn;
- đoạn chép đúng nhưng không đọc được theo kiểu thì báo ở ô đó (`problems`) để người soạn sửa.

Mô tả cho X ở phía bên kia (vd X là bên cung ứng dịch vụ, mà mẫu của X chỉ có khi X là bên sử dụng)
thì có cảnh báo `x_note`; dự thảo vẫn theo vai trò của mẫu.

**Riêng tư.** Trước khi gửi, `text_redactor` (llm/redact.py) thay họ tên (sau "Ông/Bà", hoặc bắt
đầu bằng một họ phổ biến), email, số điện thoại, dãy từ 9 chữ số bằng ký hiệu `[NGƯỜI_1]`, `[ĐT_1]`…
LLM chép nguyên ký hiệu, code khôi phục rồi mới kiểm. Tên công ty và địa chỉ không nhận ra được nên
vẫn được gửi đi. Trang soạn nói rõ điều này, và việc mỗi lần đọc có một khoản phí nhỏ. Mô tả không
được lưu, không ghi vào log hay nhật ký.

## API

| Endpoint | Ai | Làm gì |
|---|---|---|
| `GET /drafts/forms` | đã đăng nhập | Phiếu của từng loại hợp đồng; điều khoản ưa dùng đã duyệt cùng loại, kèm Điều sẽ nhận; `intake_enabled` (máy chủ có LLM) |
| `POST /drafts/intake` | đã đăng nhập; tính vào giới hạn "rà soát" mỗi giờ | `{request}` (5–2.000 ký tự) → `{contract_type, x_note, values, problems, dropped}`. Không có LLM → 503 |
| `POST /drafts` | đã đăng nhập; tính vào giới hạn "tải lên" mỗi giờ | `{contract_type, values, leave_blank, preferred_ids, from_request, title?, contract_id?}` → hợp đồng mới (`ContractDetail`, 201). Có `contract_id`: phiên bản mới của hợp đồng đó (soạn tiếp, việc 6.5) |

`POST /drafts` trả 422 khi:

- giá trị không đọc được, ngoài giới hạn, hoặc mã không có trên phiếu. Lời báo nêu tên thông tin;
- **thiếu thông tin bắt buộc mà không nằm trong `leave_blank`**. Đây là bước "hỏi lại": giao diện
  liệt kê thông tin còn thiếu, người soạn điền vào hoặc chọn "Để trống, điền sau";
- điều khoản ưa dùng không còn được duyệt hoặc khác loại hợp đồng;
- loại hợp đồng chưa có mẫu.

Bộ công cụ rà soát chưa nạp xong thì trả 503 (`Retry-After`): tự rà soát cần bộ xếp loại Điều.
Chuyên viên chỉ thấy dự thảo của mình, như hợp đồng tải lên.

Soạn tiếp (`contract_id`) còn trả:

- 404: không có hợp đồng, hoặc hợp đồng của chuyên viên khác; 403: không phải chuyên viên phụ trách
  (trưởng phòng xem được nhưng không soạn);
- 409, như khi tải bản sửa: hợp đồng đang chờ duyệt hoặc đang rà soát;
- 409: phiên bản mới nhất không phải dự thảo soạn từ phiếu, khác loại hợp đồng, hoặc phiếu không đổi
  gì so với phiên bản đó. `title` bị bỏ qua.

## Soạn tiếp (việc 6.5)

Dự thảo thường còn ô `[●]` vì lúc soạn chưa có thông tin (giá trị, ngày ký, mã số đối tác…). Có thông
tin rồi thì điền lại phiếu nhanh hơn sửa file Word: giá trị được viết đúng cách của mẫu (số tiền bằng
chữ, ngày), và dự thảo được tự rà soát lại.

```
trang hợp đồng ──"Soạn tiếp từ phiếu"──► /drafts?soan_tiep=<mã hợp đồng>
  phiếu điền sẵn như phiên bản mới nhất: giá trị đã nhập, ô chọn để trống, ô lấy từ mô tả,
  điều khoản ưa dùng đã thêm (nếu vẫn đang dùng)
  người soạn điền nốt / sửa ──"Soạn phiên bản N+1"──► POST /drafts {…, contract_id}
  ghép lại từ mẫu (không sửa file cũ) ──► phiên bản N+1 `du_thao`, sửa tiếp từ phiên bản N
```

- **Chỉ khi phiên bản mới nhất là dự thảo soạn từ phiếu.** Phiên bản tải lên sau đó, hay bản đã duyệt,
  có thể đã sửa tay trong Word; ghép lại từ phiếu sẽ mất phần đó. Khi ấy sửa tiếp trong file Word rồi
  tải lên phiên bản mới. Nút chỉ hiện với chuyên viên phụ trách, khi hợp đồng nhận phiên bản mới
  (không chờ duyệt, không đang rà soát); máy chủ kiểm tra lại cả ba điều kiện.
- **Không đổi loại hợp đồng, không đổi tên hợp đồng.** Cần loại khác thì soạn dự thảo mới.
- **Phải đổi gì đó** (giá trị, ô để trống hay điều khoản ưa dùng). Phiếu y như phiên bản trước thì nút
  bị khóa, máy chủ cũng trả 409.
- **Điều khoản ưa dùng** đã thêm lần trước được chọn sẵn nếu vẫn đang dùng. Điều khoản đã ngừng dùng,
  hay đã được thay bằng bản sửa (việc 6.5, [preferred-clauses.md](preferred-clauses.md)), thì không
  chọn sẵn; bản sửa có trong danh sách để chọn.
- Phiên bản mới là một bản sửa như mọi bản sửa (việc 5.1): so được với phiên bản trước, "Rà soát phần
  đã đổi" dùng lại kết quả của các Điều không đổi.
- Dự thảo soạn trước việc 6.5 không lưu phiếu (mục dưới), nên không có nút soạn tiếp.

## Lưu trữ (migration 0011)

- `contract_versions.origin` thêm `du_thao`.
- `contract_versions.draft` (JSONB): chỉ có ở bản `du_thao`. CHECK `(origin = 'du_thao') = (draft IS
  NOT NULL)`. Nội dung (`DraftInfo`): mẫu, mã các thông tin đã điền, mã các thông tin lấy từ mô tả,
  thông tin bắt buộc chọn để trống, thông tin không có chỗ điền, số ô trống trước / sau, điều khoản
  ưa dùng đã thêm (mã kho, Điều), điều khoản không thêm được, kết quả tự rà soát (mã item). Từ việc
  6.5 có thêm `entered`: giá trị như người soạn đã nhập ("600 triệu"), để soạn tiếp từ chính phiếu đó.
  Các giá trị này vốn đã nằm trong file Word và nội dung đã đọc của phiên bản, nên chỉ người xem được
  hợp đồng mới thấy. **Không bao giờ vào nhật ký hay log** (nhật ký chỉ có mã mẫu và các con số).
  Không cần migration: cột JSONB, bản soạn trước đó không có `entered`.
- File Word lưu vào kho file như file tải lên, tên `du-thao-<loại>.docx`.
- Hạ migration: dự thảo thành bản `upload` (vẫn mở và rà soát được), mất phần thông tin soạn.

Bản được rà soát của một hợp đồng giờ là "bản mới nhất không phải bản đã duyệt", thay cho "bản tải
lên mới nhất" (danh sách hợp đồng, rà soát lại từng phần, giao diện).

## Nhật ký

Hành động `soan_du_thao`, nhóm "Hợp đồng". Câu ví dụ: "Soạn dự thảo phiên bản 1 từ mẫu MAU-DV: điền
6 thông tin (2 từ mô tả), còn 25 ô trống, thêm 1 điều khoản ưa dùng; tự rà soát: 0 rủi ro, 0 cần xem
xét". Chỉ có mã mẫu và các con số. Soạn tiếp ghi thêm phiên bản gốc (`tu_phien_ban`): "Soạn dự thảo
phiên bản 2 (soạn tiếp từ phiên bản 1) từ mẫu MAU-DV: điền 5 thông tin (4 từ mô tả), …".

## Giao diện

Mục "Soạn dự thảo" trên thanh điều hướng (cả hai vai trò), trang `/drafts`:

1. **Mô tả yêu cầu** (không bắt buộc) và nút "Điền phiếu từ mô tả", kèm lời báo dữ liệu nào được gửi
   cho Claude. Kết quả chỉ điền ô còn trống (ô người soạn đã gõ thì giữ). Ô điền từ mô tả có nhãn "Từ
   mô tả" cho tới khi người soạn sửa. Có báo thông tin chưa đọc được và số giá trị bị bỏ.
2. **Loại hợp đồng**: mẫu nào, X đứng ở vai trò nào. Đổi loại không mất phiếu đã điền của loại kia.
3. **Thông tin**: dấu * là bắt buộc, kèm "Để trống, điền sau"; gợi ý cách viết, giới hạn.
4. **Điều khoản ưa dùng đã duyệt**: chọn, xem nguyên văn, biết sẽ vào Điều nào.
5. **Soạn**: tên hợp đồng (mặc định "Dự thảo hợp đồng dịch vụ – <tên bên kia>"). Còn thiếu thông tin
   bắt buộc thì báo, chưa gửi. Soạn xong thì mở trang hợp đồng mới.

Trang hợp đồng có khối "Dự thảo soạn từ mẫu … của X": đã điền gì, còn bao nhiêu ô `[●]`, kết quả tự
rà soát, nút tải file Word và (việc 6.5) nút "Soạn tiếp từ phiếu". Danh sách phiên bản ghi "Dự thảo
soạn từ mẫu MAU-DV". Từ việc 6.5, danh sách hợp đồng có nhãn "Dự thảo từ mẫu MAU-DV" cho hợp đồng có
phiên bản đầu là dự thảo (`ContractSummary.draft_template`).

Trang soạn tiếp (`/drafts?soan_tiep=<mã>`) dùng lại phiếu trên: tiêu đề "Soạn tiếp dự thảo" kèm liên
kết về hợp đồng, phiếu điền sẵn, ô loại hợp đồng bị khóa, không có ô tên, nút "Soạn phiên bản N+1".
Không soạn tiếp được thì trang nói vì sao (không phải người phụ trách, phiên bản mới nhất không phải
dự thảo, đang rà soát, đang chờ duyệt) và không hiện phiếu.

## Lệnh

```bash
legal-agent knowledge validate            # kiểm drafting.yaml với 3 mẫu (cùng style.yaml, checklist…)
legal-agent drafts check [--out thư-mục]  # soạn thử mỗi loại bằng giá trị mẫu của phiếu, tự rà soát
```

`drafts check` cũng tự rà soát chính hợp đồng mẫu để so. Có dự thảo nào ra rủi ro thì trả mã lỗi 1.

## Số đo (không gọi LLM, 30/12/2026)

`legal-agent drafts check`, bộ xếp loại có embedding như máy chủ:

| Loại | Mẫu | Thông tin điền | Ô trống | Rủi ro | Cần xem xét | Mẫu tự rà soát |
|---|---|---|---|---|---|---|
| dich_vu | MAU-DV | 17/17 | 39 → 17 | 0 | 0 | 0 rủi ro |
| mua_ban_hang_hoa | MAU-MB | 15/16 (bảo lãnh để trống: hợp đồng dưới 01 tỷ) | 36 → 16 | 0 | 0 | 0 rủi ro |
| lao_dong | MAU-LD | 21/21 | 24 → 2 (số hợp đồng) | 0 | 0 | 0 rủi ro |

Không có embedding (bộ xếp loại theo tên Điều, như trong test) cũng ra 0 / 0, cả với dự thảo để trống
mọi thông tin. Cả 3 dự thảo đọc lại đúng số Điều của mẫu, nhận ra X là Bên A.

**Chưa đo bằng LLM thật**: phần đọc mô tả (Claude có chép đúng nguyên văn không, bỏ sót bao nhiêu) và
rà soát đầy đủ dự thảo bằng LLM. Cả hai cần khóa API có tiền.

## Giới hạn

- Chỉ soạn được 3 loại hợp đồng X có mẫu, và chỉ ở vai trò của X trong mẫu (bên mua / bên sử dụng
  dịch vụ / người sử dụng lao động). Loại khác cần thêm mẫu và phiếu.
- Phiếu không hỏi bảng chi tiết của phụ lục (nhiều dòng hạng mục / hàng hóa): chỉ dòng đầu (MAU-MB:
  tên hàng) và dòng tổng cộng. Người soạn điền nốt trong file Word rồi tải lên thành phiên bản mới.
  Từ lúc đó không soạn tiếp từ phiếu được nữa (việc 6.5): nên điền xong phiếu trước, sửa Word sau.
- Kiểm "giữ nguyên câu chữ của mẫu" là kiểm phiếu, không kiểm từng dự thảo. Giá trị người soạn nhập
  (vd tên dịch vụ) vẫn là chữ tự do, chỉ bị giới hạn độ dài và ký tự.
- Đọc mô tả không suy ra được thông tin nói gián tiếp ("giá như năm ngoái"). Thông tin đó để trống,
  người soạn điền.
- Tên công ty, địa chỉ trong mô tả được gửi cho Claude (không nhận ra được để ẩn).

## Test

- `tests/test_drafting.py` (56 test, không database, không LLM): đọc tiền / số bằng chữ / ngày / lựa
  chọn / giới hạn; phiếu thật khớp 3 mẫu; các lỗi phiếu bị bắt; để trống thì dự thảo trùng mẫu; điền
  một phần ra `[●]`; lựa chọn lồng thông tin; điều khoản ưa dùng (đánh số tiếp, bỏ dòng Điều, đổi
  bên, "[…]" → "[●]", bỏ qua khác loại); đọc lại file Word và tự rà soát bằng mẫu; đọc mô tả với LLM
  giả (đoạn không có trong mô tả bị bỏ, họ tên và điện thoại không rời máy chủ).
- `tests/test_drafts_api.py` (11 test, PostgreSQL): phiếu và điều khoản đã duyệt; soạn thành hợp đồng
  mới có file Word, nhật ký không có giá trị, người khác không thấy; hỏi lại thông tin thiếu, để trống;
  các lỗi 422; điều khoản ngừng dùng / khác loại; đọc mô tả. Việc 6.5: soạn tiếp thành phiên bản 2
  (lưu phiếu, nhãn dự thảo trên danh sách, so với phiên bản 1, nhật ký), phiếu không đổi 409, mã lạ
  422, đổi loại 409, người khác 404, trưởng phòng 403, đang chờ duyệt 409, phiên bản mới nhất là bản
  tải lên 409.
- `tests/test_db.py`: 2 dòng sai bị CHECK `draft` chặn.
- Giao diện: `src/lib/drafts.test.ts` (7 test); `e2e/main-flow.spec.ts` hai luồng đầu-cuối: đọc mô tả,
  hỏi lại, thêm điều khoản ưa dùng, soạn, xem hợp đồng mới, nhật ký; và (việc 6.5) nhãn dự thảo trên
  danh sách, soạn tiếp với phiếu điền sẵn (nút khóa khi chưa đổi gì), điền thuế suất thành phiên bản
  2, nhật ký.
