# Bộ nhớ tổ chức

Việc 6.5 (Sprint 6, 30/12/2026): giao diện quản lý bộ nhớ và soạn dự thảo. Các việc 6.1–6.4 dạy cho
công cụ những gì phòng pháp chế của X biết: câu chữ nên dùng, lý do hay bị từ chối, cách X viết hợp
đồng, mẫu để soạn. Trước việc 6.5 mỗi thứ nằm một chỗ. Trang "Bộ nhớ tổ chức" (`/memory`) gom lại: bộ
nhớ có gì, dùng ở bước nào, ai sửa được, sửa ở đâu.

Mã nguồn:

- Trang [/memory](../frontend/src/app/(app)/memory/page.tsx); số đếm trong
  [lib/memory.ts](../frontend/src/lib/memory.ts).
- Thanh con [memory-nav.tsx](../frontend/src/components/memory-nav.tsx) trên ba trang của mục.
- [api/style.py](../backend/src/legal_agent/api/style.py): `GET /style`, quy ước văn phong để đọc.

## Bộ nhớ có gì

| Phần | Dùng ở đâu | Ai sửa | Sửa ở đâu | Tài liệu |
|---|---|---|---|---|
| Kho điều khoản ưa dùng | Bước đề xuất sửa lấy tối đa 2 điều khoản đúng loại hợp đồng + loại điều khoản; soạn dự thảo thêm được vào mẫu | Chuyên viên đề nghị, trưởng phòng duyệt, sửa, gộp, ngừng dùng | Trang "Kho điều khoản" (`/preferred-clauses`) | [preferred-clauses.md](preferred-clauses.md) |
| Ghi chú áp dụng của checklist | Đi kèm câu hỏi của đúng item đó ở mỗi lần rà soát | Trưởng phòng | Trang "Ghi chú checklist" (`/checklist-notes`, chỉ trưởng phòng) | [item-notes.md](item-notes.md) |
| Quy ước văn phong của X | Đoạn sửa của hợp đồng không có quy ước riêng; dự thảo | Người quản trị (lưu cùng mã nguồn) | `data/knowledge/style.yaml`; trang này chỉ đọc | [style.md](style.md) |
| Mẫu và phiếu soạn dự thảo | Trang "Soạn dự thảo" | Người quản trị (lưu cùng mã nguồn) | `data/knowledge/drafting.yaml`, hợp đồng mẫu; trang này chỉ đọc | [drafting.md](drafting.md) |

Hai phần đầu nằm trong PostgreSQL, do người dùng quản lý qua giao diện, có nhật ký. Hai phần sau là
tri thức đi cùng mã nguồn: `legal-agent knowledge validate` kiểm chúng với 3 hợp đồng mẫu của X mỗi
lần cập nhật, nên không sửa trên giao diện. Sửa trên giao diện mà không chạy được bộ kiểm đó thì quy
ước có thể lệch khỏi chính các mẫu.

Mọi lần rà soát và soạn dự thảo đọc bộ nhớ lúc bắt đầu. Thay đổi có hiệu lực từ lần sau, không làm
đổi lần đang chạy.

## Trang "Bộ nhớ tổ chức"

Mục "Bộ nhớ" trên thanh điều hướng chính, của cả hai vai trò. Mục này thay hai mục cũ "Kho điều khoản"
và "Ghi chú checklist". Ba trang của mục có chung một thanh con: "Tổng quan · Kho điều khoản · Ghi chú
checklist" (chuyên viên không có mục cuối). Mục "Bộ nhớ" sáng lên ở cả ba trang.

| Khối | Nội dung |
|---|---|
| Kho điều khoản ưa dùng | Số điều khoản đang dùng, chia theo loại hợp đồng. Liên kết "N đề nghị chờ bạn duyệt" (trưởng phòng) hoặc "N đề nghị của bạn đang chờ trưởng phòng duyệt" (chuyên viên); "N cặp điều khoản gần giống nhau — xem và gộp" (trưởng phòng); số đã ngừng dùng |
| Ghi chú áp dụng của checklist | Các ghi chú đang dùng: item, loại điều khoản, câu ghi chú, ai viết, ngày. Chuyên viên cũng đọc được: ghi chú đổi cách Agent hỏi ở mọi hợp đồng, người làm nên biết. Nút "Quản lý ghi chú" chỉ trưởng phòng có |
| Quy ước văn phong của X | Cách đánh số khoản ("9.1."), điểm ("(a)"), ô trống ("[●]"); bảng theo loại hợp đồng: mẫu, X gọi là gì, bên kia gọi là gì, nhãn các bên, đơn vị tiền. Ai rà soát quy ước, ngày nào, việc còn chờ |
| Mẫu và phiếu soạn dự thảo | Mỗi loại hợp đồng: mẫu, số thông tin trên phiếu (bao nhiêu bắt buộc), số ô trống `[●]` trong mẫu, vai trò của X. Nút "Soạn dự thảo" |

Trang chỉ đọc qua các API có sẵn (`/preferred-clauses`, `/item-notes?active=true`, `/style`,
`/drafts/forms`, và `/preferred-clauses/similar` cho trưởng phòng), gọi song song. Không thêm quyền
mới: chuyên viên vẫn chỉ thấy điều khoản đang dùng / ngừng dùng và đề nghị của chính mình.

## Quản lý kho điều khoản

Phần lớn của việc 6.5. Đây là những gì việc 6.1 đã hẹn: tìm, sửa điều khoản đã duyệt, gộp điều khoản
gần giống. Câu chữ không bao giờ sửa tại chỗ: sửa thì thêm bản sửa, gộp thì điều khoản bỏ ngừng dùng,
cả hai để lại liên kết. Chi tiết ở
[preferred-clauses.md](preferred-clauses.md#quản-lý-kho-việc-65).

## Quản lý dự thảo

- Danh sách hợp đồng có nhãn "Dự thảo từ mẫu MAU-DV" cho hợp đồng soạn từ mẫu.
- "Soạn tiếp từ phiếu" trên trang hợp đồng: mở lại phiếu của dự thảo, điền nốt, ghép thành phiên bản
  mới ([drafting.md](drafting.md#soạn-tiếp-việc-65)).

## API mới

| Endpoint | Ai | Trả về |
|---|---|---|
| `GET /style` | Mọi người | Quy ước văn phong của X: đánh số, điểm, ô trống, người và ngày rà soát, việc còn chờ; theo loại hợp đồng: tên, mẫu, cách gọi X / bên kia, nhãn, đơn vị tiền. Chưa có quy ước: 404 |
| `GET /clause-types` | Mọi người | Loại điều khoản của checklist và loại hợp đồng có nó, để chọn khi sửa một điều khoản trong kho |
| `GET /preferred-clauses?q=`, `GET /preferred-clauses/similar`, `POST /preferred-clauses/{id}/revise`, `POST /preferred-clauses/{id}/merge` | | [preferred-clauses.md](preferred-clauses.md#api) |
| `POST /drafts` với `contract_id` | | [drafting.md](drafting.md#api) |

## Test

- Backend: [test_library_manage.py](../backend/tests/test_library_manage.py) (8 test: sửa, gộp, tìm,
  loại điều khoản, quy ước văn phong), 1 test soạn tiếp trong
  [test_drafts_api.py](../backend/tests/test_drafts_api.py), 2 dòng sai mới trong
  [test_db.py](../backend/tests/test_db.py).
- Giao diện: [memory.test.ts](../frontend/src/lib/memory.test.ts) (2 test: đếm kho, tóm tắt phiếu),
  thêm 3 test trong [library.test.ts](../frontend/src/lib/library.test.ts), 2 trong
  [drafts.test.ts](../frontend/src/lib/drafts.test.ts), [roles.test.ts](../frontend/src/lib/auth/roles.test.ts)
  viết lại cho thanh điều hướng mới, 1 trong [format.test.ts](../frontend/src/lib/format.test.ts).
- Đầu-cuối ([main-flow.spec.ts](../frontend/e2e/main-flow.spec.ts)): các luồng cũ đi qua mục "Bộ nhớ";
  thêm "soạn tiếp dự thảo" và "bộ nhớ tổ chức: gộp, tìm không dấu, sửa thành bản sửa".

## Giới hạn

- Quy ước văn phong và phiếu soạn dự thảo không sửa được trên giao diện (lý do ở trên).
- Trang tổng quan đọc toàn bộ kho để đếm. Kho lên hàng nghìn điều khoản thì cần API đếm riêng.
- Chưa có lịch sử thay đổi của quy ước văn phong trên giao diện: lịch sử nằm trong git.
