# Trình – duyệt hợp đồng (việc 4.1, 4.2)

Chuyên viên quyết định từng đề xuất ([decisions.md](decisions.md)) rồi **trình** trưởng phòng; trưởng
phòng **duyệt** hoặc **trả lại kèm nhận xét** (PRD FR-33, FR-02). Mã: `backend/src/legal_agent/review/approvals.py`
(quy tắc), `api/approvals.py` (API), `frontend/src/lib/approvals.ts` và màn rà soát (giao diện).

## Trạng thái hợp đồng

```
dang_ra_soat ──trình──▶ da_trinh ──duyệt──▶ da_duyet
                          │  ▲
   trả lại (có nhận xét)  ▼  │ trình lại
                         tra_lai
```

| Trạng thái | Nhãn trên giao diện | Chuyên viên quyết định / rà soát lại | Ai làm bước tiếp |
|---|---|---|---|
| `dang_ra_soat` | Chưa trình | Được | Chuyên viên phụ trách: trình |
| `da_trinh` | Đã trình | **Khóa** | Trưởng phòng: duyệt hoặc trả lại |
| `tra_lai` | Trả lại | Được | Chuyên viên phụ trách: sửa rồi trình lại |
| `da_duyet` | Đã duyệt | **Khóa** | — (4.3: tạo phiên bản mới, xuất `.docx`) |

## API

| Endpoint | Ai | Việc |
|---|---|---|
| `POST /contracts/{id}/approvals` `{action, comment?}` | Xem bảng dưới | Chuyển trạng thái; trả `{status, approval}` |
| `GET /contracts/{id}/approvals` | Ai xem được hợp đồng | Các lần trình / duyệt / trả lại, cũ trước, kèm người làm, phiên bản, nhận xét |
| `GET /contracts?status=da_trinh` | Trưởng phòng (thấy mọi hợp đồng) | Hàng chờ. Mỗi hợp đồng có `last_approval` (lần trình / duyệt / trả lại gần nhất: ai, lúc nào, ghi chú) và `latest_review.decision_counts` (số đề xuất theo quyết định hiện hành) — một câu truy vấn cho cả danh sách |

| `action` | Ai | Trạng thái trước → sau | Điều kiện |
|---|---|---|---|
| `trinh` | Chuyên viên **phụ trách** (người tải lên) | `dang_ra_soat` / `tra_lai` → `da_trinh` | Phiên bản mới nhất đã rà soát xong, không có lần rà soát đang chạy, **mọi** đề xuất của lần rà soát xong gần nhất (kể cả "cần xem xét") đã có quyết định. `comment`: ghi chú cho trưởng phòng, không bắt buộc |
| `duyet` | Trưởng phòng | `da_trinh` → `da_duyet` | `comment` không bắt buộc |
| `tra_lai` | Trưởng phòng | `da_trinh` → `tra_lai` | **Bắt buộc** `comment` (khoảng trắng không tính) |

| Lỗi | Mã |
|---|---|
| Chuyên viên duyệt / trả lại (kể cả hợp đồng của mình), trưởng phòng trình thay chuyên viên | 403 |
| Chuyên viên khác (không thấy hợp đồng) | 404 |
| Sai trạng thái (vd duyệt khi chưa trình, bấm trình hai lần), còn đề xuất chưa quyết định, chưa rà soát, đang rà soát | 409, câu báo nói rõ lý do, vd "Còn 2 đề xuất chưa quyết định — …" |
| Trả lại không có nhận xét, `action` lạ, nhận xét quá 4.000 ký tự | 422 |

Trưởng phòng tự tải hợp đồng lên thì cũng là người phụ trách hợp đồng đó, nên trình được.

## Đảm bảo

- **Một giao dịch:** mỗi lần chuyển = một dòng `approvals` (bảng **chỉ thêm**, trigger chặn sửa /
  xóa) + đổi `contracts.status` + một dòng `audit_log` (`trinh` / `duyet` / `tra_lai`: mã phê duyệt,
  phiên bản, trạng thái trước / sau, lần rà soát khi trình). Nhận xét có thể nhắc nội dung hợp đồng nên
  chỉ nằm ở bảng `approvals`, không vào nhật ký.
- **Không chen ngang:** trình / duyệt, ghi quyết định và bắt đầu rà soát đều khóa dòng hợp đồng
  (`SELECT … FOR UPDATE`) trong lúc kiểm tra. Vì vậy không thể trình đúng lúc một quyết định đang ghi,
  không thể bắt đầu rà soát lại ngay sau khi vừa trình, hai trưởng phòng bấm cùng lúc thì một người
  nhận 409. Có test giữ khóa ở một phiên và kiểm tra phiên kia phải chờ.
- **Khóa khi đã trình / đã duyệt:** ghi quyết định → 409 "… — không đổi quyết định được"; bắt đầu rà
  soát → 409 "… — không rà soát lại được" (kiểm tra cả ở API lẫn lúc tạo lần rà soát).

## Giao diện (màn rà soát `/contracts/{id}`)

- Cạnh tiêu đề: nhãn trạng thái (Chưa trình / Đã trình / Đã duyệt / Trả lại), cùng nhãn với cột trạng
  thái ở danh sách.
- Chuyên viên phụ trách: nút **"Trình trưởng phòng"** cạnh "Rà soát lại" (nút này thành nút phụ khi đã
  có kết quả). Chưa quyết định hết thì nút tắt và có dòng "Còn N đề xuất chưa quyết định." Bấm thì mở hộp
  xác nhận, có ô ghi chú cho trưởng phòng (không bắt buộc).
- Đã trình: khung "… đã trình trưởng phòng lúc …" kèm ghi chú; nút quyết định và rà soát lại biến mất.
- Bị trả lại: khung màu vàng "… trả lại lúc …" kèm **nhận xét** của trưởng phòng; quyết định mở lại, nút
  thành **"Trình lại trưởng phòng"**.
- Đã duyệt: khung "… đã duyệt lúc …".
- "Lịch sử trình duyệt (N)" mở ra xem mọi lần trình / duyệt / trả lại kèm ghi chú.
- Lọc đề xuất theo quyết định hiện hành (Tất cả / Chưa quyết định / Chấp nhận / Đã sửa / Từ chối, kèm
  số lượng) — hiện khi có từ hai loại trở lên. Trưởng phòng xem riêng phần bị từ chối / đã sửa; chuyên
  viên tìm phần còn chưa quyết định.

## Màn hình của trưởng phòng (việc 4.2)

- **Hàng chờ** ở đầu trang `/contracts`: "Chờ duyệt (N)", trình sớm nhất lên trước. Mỗi dòng: tên hợp
  đồng (cả dòng bấm được), ai trình lúc nào, số rủi ro, chuyên viên đã quyết định ra sao ("chấp nhận 5,
  sửa rồi chấp nhận 1, từ chối 2"), ghi chú khi trình. Không có gì thì "Không có hợp đồng nào chờ
  duyệt." Bên dưới vẫn là bảng mọi hợp đồng.
- **Màn rà soát** khi hợp đồng đang chờ: khung trạng thái nhắc "xem các quyết định … rồi duyệt hoặc trả
  lại"; mỗi đề xuất hiện quyết định của chuyên viên kèm lý do / câu đã sửa (việc 3.4); bộ lọc ở trên.
- Nút **Duyệt** (hộp xác nhận, nhận xét không bắt buộc) và **Trả lại** (nút xác nhận tắt cho tới khi có
  nhận xét). Xong thì trang tải lại: nhãn "Đã duyệt" / "Trả lại", hai nút biến mất, hợp đồng rời hàng
  chờ.

## Kiểm tra

- `backend/tests/test_approvals.py` — 10 test: trình rồi duyệt (khóa quyết định và rà soát lại, hàng
  chờ `?status=da_trinh`, lịch sử, nhật ký không chép ghi chú); trả lại bắt buộc nhận xét rồi trình
  lại; chưa quyết định hết / rà soát lại / đang rà soát thì chưa trình được; không có đề xuất nào thì
  trình được; phiên bản mới chưa rà soát; ai được làm gì (403 / 404 / 409); yêu cầu sai (422 / 401);
  `start_run` từ chối hợp đồng đã trình; khóa dòng hợp đồng; danh sách có `last_approval` và
  `decision_counts` (đổi quyết định chỉ tính quyết định hiện hành).
- `frontend/src/lib/approvals.test.ts`, `review.test.ts` — điều kiện trình, lần chuyển hiện hành, thứ tự
  hàng chờ, câu tóm tắt quyết định, bộ lọc.
- `frontend/e2e/main-flow.spec.ts` — trình kèm ghi chú → trưởng phòng thấy trong hàng chờ, lọc "Từ chối",
  trả lại (nút xác nhận tắt khi chưa có nhận xét) → chuyên viên thấy nhận xét, đổi quyết định, trình lại
  → trưởng phòng duyệt từ hàng chờ, hàng chờ trống, danh sách "Đã duyệt".
