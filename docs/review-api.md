# Rà soát qua API

Việc 2.4 (Sprint 2, 25/11/2026). Mã nguồn:
[api/reviews.py](../backend/src/legal_agent/api/reviews.py) (endpoint, luồng SSE),
[review/runs.py](../backend/src/legal_agent/review/runs.py) (chạy đồ thị, lưu kết quả),
[review/service.py](../backend/src/legal_agent/review/service.py) (bộ công cụ dùng chung với CLI),
[api/warmup.py](../backend/src/legal_agent/api/warmup.py) (nạp mô hình ở luồng nền).
Các bước của Agent: [review.md](review.md), sơ đồ ở đầu `review/graph.py`.

## Endpoint

| Endpoint | Làm gì |
|---|---|
| `POST /contracts/{id}/versions/{no}/reviews` (JSON tùy chọn `{"x_party": "A"\|"B", "scope": "thay_doi"\|"toan_bo"}`) | Chạy rà soát; trả **Server-Sent Events** báo tiến độ từng bước |
| `GET /contracts/{id}/versions/{no}/reviews` | Các lần rà soát của một phiên bản, mới nhất trước |
| `GET /reviews/{run_id}` | Kết quả: hồ sơ Plan, loại điều khoản từng Điều, tóm tắt, đề xuất (kèm đoạn sửa), lỗi, token, chi phí. Mỗi đề xuất kèm câu hỏi kiểm tra, tên loại điều khoản và **nguyên văn căn cứ luật** (`citations`, việc 3.3). `suspicious`: câu trong hợp đồng giống lệnh cho công cụ AI — nơi có, nguyên văn, lý do (việc 4.6, [prompt-injection.md](prompt-injection.md)). `legal_bases`: văn bản viện dẫn ở phần căn cứ và tình trạng hiệu lực (việc 5.4, [legal-bases.md](legal-bases.md)) |

`x_party`: chỉ định X là Bên A hay B khi hệ thống không tự nhận ra (vd hợp đồng thật không có Tập
đoàn X) — giống `--x-party` của CLI.

`scope` (việc 5.2, [rereview.md](rereview.md)): bản sửa của một bản đã rà soát mặc định chỉ hỏi lại
phần đã đổi (`thay_doi`); phần không đổi giữ đề xuất và quyết định của lần trước. `toan_bo`: rà soát cả
hợp đồng. Rà soát lại một bản đã có kết quả luôn là rà soát toàn bộ.

Mã lỗi trước khi bắt đầu: hợp đồng của người khác → 404; phiên bản chưa đọc xong (bản scan chưa
OCR) → 409; phiên bản đang được rà soát → 409; máy chủ đang chạy đủ số lần rà soát cùng lúc → 429
(`Retry-After: 60`); tài khoản đã rà soát 20 lần trong một giờ → 429 kèm thời gian chờ
([security.md](security.md#giới-hạn-tần-suất)); chưa cấu hình khóa Anthropic → 503; nạp mô hình / dữ liệu lúc khởi động bị lỗi
(vd Qdrant chưa chạy, chưa nạp kho điều khoản mẫu) → 503 "chưa sẵn sàng — xem GET /health", và
`/health` báo `status: loi` kèm **tên loại lỗi** (`error`, vd `QdrantUnavailableError`) — chi tiết
chỉ ghi vào log máy chủ vì `/health` công khai.

## Sự kiện SSE

Một lần rà soát thật (hợp đồng thử HD-DV-01, 23 Điều, Claude Haiku 5.5, máy phát triển):

```
  0,1 s  run      {run_id: 1}
  0,1 s  step     plan bat_dau
  9,2 s  step     plan xong   {contract_type: dich_vu, x_role: ben_mua, condition: thuong_mai, articles: 23, missing: 0}
  9,3 s  step     digest bat_dau          ← tóm tắt (LLM)
 22,6 s  step     ask bat_dau             ← hỏi LLM theo từng Điều, song song
 37,6 s  : ping                           ← bước lâu: máy chủ gửi ping mỗi 15 giây giữ kết nối
 64,3 s  step     verify xong {findings_so_far: 10}
 64,3 s  step     ask_again bat_dau       ← chỉ có khi có câu cần hỏi lại
 70,2 s  step     propose bat_dau         ← viết đoạn sửa (LLM)
 87,4 s  done     {findings: 9, needs_review: 1, with_proposal: 6, errors: 0, cost_usd: 0.0295, seconds: 87.3}
```

Định dạng trên dây: mỗi sự kiện là một dòng `data: {json}` rồi một dòng trống; trường `type` cho biết
loại sự kiện. Dòng bắt đầu bằng `:` là ping giữ kết nối. Từ việc 5.4, `plan` có thêm `preamble` (số đề
xuất cho phần căn cứ), còn `missing` chỉ đếm điều khoản thiếu.

```
data: {"type":"run","run_id":1}

data: {"type":"step","step":"plan","label":"Xác định loại hợp đồng, …","status":"xong","plan":{"contract_type":"dich_vu","x_role":"ben_mua","condition":"thuong_mai","articles":23,"missing":0},"findings_so_far":null}

: ping

data: {"type":"done","run_id":1,"findings":9,"needs_review":1,"with_proposal":6,"errors":0,"cost_usd":0.0295,"seconds":87.3}
```

| `type` | Dữ liệu (model trong OpenAPI) |
|---|---|
| `run` | `RunEvent`: `run_id` — gửi ngay khi bắt đầu |
| `step` | `StepEvent`: `step`, `label`, `status` (`bat_dau` \| `xong`); `plan` (khi bước plan xong: loại hợp đồng, vai trò của X, thương mại / dân sự, số Điều, số rủi ro "thiếu"); `findings_so_far` (khi bước verify xong) |
| `done` | `DoneEvent`: `run_id`, `findings`, `illegal` (trong đó số cảnh báo trái luật, việc 5.3), `needs_review`, `with_proposal`, `errors`, `cost_usd`, `seconds` |
| `error` | `ErrorEvent`: `run_id`, `message` |

OpenAPI mô tả đủ 4 loại (oneOf + discriminator theo `type`), nên giao diện có kiểu TypeScript sinh tự
động cho từng loại — [frontend.md](frontend.md#kiểu-dữ-liệu-và-client-api-việc-28). *(Đổi 30/11/2026, việc 2.8: trước đó tên sự
kiện nằm ở dòng `event:` của SSE; chuyển vào `type` để OpenAPI mô tả được dữ liệu của từng loại.)*

Các bước: `nap_mo_hinh` (chỉ khi máy chủ vừa khởi động) → `plan` → `prepare` → `digest` → `assign` →
`ask` → `verify` → [`ask_again` → `verify_again`] → `explore` (rủi ro ngoài checklist, việc 5.5) →
`propose` → `finalize`. `label` là tên tiếng
Việt để hiển thị. Sự kiện không chứa nội dung hợp đồng.

Trên Swagger, kết quả chỉ hiện khi đã xong (Swagger không đọc luồng). Giao diện web đọc từng sự kiện
bằng `fetch` + đọc luồng — hàm `streamReview` trong `frontend/src/lib/api/review-stream.ts`; không
dùng được `EventSource` của trình duyệt vì nó chỉ gửi `GET` và không gửi thân yêu cầu.

## Chạy ở đâu, ngắt kết nối thì sao

- Rà soát chạy **trong request** (quyết định 5): Cloud Run chỉ cấp CPU khi đang có request.
- Đồ thị chạy ở một luồng riêng; luồng SSE chỉ đọc sự kiện. **Trình duyệt đóng giữa chừng thì lần rà
  soát vẫn chạy nốt và lưu kết quả** — không mất tiền LLM đã gọi; xem lại ở `GET /reviews/{id}`.
  Trên Cloud Run, sau khi kết nối đóng CPU có thể bị bóp, nhưng phần còn lại chủ yếu là chờ API
  Anthropic nên vẫn xong.
- Mỗi lần rà soát có client LLM và Agent riêng: token, chi phí của hai lần chạy cùng lúc không lẫn
  vào nhau. Phần nặng (mô hình nhúng, checklist, bộ xếp loại Điều, kho luật, hợp đồng mẫu) dựng một
  lần khi máy chủ khởi động.
- Tối đa `LCA_REVIEW_MAX_CONCURRENT` (2) lần rà soát cùng lúc trên một máy (1 vCPU).
- Mỗi phiên bản chỉ một lần rà soát đang chạy (index `uq_review_runs_running_version`). Lần "đang
  chạy" bị kẹt (máy chủ tắt giữa chừng) tự chuyển sang `loi` với lời nhắc rà soát lại, và ghi
  nhật ký `ra_soat_loi` (người làm: hệ thống) — [audit.md](audit.md).
- **Nhịp tim (việc 7.3).** Trước đây lần chạy quá 15 phút kể từ lúc bắt đầu bị coi là kẹt — hợp
  đồng dài (39 trang, ~45 lần gọi LLM) có thể chạy lâu hơn thế, bị đánh dấu `loi` khi vẫn đang chạy,
  rồi lúc xong lại ghi đè thành `xong`. Giờ khi đồ thị chạy, một luồng nền cập nhật
  `review_runs.heartbeat_at` mỗi phút (`Heartbeat` trong `review/runs.py`; mỗi bước mới cũng cập
  nhật). Lần chạy chỉ bị coi là kẹt khi **quá 5 phút không có nhịp tim** (`STALE_RUN`) hoặc **chạy
  quá 60 phút** (`MAX_RUN`, chặn lần chạy treo mà vẫn đập nhịp). Lần đã bị chuyển `loi` mà đồ thị
  chạy xong sau đó: `save_result` khóa dòng (`SELECT … FOR UPDATE`), thấy không còn `dang_chay` thì
  **không ghi kết quả** (`RunExpired`) — trạng thái `loi` giữ nguyên, sự kiện `error` báo người dùng
  rà soát lại.
- Lỗi trong đồ thị → lần rà soát `loi`, sự kiện `error`. Log máy chủ chỉ ghi **loại lỗi**, vì thông
  điệp lỗi có thể chứa nội dung hợp đồng.

## Khởi động: nạp mô hình ở luồng nền

Trước đây máy chủ chỉ nhận request khi đã nạp xong mô hình (lần gọi nguội trên Cloud Run ~44 giây,
[deploy.md](deploy.md)). Giờ mô hình và bộ công cụ rà soát nạp ở luồng nền:

| | Trước | Sau |
|---|---|---|
| Đăng nhập, upload, xem hợp đồng khi máy vừa bật | Chờ ~44 giây | Trả lời ngay |
| Rà soát khi máy vừa bật | Chờ ~44 giây | Sự kiện `nap_mo_hinh` rồi chạy tiếp |
| `/health` | Chờ mô hình | Trả ngay: `dang_khoi_dong` / `san_sang` / `loi`, kèm số giây nạp |

Đo trên máy phát triển: đăng nhập trả lời khi mô hình còn đang nạp; nạp mô hình 13,4 giây, dựng bộ
công cụ 0,6 giây (vector của các Điều mẫu đã có sẵn trong bộ nhớ đệm).

## Lưu gì

Bảng `review_runs` (một dòng mỗi lần) và `findings` (một dòng mỗi đề xuất) — [database.md](database.md):

- Hồ sơ Plan, loại điều khoản từng Điều, tóm tắt + dữ kiện chính, lỗi.
- Đề xuất: item, Điều, rủi ro / cần xem xét, mức độ, loại rủi ro (`risk_kind`; `trai_luat` là cảnh
  báo trái luật, việc 5.3 — [illegal.md](illegal.md)), giải thích, nguyên văn trích, căn cứ luật, hướng
  sửa chung, đoạn sửa riêng (thay / chèn).
- Chẩn đoán (để chỉnh prompt): câu trả lời bị loại ở bước kiểm chứng, đoạn sửa bị loại, câu đã hỏi
  lại, số giây; câu giống lệnh cho công cụ AI (`diagnostics.suspicious`, việc 4.6); văn bản ở phần căn
  cứ (`diagnostics.legal_bases`, việc 5.4).
- Token trong `usage`, chi phí trong cột `cost_usd` (NUMERIC).
- Nhật ký: `ra_soat`, `ra_soat_xong` (số đề xuất, số cảnh báo trái luật, chi phí, số câu nghi cài lệnh
  cho AI, dùng lại bao nhiêu phần của phiên bản nào), `ra_soat_loi` — không có nội dung hợp đồng.
- Dùng lại lần rà soát bản trước (việc 5.2): `base_run_id`, `diagnostics.reuse`, dấu vân tay
  `diagnostics.fingerprint`; đề xuất và quyết định chép sang có `carried_from_id`
  ([rereview.md](rereview.md)).

Lúc bắt đầu, lần rà soát đọc các điều khoản đang dùng trong kho điều khoản ưa dùng (việc 6.1). Bước
đề xuất sửa dùng đúng ảnh chụp đó tới khi xong; duyệt hay ngừng dùng giữa chừng không làm đổi lần đang
chạy ([preferred-clauses.md](preferred-clauses.md)).

Ghi chú áp dụng của checklist (việc 6.2) cũng được đọc một lần lúc bắt đầu. Ghi chú đi kèm câu hỏi của
đúng item, ở bước hỏi và bước đề xuất sửa. Mã ghi chú đã dùng nằm ở `diagnostics.item_notes` (vd
`{"CH-13": 4}`), để đo tỷ lệ chấp nhận trước / sau. Ghi chú vào dấu vân tay, nên đổi ghi chú thì lần
rà soát bản sửa tiếp theo là rà soát toàn bộ ([item-notes.md](item-notes.md)).

## Việc cho 2.7 (triển khai)

Bộ công cụ rà soát đọc `data/knowledge`, `data/contracts` (mẫu và thử), `data/processed/legal` (kho
luật, tạo bằng `legal-agent corpus crawl`), bộ nhớ đệm vector `data/processed/contracts/embeddings/`,
và kết nối Qdrant (collection `template_clauses` — trên cloud là Qdrant Cloud, nạp bằng
`legal-agent index templates`). Thiếu thì `/health` báo `loi`, đăng nhập / upload vẫn chạy, rà soát
trả 503.

✅ 30/11/2026: image đã đóng đủ dữ liệu này (build từ thư mục gốc repo) — đã kiểm dựng bộ công cụ chỉ
từ dữ liệu trong image: 0,6 giây, không phải nhúng lại câu nào ([deploy.md](deploy.md)). Còn lại:
Qdrant Cloud.

Đo trên Cloud Run (01/12/2026, HD-DV-01, 1 vCPU): cả lần rà soát **150 giây**; bước `plan` (nhúng
từng đoạn của hợp đồng) 83 giây so với 9 giây trên máy phát triển — trong timeout 15 phút; cần nhanh
hơn thì tăng 2 vCPU. Mô hình nạp ở luồng nền chỉ chạy được khi Cloud Run để CPU luôn được cấp — xem
[deploy.md](deploy.md).

