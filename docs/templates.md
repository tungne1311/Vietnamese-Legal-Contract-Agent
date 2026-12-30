# Kho điều khoản mẫu của X trong Qdrant

Việc 2.6 (Sprint 2, 25/11/2026). Đề bài yêu cầu kho mẫu nằm trong Qdrant. Mã nguồn:
[retrieval/templates.py](../backend/src/legal_agent/retrieval/templates.py) (kho, tra cứu),
[review/service.py](../backend/src/legal_agent/review/service.py) (chọn nguồn theo cấu hình),
bước `propose` trong [review/agent.py](../backend/src/legal_agent/review/agent.py).

## Kho có gì

Collection `template_clauses`: mỗi Điều của 3 hợp đồng mẫu của X (`data/contracts/templates/`) là
một điểm — 56 Điều.

| Mẫu | Loại hợp đồng | X là | Số Điều |
|---|---|---|---|
| MAU-DV | dich_vu | Bên A | 21 |
| MAU-LD | lao_dong | Bên A | 16 |
| MAU-MB | mua_ban_hang_hoa | Bên A | 19 |

- Vector `dense`: embedding của "tên Điều + nội dung" (cùng mô hình, cùng cách nhúng với bộ xếp loại
  Điều — dùng lại vector đã lưu đệm, nạp kho không phải nhúng lại).
- Payload: mẫu, loại hợp đồng, X là Bên nào, số Điều, tên, loại điều khoản, nguyên văn, thứ tự.
- Index để lọc: `contract_type`, `clause_types`, `template_id`.

Nạp / nạp lại (sau khi sửa hợp đồng mẫu):

```powershell
docker compose up -d qdrant
cd backend
legal-agent index templates
```

## Bước đề xuất sửa dùng kho thế nào

Với mỗi rủi ro cần đoạn sửa, bước `propose` hỏi kho: **loại hợp đồng + loại điều khoản của item →
các Điều mẫu**. Điều mẫu được đưa vào câu hỏi cho LLM, sau khi đổi "Bên A" / "Bên B" của mẫu thành
cách gọi các bên của hợp đồng đang xét ("Điều khoản mẫu của X (đã đổi cách gọi các bên theo hợp đồng
này: X là "Bên B"): …" — việc 6.3, [style.md](style.md)), và được tính là nguồn hợp lệ cho con số trong đoạn sửa (con số không có trong hợp đồng, checklist,
điều luật hay Điều mẫu thì đoạn sửa bị loại).

Ví dụ: hợp đồng dịch vụ có rủi ro CH-05 (phạt vi phạm) → lọc `contract_type = dich_vu`,
`clause_types ∋ phat_vi_pham` → Điều "Phạt vi phạm" của MAU-DV.

**Nhiều Điều cùng khớp.** Chỉ gặp với loại "quyền và nghĩa vụ": mẫu lao động có Điều 9 (của người
lao động) và Điều 10 (của người sử dụng lao động); mẫu dịch vụ có Điều 7 (nhân sự) và Điều 8. Trước
đây luôn lấy Điều đầu tiên — rủi ro về nghĩa vụ của người sử dụng lao động lại nhận Điều 9. Giờ:

1. Máy chủ xếp hạng các Điều khớp theo độ gần với đoạn có rủi ro (mô hình nhúng chạy trên máy chủ,
   vector lấy từ Qdrant).
2. Đưa **cả hai Điều** cho LLM, Điều gần hơn đứng trước. Lý do: điểm của hai Điều thường quá sát để
   chỉ giữ một — đo với câu "Người lao động không được nghỉ phép năm và không được hưởng phụ cấp":
   Điều 9 được 0,252, Điều 10 được 0,285.

Các loại điều khoản khác chỉ có một Điều mẫu: như trước.

Ngoài Điều mẫu, bước `propose` còn đưa tối đa 2 điều khoản ưa dùng trưởng phòng đã duyệt (việc 6.1),
đứng trước Điều mẫu. Kho này nằm trong PostgreSQL, không ở Qdrant:
[preferred-clauses.md](preferred-clauses.md).

## Riêng tư

Qdrant chỉ được hỏi bằng **bộ lọc** (loại hợp đồng, loại điều khoản). Nội dung hợp đồng đang rà soát
— kể cả vector của nó — không bao giờ gửi tới Qdrant; việc xếp hạng làm trên máy chủ. Vì vậy khi
dùng Qdrant Cloud (việc 2.7), trên đó chỉ có dữ liệu giả định của X (hợp đồng mẫu) và văn bản luật
công khai.

## Khi Qdrant không có

| Tình huống | Kết quả |
|---|---|
| Máy chủ khởi động mà Qdrant không chạy / chưa nạp kho | `/health` báo `loi`, rà soát trả 503; đăng nhập, upload vẫn chạy. CLI báo lỗi kèm cách sửa |
| Qdrant lỗi giữa lúc rà soát | Bước đề xuất sửa vẫn chạy, chỉ thiếu điều khoản mẫu (log ghi cảnh báo) — không hỏng cả lần rà soát |
| Không muốn dùng Qdrant (chạy thử, chấm điểm offline) | `LCA_TEMPLATE_SOURCE=files`: đọc thẳng file mẫu, cho cùng kết quả |

## Địa chỉ Qdrant trên máy: 127.0.0.1, không phải localhost

Mặc định cũ `http://localhost:6333`: trên Windows "localhost" thử IPv6 trước, mỗi request tới Qdrant
chậm thêm ~2 giây. Đo: 10 lần tra điều khoản mẫu mất **20,5 giây** qua `localhost`, **0,19 giây** qua
`127.0.0.1`; dựng bộ công cụ rà soát 7 giây → 0,9 giây. Đã đổi mặc định sang `http://127.0.0.1:6333`
(lỗi này có từ Sprint 1, ảnh hưởng cả phần tìm căn cứ luật).

## Cấu hình

| Biến | Mặc định | |
|---|---|---|
| `LCA_TEMPLATE_SOURCE` | `qdrant` | `files`: không dùng Qdrant |
| `LCA_QDRANT_TEMPLATE_COLLECTION` | `template_clauses` | |
| `LCA_QDRANT_URL`, `LCA_QDRANT_API_KEY` | `http://127.0.0.1:6333` | Dùng chung với kho luật |
