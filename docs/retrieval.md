# Tìm căn cứ luật (RAG)

Agent cần trả lời câu hỏi kiểu: *"Điều khoản phạt 12% này có trái luật không? Căn cứ ở đâu?"*.
Phần này tìm ra **đúng Điều/khoản luật** để Agent trích dẫn nguyên văn.

```
chunks.jsonl ──► embedding (ý nghĩa) ──┐
             └─► BM25 (từ khóa)      ──┴─► Qdrant ──► tìm: ý nghĩa + từ khóa ──► trộn (RRF)
                                                       lọc: loại hợp đồng, mã văn bản
                                                                   │
                                     chunk nguyên văn + "khoản 1 Điều 301 Luật Thương mại" ◄┘
```

## Quyết định kỹ thuật

| Vấn đề | Chọn | Lý do |
|---|---|---|
| Mô hình embedding | `AITeamVN/Vietnamese_Embedding`, ghim commit `dea33aa` | Phát triển từ bge-m3 và huấn luyện thêm bằng tiếng Việt. Trên bộ đề tra cứu luật Zalo 2021, điểm MRR@10 là 0,818 so với 0,682 của bge-m3 gốc (số liệu tác giả tự công bố). Giấy phép Apache 2.0, vector 1.024 chiều, đọc tối đa 2.048 token (chunk dài nhất 2.375 ký tự, nằm gọn). |
| Chạy mô hình ở đâu | Trên máy (CPU) | Nội dung hợp đồng dùng để tìm kiếm không rời hệ thống, đúng ràng buộc bảo mật. Không tốn phí API. |
| Tìm từ khóa | BM25 tự viết ([keywords.py](../backend/src/legal_agent/retrieval/keywords.py)) | Mô hình trên không có đầu ra tìm từ khóa (sparse). Embedding dễ trượt các cụm cần khớp chính xác như "8%", "Điều 301", "59/2020/QH14". Từ khóa gồm âm tiết và cặp âm tiết liền nhau (thay cho bước tách từ tiếng Việt). Độ hiếm của từ (IDF) do Qdrant tự tính. |
| Kết hợp hai cách tìm | RRF (Reciprocal Rank Fusion) | Trộn theo **thứ hạng** nên không phải cân trọng số giữa hai loại điểm có thang đo khác nhau. |
| Lọc | `applies_to` (loại hợp đồng), `code` (văn bản), `kind` | Hợp đồng dịch vụ thì không lấy Nghị định 145 (lao động)… |
| Qdrant | Docker trên máy (v1.19.2) khi phát triển, Qdrant Cloud khi deploy | Code giống nhau, chỉ đổi `LCA_QDRANT_URL` và `LCA_QDRANT_API_KEY`. |
| Lưu đệm vector | `data/processed/legal/embeddings/<mô hình>.npz` | Nhúng cả kho trên CPU mất khoảng 23 phút. Nhờ có đệm: dừng giữa chừng không mất phần đã làm, nạp lại Qdrant (vd chuyển sang Cloud) mất vài giây, sửa chunk nào thì chỉ nhúng lại chunk đó. |

## Chạy Qdrant bằng Docker (Windows)

1. Mở **Docker Desktop** (menu Start → Docker Desktop) và đợi tới khi góc dưới báo *Engine running*.
   Nếu gõ lệnh `docker` mà gặp lỗi `dockerDesktopLinuxEngine … cannot find the file`, nghĩa là
   Docker Desktop chưa chạy.
2. Mở PowerShell **ở thư mục gốc repo** (nơi có `docker-compose.yml`) rồi chạy:
   ```powershell
   cd "E:\Vietnamese Legal Contract Agent"
   docker compose up -d qdrant
   docker compose ps          # cột STATUS phải là "Up ..."
   ```
3. Mở trình duyệt vào <http://localhost:6333/dashboard>. Thấy giao diện Qdrant là được.
4. Nạp dữ liệu và thử tìm kiếm (trong `backend/`, đã kích hoạt `.venv`):
   ```powershell
   cd backend
   .venv\Scripts\Activate.ps1
   legal-agent index build
   legal-agent index eval
   legal-agent index search "phạt vi phạm hợp đồng tối đa bao nhiêu phần trăm" --contract-type dich_vu
   ```

Các lệnh Docker hay dùng (chạy ở thư mục gốc repo):

| Lệnh | Tác dụng |
|---|---|
| `docker compose stop qdrant` / `docker compose start qdrant` | Tắt / bật lại, **giữ** dữ liệu |
| `docker compose logs -f qdrant` | Xem log khi có lỗi |
| `docker compose down -v` | Xóa container **và dữ liệu** (nạp lại bằng `legal-agent index build`, chỉ mất vài giây vì vector đã được lưu đệm) |

Ghi chú bảo mật: cổng chỉ mở cho `127.0.0.1` (Qdrant chạy local không có mật khẩu). Dữ liệu lưu
trong volume của Docker chứ không ở thư mục Windows, vì Qdrant cần hệ thống file kiểu Linux.

## Chuyển sang Qdrant Cloud (khi deploy)

1. Tạo cluster trên <https://cloud.qdrant.io>, lấy URL và API key.
2. Ghi vào `backend/.env` (file này **không** được commit):
   ```
   LCA_QDRANT_URL=https://<cluster-id>.<region>.cloud.qdrant.io:6333
   LCA_QDRANT_API_KEY=...
   ```
3. Chạy `legal-agent index build`. Vector đã lưu đệm nên không phải chạy mô hình lại.

Lưu ý: kho luật là văn bản công khai nên đưa lên Cloud không sao. **Hợp đồng của X thì không
được đưa vào Qdrant Cloud** nếu chưa có quyết định bảo mật cho cả hệ thống (xem *Giới hạn*).

## Đánh giá

`legal-agent index eval` dùng checklist làm bộ đề. Mỗi item có căn cứ luật là một câu hỏi:
câu hỏi là `question`, đáp án là các chunk chứa căn cứ trong `legal_basis`. Mỗi câu hỏi được lọc
theo loại hợp đồng của item, giống cách Agent sẽ tìm khi chạy thật.

- **recall@k**: tính theo căn cứ, là bao nhiêu % căn cứ nằm trong k kết quả đầu.
- **hit@k**: tính theo câu hỏi, là bao nhiêu % câu hỏi có ít nhất một căn cứ trong k kết quả đầu.
- **MRR**: trung bình của 1/hạng của căn cứ đầu tiên tìm thấy. 1,0 nghĩa là căn cứ luôn đứng đầu.

### Kết quả ngày 21/10/2026: 73 câu hỏi, 155 căn cứ, có lọc theo loại hợp đồng

| Cách tìm | recall@1 | recall@5 | recall@10 | hit@1 | hit@5 | hit@10 | MRR |
|---|---|---|---|---|---|---|---|
| dense (theo ý nghĩa) | 34,2% | 61,3% | 74,2% | 61,6% | 83,6% | 90,4% | 0,715 |
| keywords (BM25) | 30,3% | 61,9% | 71,0% | 56,2% | 82,2% | 84,9% | 0,670 |
| **hybrid** (mặc định) | **35,5%** | **63,9%** | **77,4%** | **65,8%** | **86,3%** | **90,4%** | **0,750** |

Đo bằng `legal-agent index eval` trên Qdrant v1.19.2 chạy Docker (chi tiết:
`data/processed/legal/retrieval_eval.json`). Qdrant chạy trong bộ nhớ cho kết quả gần như trùng
(hybrid MRR 0,743; chênh do thứ tự giữa các chunk bằng điểm). Bỏ lọc theo loại hợp đồng thì kết quả
gần như không đổi (hybrid: hit@5 86,3%).

Thời gian trên CPU (Ryzen AI 7 350): nhúng cả kho 2.292 chunk mất **23 phút 24 giây** (chỉ làm một
lần, sau đó dùng lại vector đã lưu đệm); nạp mô hình 8,5 giây; nhúng một câu hỏi khoảng 0,1 giây.

Nhận xét:

- **Hybrid tốt nhất** ở hầu hết chỉ số nên được dùng làm mặc định. Tìm theo ý và tìm theo từ khóa
  bù cho nhau.
- **recall thấp hơn hit nhiều** vì một câu hỏi thường có 2–3 căn cứ nằm ở các Điều khác nhau (vd
  CH-02 cần cả BLDS Điều 142, 143 và LDN Điều 12), còn top 5 thường chỉ chứa được 1–2 căn cứ trong số đó.
  Với các item trong checklist, Agent đã có sẵn căn cứ. Tìm kiếm quan trọng nhất với các rủi ro
  **ngoài** checklist, và khi đó chỉ cần tìm ra ít nhất một căn cứ đúng (hit).
- **10/73 câu hỏi (14%) không có căn cứ nào trong top 5**: CH-02, CH-07, CH-09, CH-11, CH-18, CH-26,
  CH-34, DV-01, LD-09, LD-31. Nguyên nhân chính là **khác cách diễn đạt**: câu hỏi checklist mô tả
  rủi ro trong hợp đồng ("đối tác được đơn phương tăng giá"), còn luật viết thành quy tắc chung
  ("sửa đổi hợp đồng", BLDS Điều 421).

### Đo lại bằng hợp đồng thử (22/10/2026)

Bộ đề thứ hai (`legal-agent index eval --source contracts`) dùng **điều khoản trong 32 hợp đồng thử**
([docs/contracts.md](contracts.md)): 108 rủi ro nằm trong một Điều và có căn cứ luật, tổng cộng 238 căn
cứ. Mình thử 3 cách đặt câu hỏi, đều dùng hybrid và lọc theo loại hợp đồng (Qdrant chạy trong bộ nhớ):

| Câu hỏi đưa vào tìm kiếm | hit@1 | hit@5 | hit@10 | recall@10 | MRR |
|---|---|---|---|---|---|
| A. Nguyên văn cả Điều | 24,1% | 58,3% | 71,3% | 47,5% | 0,373 |
| B. Tên Điều + câu chứa rủi ro | 45,4% | 72,2% | 79,6% | 61,3% | 0,566 |
| C. Câu chứa rủi ro + câu hỏi checklist | **75,0%** | **87,0%** | **91,7%** | **79,0%** | **0,806** |

**Kết luận cho thiết kế Agent:**

- **Không tìm bằng nguyên cả Điều.** Một Điều có nhiều khoản, rủi ro thường chỉ nằm ở một câu, nên
  phần còn lại làm loãng câu hỏi. Đọc hợp đồng thì nên tách tới mức **khoản**.
- **Câu hỏi phải được đặt theo góc nhìn pháp lý.** Câu hợp đồng "Bên B được điều chỉnh giá khi tỷ giá
  biến động" cần đi kèm vấn đề cần kiểm tra ("đối tác có được đơn phương tăng giá không?"), khi đó mới tìm
  ra BLDS Điều 421. Ở bước Review, Agent đã biết loại điều khoản, nên lấy được các câu hỏi checklist
  ứng viên (cách C). Với rủi ro ngoài checklist, để LLM tự viết câu hỏi pháp lý trước khi tìm.
- Cách C hơi lạc quan vì dùng đúng câu hỏi của item đáp án; khi chạy thật Agent phải tự chọn item.
- Một số trường hợp trượt là do Nghị định hướng dẫn cùng chủ đề (vd NĐ 145 về thời giờ làm việc) đứng
  trên điều luật gốc của BLLĐ. Bước xếp hạng lại (reranker) có thể giúp ở đây.

Hướng cải thiện (chọn theo số đo, không làm theo cảm tính):

1. Thêm bước xếp hạng lại (reranker) cho khoảng 20–30 ứng viên đầu.
2. Để LLM viết lại điều khoản hợp đồng thành câu hỏi bằng ngôn ngữ luật trước khi tìm.
3. Bổ sung bộ đề từ hợp đồng mẫu có gắn nhãn, để đo đúng tình huống chạy thật.

### Câu hỏi pháp lý do LLM viết (30/12/2026, việc 5.5)

Hướng 2 đã làm cho bước tìm rủi ro ngoài checklist ([open-issues.md](open-issues.md)). Lệnh
`index eval --source contracts` có thêm `--query` (cách đặt câu hỏi), `--split` (tune / holdout) và
`--memory` (dựng kho trong bộ nhớ, không cần Qdrant chạy riêng). Hai cách mới:

| Câu hỏi đưa vào tìm kiếm | hit@1 | hit@5 | hit@10 | recall@10 | MRR |
|---|---|---|---|---|---|
| D. Câu hỏi pháp lý LLM viết cho câu chứa rủi ro | 50,9% | **78,7%** | 84,3% | 66,8% | 0,622 |
| E. Như D, thêm câu chứa rủi ro | 56,5% | 77,8% | 85,2% | 69,8% | 0,656 |

Cả 108 rủi ro; A/B/C đo lại trong bộ nhớ ra đúng bảng trên. D đứng giữa B (72,2%) và C (87,0%) mà
không cần biết item đáp án. Trên phần tune, lấy 8 kết quả thì D có căn cứ đúng ở 87,0% rủi ro, bằng
C ở top 5. Vì vậy bước đối chiếu đọc 8 điều luật thay cho việc thêm **reranker**: LLM đọc cả 8 điều
và tự chọn căn cứ, còn reranker thêm một mô hình khoảng 2,3 GB, không lọt vào 4 GiB RAM của Cloud
Run. Số theo tune / holdout và lý do chọn: [open-issues.md](open-issues.md#số-đo).

## Giới hạn và việc tiếp theo

- **Bộ đề còn gần đúng.** Khi chạy thật, Agent tìm bằng *nội dung điều khoản hợp đồng*, không
  phải câu hỏi checklist. Cần bổ sung bộ đề từ hợp đồng mẫu có gắn nhãn (bước D/E).
- **Chưa có bước xếp hạng lại (reranker).** Cùng nhóm tác giả có `AITeamVN/Vietnamese_Reranker`
  (MRR@10 0,867 trên bộ đề Zalo). Số đo 30/12 (việc 5.5) cho thấy chưa cần: LLM ở bước đối chiếu đọc
  8 kết quả đầu, và 8 kết quả đầu đã chứa căn cứ đúng ở 87% rủi ro của phần tune.
- **Deploy:** mô hình cần khoảng 2,3 GB RAM khi chạy, nên backend chạy trên Cloud Run 4 GiB (quyết
  định 23/11/2026, xem `docs/sprint-plan.md`); gói miễn phí của Render (512 MB) không đủ.
  Kho luật được nhúng sẵn trên máy, lúc chạy chỉ cần nhúng câu hỏi, nhưng vẫn phải nạp mô hình.
- **Bảo mật cả chuỗi:** embedding chạy trên máy mới giữ kín được một khâu. Nếu LLM ở bước
  Review/Propose gọi qua API thì nội dung hợp đồng vẫn bị gửi đi. Cần quyết định ở bước làm Agent:
  LLM chạy trên máy, hoặc nhà cung cấp cam kết không lưu dữ liệu (zero data retention).
