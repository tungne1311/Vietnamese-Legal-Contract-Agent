# Cơ sở dữ liệu

Việc 2.1 (Sprint 2, 23/11/2026). PostgreSQL 18: trên máy chạy bằng `docker-compose`, trên cloud là
Cloud SQL (việc 2.7). Bảng viết bằng SQLModel trong
[backend/src/legal_agent/db/models.py](../backend/src/legal_agent/db/models.py), migration bằng
Alembic trong [backend/migrations](../backend/migrations).

## Các bảng

```mermaid
erDiagram
    users ||--o{ user_sessions : "đăng nhập"
    users ||--o{ contracts : "tạo"
    contracts ||--|{ contract_versions : "có các phiên bản"
    contract_versions ||--o{ contract_versions : "sửa từ (parent)"
    contract_versions ||--o{ review_runs : "được rà soát"
    review_runs ||--o{ findings : "sinh đề xuất"
    findings ||--o{ decisions : "luật sư quyết định"
    contracts ||--o{ approvals : "trình / duyệt / trả lại"
    users ||--o{ audit_log : "làm gì, lúc nào"
    decisions |o--o| preferred_clauses : "câu đã sửa đề nghị vào kho"
    contracts |o--o{ preferred_clauses : "nguồn"
    preferred_clauses |o--o| preferred_clauses : "bản sửa thay cho / gộp vào"
```

| Bảng | Một dòng là | Ghi chú |
|---|---|---|
| `users` | Một tài khoản | Vai trò `chuyen_vien` / `truong_phong`. Email lưu chữ thường. Mật khẩu chỉ lưu bản băm argon2 (việc 2.2). Không xóa tài khoản, chỉ khóa (`is_active`) |
| `user_sessions` | Một phiên đăng nhập | Migration 0002 (việc 2.2). Chỉ lưu mã băm SHA-256 của token; hết hạn, thu hồi — xem [auth.md](auth.md) |
| `contracts` | Một hợp đồng cần rà soát | `status`: `dang_ra_soat` → `da_trinh` → `da_duyet` / `tra_lai` (Sprint 4) |
| `contract_versions` | Một file hợp đồng đã tải lên | Số phiên bản 1, 2, 3… trong mỗi hợp đồng; thông tin file (tên, dung lượng, SHA-256, vị trí trên Cloud Storage); kết quả đọc thành cấu trúc (`parsed`, JSONB). Đã thiết kế sẵn cho Sprint 5 (so sánh phiên bản): `parent_version_id`, `origin = ap_dung` cho bản sinh ra từ các đề xuất đã chấp nhận khi trưởng phòng duyệt (việc 4.3), kèm `applied_changes` (JSONB: đề xuất nào đã / chưa vào văn bản và vì sao — chỉ mã và số; migration 0004). `origin = du_thao` cho bản soạn từ mẫu của X (việc 6.4), kèm `draft` (JSONB: mẫu, mã các thông tin đã điền, số ô trống, điều khoản ưa dùng đã thêm, kết quả tự rà soát; migration 0011, [drafting.md](drafting.md)). Từ việc 6.5 `draft.entered` có thêm giá trị như người soạn nhập, để soạn tiếp từ phiếu (giá trị vốn đã có trong file và nội dung đã đọc của phiên bản; không vào nhật ký) |
| `review_runs` | Một lần chạy Agent rà soát trên một phiên bản | Trạng thái, bước đang chạy (để báo tiến độ), mô hình, hồ sơ hợp đồng (Plan), tóm tắt, lỗi, token, chi phí. `heartbeat_at` (migration 0013, việc 7.3): nhịp tim mỗi phút khi đang chạy — quá 5 phút không có nhịp tim, hoặc chạy quá 60 phút, thì coi là kẹt ([review-api.md](review-api.md)) |
| `findings` | Một đề xuất cho luật sư | Item checklist, Điều (`"CC"`: phần căn cứ), cách kiểm (`method`: `missing` / `rule` / `llm` / `can_cu` — văn bản hết hiệu lực ở phần căn cứ, migration 0007, việc 5.4 / `ngoai_checklist` — rủi ro checklist chưa hỏi, Agent tự nêu rồi tra luật, migration 0008, việc 5.5), mức độ, loại rủi ro (`risk_kind`, migration 0006; `trai_luat`: cảnh báo trái luật, việc 5.3), giải thích, nguyên văn trích, căn cứ luật, đoạn sửa riêng (thay / chèn). Đề xuất chép từ lần rà soát bản trước cho phần không đổi có `carried_from_id` (việc 5.2) |
| `decisions` | Một quyết định của luật sư | `chap_nhan` / `tu_choi` (bắt buộc lý do) / `sua_chap_nhan` (bắt buộc câu đã sửa). **Chỉ thêm**. Quyết định giữ từ lần rà soát bản trước có `carried_from_id` trỏ về quyết định gốc (việc 5.2) |
| `approvals` | Một lần trình / duyệt / trả lại | Trả lại bắt buộc có nhận xét. **Chỉ thêm** |
| `audit_log` | Một việc ai đó đã làm | Ai, lúc nào, làm gì, với đối tượng nào. **Chỉ thêm, không bao giờ xóa** |
| `preferred_clauses` | Một điều khoản trong kho điều khoản ưa dùng | Migration 0009 (việc 6.1). Câu đã sửa của một quyết định "Sửa rồi chấp nhận", đã bỏ thông tin riêng; loại hợp đồng, loại điều khoản, X là Bên nào. Trạng thái `cho_duyet` → `da_duyet` / `tu_choi` → `ngung_dung`; đổi tại chỗ, mỗi lần đổi một dòng nhật ký. UNIQUE `decision_id`. CHECK: từ chối, ngừng dùng có lý do; có người duyệt khi và chỉ khi có giờ duyệt. Việc 6.5 (migration 0012): câu chữ không sửa tại chỗ. `replaces_id` (bản sửa thay cho điều khoản nào, UNIQUE) và `merged_into_id` (đã gộp vào điều khoản nào; CHECK chỉ khi `ngung_dung`), cả hai trỏ về chính bảng, `ON DELETE RESTRICT`, CHECK khác chính nó — [preferred-clauses.md](preferred-clauses.md) |
| `item_notes` | Một ghi chú áp dụng của trưởng phòng cho một item checklist | Migration 0010 (việc 6.2). Agent đọc kèm câu hỏi của item đó ở mọi lần rà soát sau. Mỗi item tối đa một bản đang dùng (index UNIQUE một phần trên `item` khi `retired_at IS NULL`). Sửa là thêm bản mới có `replaces_id`, bản cũ thôi dùng; bỏ hẳn thì bắt buộc `retire_note`. CHECK: câu 1–600 ký tự; có người thôi dùng khi và chỉ khi có giờ thôi dùng. Không gắn với hợp đồng — [item-notes.md](item-notes.md) |

Ví dụ một vòng: chuyên viên tải `hd.docx` lên → 1 dòng `contracts` + 1 dòng `contract_versions`
(phiên bản 1) → bấm Rà soát → 1 dòng `review_runs` + 12 dòng `findings` → với rủi ro MB-06 chuyên
viên bấm Chấp nhận, rồi đổi ý bấm Từ chối kèm lý do → 2 dòng `decisions`, dòng mới nhất là quyết định
hiện hành → trình trưởng phòng → 1 dòng `approvals`, `contracts.status = da_trinh`. Mỗi bước thêm một
dòng `audit_log`.

## Quy tắc thiết kế

Theo skill `postgresql-table-design`:

- Khóa chính `BIGINT GENERATED ALWAYS AS IDENTITY`. PostgreSQL **không tự tạo index cho khóa ngoại**,
  nên mọi khóa ngoại đều có index (riêng, hoặc là cột đầu của một index / UNIQUE nhiều cột).
- Chuỗi là `TEXT`, thời điểm là `TIMESTAMPTZ`, tiền là `NUMERIC(10,6)`, dữ liệu bán cấu trúc
  (hợp đồng đã đọc, hồ sơ Plan, tóm tắt) là `JSONB`.
- Tập giá trị nhỏ dùng `TEXT + CHECK` thay cho `ENUM`: thêm giá trị chỉ cần sửa CHECK. Giá trị là
  tiếng Việt không dấu giống checklist. Test kiểm tra các tập này trùng với kết quả Agent sinh ra
  (`CheckMethod`, `Proposal.kind`, mức độ trong taxonomy…).
- Tên ràng buộc đặt theo quy ước cố định (`ck_<bảng>_<tên>`, `fk_…`, `uq_…`, `ix_…`) để migration
  về sau gọi đúng tên.

## Quy tắc nghiệp vụ nằm ngay trong cơ sở dữ liệu

Code ở API cũng kiểm tra, nhưng cơ sở dữ liệu chặn thêm một lớp — một lỗi ở API không làm hỏng được
những điều sau:

| Quy tắc | Ràng buộc |
|---|---|
| Bản scan chỉ được đọc bằng OCR (gửi Google Document AI) khi đã có người đồng ý | `ck_contract_versions_ocr_needs_consent`: `source_format = 'ocr'` thì phải có `ocr_consent_at` |
| Đồng ý OCR hai lần chỉ gửi một lần | Trạng thái `dang_doc` (migration 0003), nhận bằng một câu `UPDATE` có điều kiện — xem [upload.md](upload.md) |
| Mỗi phiên bản chỉ có tối đa một lần rà soát đang chạy (bấm "Rà soát" hai lần không chạy hai lần) | Index UNIQUE một phần `uq_review_runs_running_version` (`WHERE status = 'dang_chay'`) |
| Từ chối phải có lý do; "Sửa rồi chấp nhận" phải có câu đã sửa, và chỉ khi đó mới có | `ck_decisions_reason`, `ck_decisions_edited_text` |
| Trả lại phải có nhận xét | `ck_approvals_comment` |
| Đề xuất "thay" có cả câu cũ lẫn câu mới; "chèn" chỉ có điều khoản chèn | `ck_findings_proposal` |
| Lần rà soát đã xong / lỗi thì có giờ kết thúc, đang chạy thì chưa | `ck_review_runs_finished_at` |

Lưu ý khi viết CHECK: PostgreSQL coi `NULL` là **đạt**. `CHECK (length(reason) > 0)` vẫn để lọt
`reason = NULL`, nên phải viết rõ `reason IS NOT NULL AND length(btrim(reason)) > 0` — có test cho
đúng trường hợp này.

## Bảng chỉ-thêm và xóa dữ liệu theo yêu cầu

Hai yêu cầu kéo về hai phía: nhật ký và quyết định **không được sửa** (đề bài), nhưng khách hàng có
quyền yêu cầu **xóa hợp đồng** của mình (việc 4.5 — trưởng phòng xóa qua `DELETE /contracts/{id}`,
xem [security.md](security.md#xóa-dữ-liệu-theo-yêu-cầu)). Cách xử lý:

| Bảng | UPDATE | DELETE | Khi xóa hợp đồng theo yêu cầu |
|---|---|---|---|
| `decisions`, `approvals` | Chặn | Chặn | Bị xóa cùng hợp đồng — chỉ qua `purge_contract` |
| `audit_log` | Chặn | Chặn, kể cả khi xóa hợp đồng | Giữ lại |
| `preferred_clauses` | Được (đổi trạng thái) | Được | Đang chờ, bị từ chối: bị xóa trong `purge_contract`. Đã duyệt, ngừng dùng: giữ lại, `contract_id` / `decision_id` thành `NULL` (`ON DELETE SET NULL`). Liên kết sửa / gộp (`ON DELETE RESTRICT`) chỉ nối các điều khoản đã duyệt hay ngừng dùng, nên không chặn việc xóa này |
| Các bảng còn lại | Được | Theo khóa ngoại (`ON DELETE CASCADE`) | Bị xóa |

- Trigger `forbid_change()` (migration 0001) chặn UPDATE / DELETE / TRUNCATE. Đổi ý thì thêm quyết
  định mới, không sửa quyết định cũ.
- `purge_contract()` ([db/\_\_init\_\_.py](../backend/src/legal_agent/db/__init__.py)) bật cờ
  `SET LOCAL legal_agent.purge = 'on'` rồi xóa hợp đồng; khóa ngoại xóa theo mọi phiên bản, lần rà
  soát, đề xuất, quyết định. Cờ chỉ sống trong giao dịch đó. Xóa hợp đồng bằng câu `DELETE` thường
  (không bật cờ) sẽ bị chặn nếu hợp đồng đã có quyết định — không thể vô tình làm mất lịch sử.
- `audit_log` không có khóa ngoại tới hợp đồng (chỉ ghi `entity_type`, `entity_id`) nên còn lại sau
  khi xóa. Vì vậy **không được ghi nội dung hợp đồng** (trích dẫn, đoạn sửa, tên các bên) vào
  `audit_log.details` — chỉ ghi mã, số, hành động. Danh sách việc được ghi và cách xem: [audit.md](audit.md).

Nội dung hợp đồng nằm ở: `contract_versions.parsed`, `findings` (trích dẫn, đoạn sửa),
`decisions.edited_text`, `review_runs.digest` / `diagnostics`. Tất cả bị xóa cùng hợp đồng.
Điều khoản đã duyệt vào kho (`preferred_clauses.body`) là câu đã bỏ tên, mã số, email, điện thoại, nên
được giữ lại.

## Chạy trên máy

```powershell
docker compose up -d postgres        # PostgreSQL 18.7, chỉ mở cho 127.0.0.1:5432
cd backend
pip install -e ".[api,dev]"          # SQLModel, Alembic, psycopg
alembic upgrade head                 # tạo / cập nhật bảng
alembic check                        # model và migration có khớp nhau không
alembic downgrade -1                 # lùi một migration
```

Địa chỉ mặc định: `postgresql+psycopg://legal_agent:legal_agent_dev@127.0.0.1:5432/legal_agent`
(`LCA_DATABASE_URL`; mật khẩu này chỉ dùng trên máy). Dùng `127.0.0.1`, **không dùng `localhost`**:
trên Windows `localhost` thử IPv6 (`::1`) trước mà Docker chỉ mở cổng IPv4, nên kết nối bị treo.

Đổi bảng: sửa `models.py` → `alembic revision --autogenerate -m "mô tả" --rev-id 0004` → đọc lại file
sinh ra (autogenerate không biết trigger, không so ràng buộc CHECK, không đoán được đổi tên cột) →
`alembic upgrade head` → `alembic check`. Đổi CHECK thì viết migration tay như 0003; test
`test_check_constraints_match_models` so mọi CHECK trong cơ sở dữ liệu với `models.py`.

| Migration | Việc | Nội dung |
|---|---|---|
| 0001 | 2.1 | 8 bảng, trigger chỉ-thêm |
| 0002 | 2.2 | `user_sessions` |
| 0003 | 2.3 | Trạng thái đọc `dang_doc` |
| 0004 | 4.3 | `contract_versions.applied_changes` cho bản đã duyệt; CHECK: có khi và chỉ khi `origin = ap_dung` |
| 0005 | 5.2 | `decisions.carried_from_id`: quyết định giữ từ lần rà soát bản trước, trỏ về quyết định gốc (`ON DELETE CASCADE`: trigger chỉ-thêm chặn `SET NULL`) — [rereview.md](rereview.md) |
| 0006 | 5.3 | `findings.risk_kind` + CHECK theo 6 loại rủi ro của `taxonomy.yaml`; điền cho đề xuất cũ theo checklist 0.3 (bảng chép trong migration) — [illegal.md](illegal.md) |
| 0007 | 5.4 | `findings.method` nhận `can_cu`: văn bản hết hiệu lực ở phần "Căn cứ"; hạ cấp xóa các đề xuất đó — [legal-bases.md](legal-bases.md) |
| 0008 | 5.5 | `findings.method` nhận `ngoai_checklist`: rủi ro ngoài checklist có căn cứ luật; hạ cấp xóa các đề xuất đó — [open-issues.md](open-issues.md) |
| 0009 | 6.1 | Bảng `preferred_clauses`: kho điều khoản ưa dùng, khóa ngoại tới hợp đồng và quyết định `ON DELETE SET NULL`; hạ cấp xóa bảng — [preferred-clauses.md](preferred-clauses.md) |
| 0010 | 6.2 | Bảng `item_notes`: ghi chú áp dụng của checklist, index UNIQUE một phần (một bản đang dùng mỗi item); hạ cấp xóa bảng — [item-notes.md](item-notes.md) |
| 0011 | 6.4 | `contract_versions.origin` thêm `du_thao`; cột `draft` (JSONB), CHECK: có khi và chỉ khi `origin = du_thao`; hạ cấp đổi dự thảo thành bản `upload`, xóa cột — [drafting.md](drafting.md) |
| 0012 | 6.5 | `preferred_clauses.replaces_id` (UNIQUE) và `merged_into_id` (index): khóa ngoại tới chính bảng `ON DELETE RESTRICT`; CHECK khác chính nó, `merged_into_id` chỉ khi `ngung_dung`; hạ cấp xóa hai cột — [preferred-clauses.md](preferred-clauses.md) |
| 0013 | 7.3 | `review_runs.heartbeat_at` (NOT NULL, mặc định `now()`; các lần đã có lấy `started_at`); hạ cấp xóa cột — [review-api.md](review-api.md) |

Test: `pytest tests/test_db.py`. Mỗi lần chạy tạo một database tạm (`legal_agent_test_…`), chạy
migration, test rồi xóa. Không có PostgreSQL thì các test này bị bỏ qua và cuối kết quả pytest có
dòng cảnh báo đếm số test bị bỏ qua — để không tưởng "passed" là đã chạy đủ. Đặt `LCA_REQUIRE_DB=1`
để báo lỗi thay vì bỏ qua.

## Việc để sau

- ~~**Việc 2.4:** nếu máy Cloud Run tắt giữa chừng, lần rà soát kẹt ở `dang_chay` và chặn lần rà
  soát mới của phiên bản đó.~~ Đã làm: chuyển lần kẹt sang `loi`; từ việc 7.3 theo nhịp tim
  (`heartbeat_at`), không theo giờ bắt đầu — [review-api.md](review-api.md).
- **Việc 2.7:** chạy `alembic upgrade head` lên Cloud SQL trước khi deploy bản mới (image đã có thư
  mục `migrations`). Kết nối qua Unix socket:
  `postgresql+psycopg://USER:PASS@/DB?host=/cloudsql/PROJECT:REGION:INSTANCE`.
- **Sprint 4 (bảo mật):** tách hai tài khoản cơ sở dữ liệu — tài khoản chạy migration (sở hữu bảng)
  và tài khoản ứng dụng (không có quyền `UPDATE`/`DELETE` trên `audit_log`, không có quyền `TRUNCATE`,
  không tạo được bảng). Trigger hiện chặn lỗi của code; phân quyền chặn thêm cả người có tài khoản
  ứng dụng.
