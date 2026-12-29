# Chỉ rà soát lại phần đã đổi (việc 5.2)

Bản sửa của một hợp đồng ([versions.md](versions.md)) thường chỉ đổi vài Điều. Khi rà soát bản sửa,
phần **không đổi** so với bản trước đã rà soát thì không hỏi lại LLM: đề xuất của lần trước được chép
sang, kèm đoạn sửa và **quyết định của luật sư**. Chỉ phần sửa / thêm được hỏi lại. Tiết kiệm lời gọi
LLM, token, thời gian, và luật sư không phải quyết định lại những gì đã quyết.

Mã:
- `backend/src/legal_agent/review/incremental.py`: phần nào dùng lại được, đề xuất nào chép sang. Không
  đụng cơ sở dữ liệu.
- `review/graph.py`: các nút prepare, digest, assign, propose dùng kết quả đó.
- `review/runs.py`: nạp lần rà soát trước (`previous_review`), chép quyết định (`_carry_decisions`).
- `api/reviews.py`: tham số `scope`.
- `review/rereview_eval.py`: đo.
- Giao diện: `frontend/src/lib/rereview.ts`.

## Dùng lại lần rà soát nào

Lần rà soát xong (có LLM) mới nhất của **bản trước gần nhất đã rà soát**. Bản trước được tìm bằng cách
đi ngược theo bản mà phiên bản này sửa từ đó (`parent_version_id`):

- Bản đã duyệt (`origin = ap_dung`) không được rà soát. Gặp bản đó thì đi tiếp tới bản được trình.
- Bản chưa rà soát xong thì đi tiếp tới bản trước nó.
- Không có bản nào thì rà soát toàn bộ, như bản đầu tiên.

**Rà soát lại một bản đã có kết quả luôn là rà soát toàn bộ.** Dùng lại bản trước nữa sẽ bỏ qua các
quyết định vừa ghi trên chính bản này.

`GET /contracts/{id}` trả `review_base_version_no` cho từng phiên bản: số của bản sẽ được dùng lại khi
rà soát phiên bản đó, hoặc `null` nếu sẽ rà soát toàn bộ.

## Phần nào được dùng lại

Một **phần** là thông tin các bên (kèm khối ký tên), một Điều, hoặc một phụ lục. Phần ở bản mới được
dùng lại khi đủ cả ba điều kiện sau.

**1. Câu chữ giữ nguyên.**
- Điều và phụ lục: so sánh của việc 5.1 xếp phần đó là `giu_nguyen`. Khi so, bỏ qua số khoản đầu đoạn
  và khoảng trắng thừa, nên **đánh số lại vẫn tính là giữ nguyên**. Đề xuất chép sang mang số Điều mới.
- Thông tin các bên: so toàn bộ chữ, kể cả khối ký tên.

**2. Được hỏi cùng các câu hỏi.** Loại điều khoản của Điều đó (bước plan) giống lần trước. Nếu xếp loại
khác thì câu hỏi checklist khác, nên phải hỏi lại.

**3. Đoạn trích và câu cần thay cũ vẫn còn nguyên văn trong phần đó.** Khi trưởng phòng duyệt, đoạn
sửa được áp dụng bằng cách tìm đúng câu cần thay ([approvals.md](approvals.md)). Ví dụ: đoạn sửa cũ
thay câu "17.3. …". Điều 17 được đánh số lại thành Điều 18, nên câu đó giờ là "18.3. …". Khi duyệt sẽ
không tìm thấy câu "17.3. …", vì vậy Điều 18 được hỏi lại.

Ba việc **luôn chạy lại** khi có gì đổi, vì có thể dựa vào phần đã đổi:

| Việc | Vì sao |
|---|---|
| Tóm tắt và dữ kiện chính (bước digest) | Là bối cảnh chung gửi kèm mọi câu hỏi |
| Câu hỏi về toàn bộ hợp đồng (`scope: whole_contract`, vd mâu thuẫn giữa các Điều) | Đọc nhiều Điều cùng lúc |
| Rủi ro "thiếu điều khoản" | Do code tính ở bước plan, không tốn LLM |

Không phần nào đổi thì dùng lại cả tóm tắt và câu hỏi toàn bộ hợp đồng: **không gọi LLM lần nào**.

Rủi ro "thiếu" mà lần trước cũng thiếu thì giữ đề xuất cũ: đoạn chèn và quyết định. Nếu đề xuất cũ
không còn đúng (đã có điều khoản đó) thì bỏ, còn rủi ro thiếu mới thì soạn đoạn chèn mới. Các lần so
ngưỡng của item `rule` ở phần dùng lại cũng được chép sang (`diagnostics.rule_checks`), để vẫn xem lại
được vì sao một rủi ro bị sót.

Phần căn cứ (văn bản hết hiệu lực, việc 5.4 — [legal-bases.md](legal-bases.md)) cũng do code kiểm lại
mỗi lần. Dòng căn cứ nào ra đề xuất **y hệt** lần trước (cùng dòng, lời giải thích, căn cứ, đoạn sửa)
thì giữ đề xuất cũ cùng quyết định (`Reuse.preamble`). Dòng đã sửa, hoặc danh mục / tình trạng vbpl.vn
đổi làm lời giải thích khác đi, thì thành đề xuất mới. `findings_carried` đếm cả ba loại đề xuất được
chép.

## Rà soát toàn bộ khi kết quả cũ không còn dùng được

| `full_reason` | Khi nào | Câu hiển thị |
|---|---|---|
| `checklist` | Dấu vân tay khác lần trước. Dấu được tính từ: câu lệnh cho LLM (rà soát, tóm tắt, đề xuất), toàn bộ checklist, mô hình, mức suy nghĩ, ẩn danh, có / không soạn đề xuất. Lần rà soát chạy trước việc 5.2 không có dấu | "Checklist hoặc cách hỏi LLM đã đổi từ lần rà soát phiên bản 1" |
| `ho_so` | Loại hợp đồng, thương mại / dân sự, vai trò của X, hoặc X là bên nào khác lần trước | "Loại hợp đồng hoặc vai trò của Tập đoàn X khác lần rà soát phiên bản 1" |
| `bo_phan` | Bản mới bỏ một Điều / phụ lục của bản cũ. Câu trả lời ở các phần khác có thể đã dựa vào phần bị bỏ, vì "nội dung đó nằm ở Điều khác" là một cách trả lời "không có rủi ro" của prompt | "Bản mới bỏ Điều 14 so với phiên bản 1 — câu trả lời ở các phần khác có thể đã dựa vào phần này" |

Người dùng cũng chọn được **Rà soát toàn bộ** (`scope = "toan_bo"`), vd khi nghi phần không đổi bị ảnh
hưởng bởi phần đã sửa.

## Quyết định được giữ

Mỗi đề xuất chép sang được lưu thành dòng `findings` **mới** của lần rà soát mới. Dòng đó có
`carried_from_id` trỏ về đề xuất gốc.

Quyết định hiện hành của đề xuất gốc được chép thành **dòng `decisions` mới**:
- giữ nguyên người quyết định, lúc quyết định, lý do và câu đã sửa;
- có `carried_from_id` trỏ về quyết định gốc.

Bảng `decisions` chỉ cho thêm dòng, nên mọi chỗ đọc quyết định vẫn chạy như cũ: đếm quyết định, điều
kiện trình, áp dụng khi duyệt. Đổi một quyết định đã giữ thì thêm dòng mới như thường; dòng đã chép không
bị sửa. Trong lịch sử quyết định của đề xuất (`GET /findings/{id}/decisions`), dòng chép đứng đầu và
có `carried_from_id`.

Xóa hẳn hợp đồng ([database.md](database.md)) xóa cả quyết định gốc lẫn quyết định đã chép. Khóa ngoại
`decisions.carried_from_id` là `ON DELETE CASCADE`. Không dùng `SET NULL` vì trigger chỉ-thêm chặn mọi
lệnh sửa dòng quyết định.

## API

| Chỗ | Trường |
|---|---|
| `POST /contracts/{id}/versions/{n}/reviews` | `scope`: `thay_doi` (mặc định) / `toan_bo` |
| Sự kiện SSE `step` của bước `assign` | `reuse`: `base_version_no`, `parts_reused`, `parts_total`, `questions_skipped`, `message` (lý do rà soát toàn bộ, `null` khi có dùng lại) |
| `ReviewSummary.reuse` (danh sách lần rà soát, `GET /reviews/{id}`) | Như trên, thêm `full_reason`, `findings_carried`, `decisions_carried`. `null` khi không có bản trước để dùng lại, hoặc người dùng chọn rà soát toàn bộ |
| `FindingOut.carried_from` | `finding_id`, `version_no`, `article`: đề xuất gốc, ở phiên bản nào, khi đó là Điều nào |
| `DecisionOut.carried_from_id` | Quyết định gốc khi quyết định được giữ từ lần trước |
| `VersionDetail.review_base_version_no` | Xem [Dùng lại lần rà soát nào](#dùng-lại-lần-rà-soát-nào) |

Lưu trữ:
- `review_runs.base_run_id`: lần rà soát được dùng lại.
- `review_runs.diagnostics.fingerprint` và `diagnostics.reuse`: chỉ số và nhãn phần, không có nội dung
  hợp đồng.
- `findings.carried_from_id`.
- `decisions.carried_from_id`: migration 0005.

Nhật ký ([audit.md](audit.md)) ghi một trong hai câu:
- "Rà soát xong: 2 rủi ro, 0 cần xem xét, chi phí 0,005 US$; dùng lại kết quả phiên bản 1 cho 21/22
  phần không đổi, giữ 2 quyết định";
- "…; rà soát toàn bộ, không dùng lại kết quả phiên bản 1".

## Giao diện

- Bản sửa của một bản đã rà soát có nút chính **Rà soát phần đã đổi** và nút phụ **Rà soát toàn bộ**,
  kèm dòng "Phiên bản 1 đã được rà soát: chỉ hỏi lại các Điều đã sửa hoặc thêm; phần không đổi giữ đề
  xuất và quyết định của lần đó."
- Đang rà soát: dưới bước phân công câu hỏi có dòng "Dùng lại 21/22 phần không đổi của phiên bản 1 —
  bỏ qua 80 câu hỏi", hoặc lý do rà soát toàn bộ.
- Dưới kết quả: "Dùng lại kết quả phiên bản 1 cho 21/22 phần không đổi, giữ 1 quyết định.", hoặc
  "Rà soát toàn bộ: …".
- Thẻ đề xuất có nhãn **Giữ từ phiên bản 1**. Nếu Điều đã được đánh số lại thì nhãn ghi thêm ", khi đó
  là Điều 17", vì lời giải thích cũ có thể còn nhắc số Điều cũ. Quyết định ghi thêm "· giữ từ phiên
  bản 1".

## Giới hạn

- **Phụ thuộc chéo giữa các Điều.** Một Điều không đổi có thể đã được trả lời dựa vào một Điều khác vừa
  bị sửa. Ba cách giảm rủi ro này:
  - bỏ Điều nào thì rà soát toàn bộ;
  - tóm tắt và câu hỏi toàn bộ hợp đồng luôn chạy lại;
  - luật sư chọn được rà soát toàn bộ.

  Phần còn lại vẫn là rủi ro: sửa Điều 4 có thể làm câu trả lời cũ ở Điều 9 thành sai.
- **Đánh số lại:** đề xuất chép sang mang số Điều mới, nhưng lời giải thích do LLM viết lần trước có
  thể nhắc số cũ (nhãn "khi đó là Điều X" để luật sư biết). Tham chiếu trong câu ("theo khoản 12.2")
  được sửa theo số mới thì câu chữ khác đi, nên Điều đó được hỏi lại.
- **Kết quả ổn định hơn rà soát toàn bộ.** LLM không trả lời giống hệt nhau giữa hai lần, nên rà soát
  toàn bộ bản 2 có thể nêu khác bản 1 ở cả những Điều không đổi. Dùng lại thì phần không đổi giữ đúng
  kết quả luật sư đã xem.

## Số đo

```powershell
cd backend
legal-agent review eval-rereview            # 3 hợp đồng thử × 2 kiểu sửa; tốn phí LLM thật
legal-agent review eval-rereview --only HD-DV-03 --edit sua_dieu
```

Mỗi hợp đồng thử được xử lý như sau:
1. Rà soát đầy đủ bản 1.
2. Sinh bản 2 theo từng kiểu sửa:
   - `sua_dieu`: thêm một khoản trung tính vào Điều giữa hợp đồng;
   - `them_dieu`: chèn một Điều mới ở giữa, các Điều sau đánh số lại, cả số khoản đầu đoạn.
3. Rà soát bản 2 hai cách: chỉ phần đã đổi, và toàn bộ.

Báo cáo `data/processed/review/rereview.json` ghi lời gọi LLM, token vào (kể cả đọc / ghi cache), token
ra, chi phí, thời gian và mức tiết kiệm. Báo cáo còn so kết quả hai cách theo (item, Điều, mức). Phép so
chỉ tính rủi ro do LLM tìm; rủi ro "thiếu" do code tính nên luôn giống nhau. Có hai chỉ số so:
- `incremental_vs_full`: chỉ phần đã đổi so với toàn bộ;
- `v1_vs_full`: bản 1 so với rà soát toàn bộ bản 2, chỉ ở phần không đổi. Đây là mức dao động giữa hai
  lần rà soát toàn bộ, để biết khác biệt ở chỉ số trên có phải do dùng lại hay không.

Kết quả: chưa đo bằng LLM thật.

## Test

- `backend/tests/test_rereview.py` (13 test, LLM giả, không cần cơ sở dữ liệu):
  - không đổi gì thì không gọi LLM lần nào;
  - sửa một Điều thì chỉ hỏi Điều đó, cùng tóm tắt và câu hỏi toàn bộ hợp đồng;
  - đổi xếp loại thì hỏi lại;
  - đánh số lại thì chép sang với số mới;
  - đoạn sửa cũ hoặc đoạn trích cũ không còn nguyên văn thì hỏi lại;
  - bỏ Điều, đổi checklist / mô hình, hoặc đổi hồ sơ thì rà soát toàn bộ;
  - rủi ro "thiếu" chỉ chép khi vẫn thiếu;
  - lệnh đo.
- `backend/tests/test_reviews.py` (2 test qua API, PostgreSQL):
  - bản 1 có 2 quyết định, rồi rà soát phần đã đổi của bản 2: quyết định được chép (cùng người, cùng
    lúc, trỏ về dòng gốc), có `base_run_id`, câu nhật ký đúng;
  - đổi quyết định đã giữ;
  - rà soát lại bản 2 thì rà soát toàn bộ;
  - bản 3 chọn `toan_bo`;
  - xóa hẳn hợp đồng có quyết định đã chép;
  - bỏ Điều cuối thì rà soát toàn bộ, kèm câu nhật ký.
- `frontend/src/lib/rereview.test.ts` (4 test).
- Test đầu-cuối "bản sửa của hợp đồng": chấp nhận CH-23 ở bản 1 → rà soát phần đã đổi của bản 2 → thấy
  "Dùng lại kết quả phiên bản 1 cho 21/22 phần không đổi, giữ 1 quyết định.", nhãn "Giữ từ phiên
  bản 1", CH-23 vẫn Chấp nhận; nút còn lại là "Rà soát lại".
