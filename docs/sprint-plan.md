# Kế hoạch sprint — Legal Contract Agent

Lập ngày 14/11/2026, dựa trên commit `61ac81f` (22/10/2026). Số liệu "đã đo" lấy từ các file trong
`docs/`; mọi con số ở phần sprint là **mục tiêu đề xuất**, chỉnh lại sau khi có số đo đầu tiên.

> **Cập nhật 01/12/2026 — Sprint 1 và Sprint 2 đã xong.** Backend chạy trọn luồng trên Google Cloud:
> đăng nhập → upload → rà soát (tiến độ từng bước) → Chấp nhận / Từ chối. Mục 1–2 dưới đây là ảnh
> chụp ngày 14/11, giữ nguyên để đối chiếu; tiến độ từng việc ở mục 6.
>
> | Yêu cầu đề tài | 14/11 | 01/12 |
> |---|---|---|
> | Đăng nhập 2 vai trò | Chưa có | ✅ API, phân quyền ở server (giao diện: Sprint 3) |
> | Upload hợp đồng | Một phần | ✅ API, Cloud Storage, bản scan cần đồng ý trước khi OCR |
> | Quét rủi ro, mức độ, phương án sửa | 22/88 item | ✅ 88/88 item, trích dẫn nguyên văn, đoạn sửa riêng |
> | Chấp nhận / Từ chối | Chưa có | ✅ API, lịch sử chỉ thêm (trình – duyệt: Sprint 4) |
> | Tự nhận loại hợp đồng, lập kế hoạch | Gần xong | ✅ Bước plan trong đồ thị LangGraph |
> | Trích dẫn nguyên văn, chunking + tóm tắt | Một phần | ✅ |
> | Bảo mật | Một phần | Phần lớn: ẩn danh hóa, phân quyền, secret, chặn đăng nhập sai. Còn: giới hạn tần suất chung, xóa dữ liệu theo yêu cầu (Sprint 4) |
> | Stack | Qdrant, OCR | ✅ LangGraph, FastAPI, PostgreSQL, Qdrant (kho luật + kho mẫu), OCR, Google Cloud. Còn: Next.js, diff, Vercel (Sprint 3) |
> | Bộ nhớ tổ chức, soạn dự thảo, so sánh phiên bản | Chưa có | Sprint 5–6 |

## 1. Tóm tắt

- **Nền dữ liệu và các tầng không cần LLM đã chắc**: kho luật, checklist 88 item, tìm căn cứ luật,
  đọc hợp đồng (docx/PDF/scan), 32 hợp đồng thử có nhãn, rà soát kiểu "thiếu". 139 test đều pass.
- **Phần sản phẩm mà đề tài chấm thì chưa có**: chưa có LLM, LangGraph, API, cơ sở dữ liệu, đăng
  nhập, giao diện, Accept/Reject, deploy. Cả 4 tính năng MVP đều chưa chạy được từ đầu đến cuối.
- Mới rà soát được 22/88 item checklist. 66 item còn lại (16 kiểu `rule`, 50 kiểu `llm`) là phần
  khó và rủi ro nhất, nên làm **trước tiên**.
- Kế hoạch: 7 sprint, mỗi sprint 1 tuần, từ 16/11/2026. **MVP deploy được vào 13/12/2026** (hết
  Sprint 4); tính năng nâng cao ở Sprint 5–6; Sprint 7 để đánh giá, sửa lỗi, báo cáo, demo.
- Repo không có commit nào từ 22/10 (23 ngày). Nếu hạn nộp gần hơn 03/01/2027, xem mục 7 để cắt.

## 2. Tiến độ hiện tại

### Đã xong (đã đo)

| Phần | Kết quả | Tài liệu |
|---|---|---|
| Tri thức | 33 loại điều khoản; 88 item checklist đã chốt (73 có căn cứ luật đã đối chiếu, 15 chính sách giả định) | `data/README.md`, `data/knowledge/checklist.yaml` |
| Kho văn bản luật | 10/11 văn bản có toàn văn và tình trạng hiệu lực (thiếu TT10/2020); 2.292 chunk chia theo Điều → khoản → điểm | `docs/data-sources.md` |
| Tìm căn cứ luật | Qdrant, hybrid (embedding chạy trên máy + BM25, trộn RRF): hit@5 86,3%, MRR 0,750 trên 73 câu hỏi checklist | `docs/retrieval.md` |
| Bộ hợp đồng | 3 mẫu của X + 32 hợp đồng thử: 197 rủi ro cài sẵn, 37 bẫy, phủ 88/88 item | `docs/contracts.md` |
| Đọc hợp đồng | docx 100%; PDF 100% Điều đúng nguyên văn; scan (Document AI) 96,9% | `docs/contract-reader.md` |
| Rà soát không LLM | Plan 100%; loại điều khoản đúng 98,1% số Điều; rủi ro "thiếu" 48/48, báo nhầm 1 | `docs/review.md` |

Các tài liệu trên đã tự ghi giới hạn: bộ thử do chính dự án sinh ra, từ khóa được chỉnh trên đúng bộ
này, nên con số có phần lạc quan.

### Đối chiếu với yêu cầu đề tài

| Yêu cầu | Trạng thái | Còn thiếu |
|---|---|---|
| **MVP** Đăng nhập 2 vai trò | Chưa có | Toàn bộ |
| **MVP** Upload hợp đồng | Một phần | Bộ đọc đã có (CLI); chưa có API, lưu trữ, giao diện |
| **MVP** Quét, liệt kê rủi ro, mức độ, phương án sửa | Một phần | 22/88 item; `Finding` chưa có trích dẫn nguyên văn, mức độ, đoạn sửa đề xuất |
| **MVP** Accept / Reject từng đề xuất | Chưa có | Toàn bộ |
| **Nâng cao** Tự nhận diện loại hợp đồng, lập kế hoạch | Gần xong | Đã có bằng luật cứng (`review/profile.py`); chưa đặt vào LangGraph |
| **Nâng cao** Bộ nhớ tổ chức | Chưa có | Toàn bộ |
| **Nâng cao** Soạn dự thảo từ prompt | Chưa có | Có 3 hợp đồng mẫu làm nền |
| **Nâng cao** So sánh phiên bản, cảnh báo trái luật | Chưa có | Có sẵn 25 item `trai_luat` và tình trạng hiệu lực của văn bản |
| **Ràng buộc** HITL | Chưa có | Quy trình duyệt, nhật ký quyết định |
| **Ràng buộc** Trích dẫn nguyên văn | Một phần | Trích luật theo mã đã có (`citations.py`); chưa kiểm tra trích dẫn từ hợp đồng do LLM đưa ra |
| **Ràng buộc** Chunking + tóm tắt | Một phần | Luật đã chunk; hợp đồng đã tách Điều/khoản/điểm; chưa có tóm tắt, chưa đo token |
| **Ràng buộc** Bảo mật | Một phần | Embedding và docx/PDF chạy trên máy; bản scan gửi lên Google; chưa quyết định về LLM; chưa có phân quyền, mã hóa |
| **Stack** LangGraph, FastAPI, PostgreSQL, Next.js, diff, Vercel/Render | Chưa có | Toàn bộ |
| **Stack** Qdrant, OCR | Có | Qdrant mới chứa luật, chưa chứa kho mẫu |

## 3. Giả định của kế hoạch

Mình chưa biết ba điều sau, nên đã tự chọn. Sai điều nào thì báo để mình chỉnh lại kế hoạch.

1. **Hạn nộp**: giả định đầu tháng 1/2027. Kế hoạch có đường cắt nếu hạn sớm hơn (mục 7).
2. **Nhân sự**: giả định 1 người làm toàn thời gian. Nếu có 2 người, xem cách chia ở mục 6.
3. **Dữ liệu**: toàn bộ hợp đồng thử là giả định, nên gửi cho LLM qua API trong lúc phát triển
   không làm lộ dữ liệu thật.

## 4. Quyết định cần chốt trong tuần đầu

| # | Vấn đề | Đề xuất | Lý do |
|---|---|---|---|
| 1 | LLM và ràng buộc "mật tuyệt đối" | Claude qua API, có lớp **ẩn danh hóa** (tên các bên, mã số thuế, số tài khoản, CCCD, số tiền nếu cần) trước khi gửi và khôi phục khi nhận về; không ghi nội dung hợp đồng vào log; gọi LLM qua một lớp trung gian để đổi nhà cung cấp được | Ẩn danh hóa chỉ **giảm** rủi ro, nội dung điều khoản vẫn rời hệ thống. Báo cáo phải ghi rõ: dùng thật cần thỏa thuận không lưu dữ liệu với nhà cung cấp hoặc mô hình chạy nội bộ |
| 2 | Mô hình | Đề bài ghi Claude 3.5 "hoặc tương đương"; dùng thế hệ hiện tại: `claude-sonnet-5-5` cho Review/Propose, `claude-haiku-5-5` cho trích giá trị và tóm tắt. So với `claude-opus-5-5` trên bộ thử rồi mới chốt | Chọn theo số đo chất lượng và chi phí, không chọn theo cảm tính |
| 3 | Cách gọi LLM | LangGraph điều phối; trong mỗi node gọi thẳng SDK `anthropic` với structured output (schema Pydantic) và prompt caching cho phần cố định (hướng dẫn + checklist) | Các mô hình mới từ chối `temperature` và ép `tool_choice`; gọi trực tiếp thì kiểm soát được tham số và cache |
| 4 | HITL đặt ở đâu | Ở tầng ứng dụng: trạng thái của từng đề xuất lưu trong PostgreSQL, không dùng `interrupt` của LangGraph | Người duyệt quyết định sau nhiều giờ, qua 2 vai trò; cần nhật ký kiểm toán được |
| 5 | Rà soát chạy thế nào | Chạy trong request và đẩy tiến độ từng bước về trình duyệt (Server-Sent Events); lưu kết quả vào cơ sở dữ liệu *(đổi 23/11/2026)* | Một lần rà soát ~70 giây (trên Cloud Run 1 vCPU: 150 giây). Không chạy job ngầm tách khỏi request. *Bổ sung 01/12/2026:* Cloud Run đặt CPU luôn được cấp, vì mô hình nạp ở luồng nền và lần rà soát bị ngắt kết nối vẫn chạy nốt — xem `docs/deploy.md` |
| 6 | Deploy backend | **Google Cloud**: Cloud Run + Cloud SQL + Cloud Storage; thử ngay đầu Sprint 2 *(chốt 23/11/2026, thay Render)* | Mô hình embedding cần ~2,3 GB RAM: Cloud Run cấp đủ RAM và tự tắt khi không dùng. Dữ liệu ở cùng nơi với Document AI đang dùng |
| 7 | Track-changes | Diff theo từ trên từng khoản, hiển thị đỏ/xanh trên web; xuất `.docx` bản đã áp dụng thay đổi | Tracked-changes thật của Word tốn công, để làm thêm nếu còn thời gian |
| 8 | Phiên đăng nhập | Token ngẫu nhiên lưu ở server (bảng `user_sessions`, chỉ giữ mã băm), không dùng JWT; giao diện gọi API qua `/api/*` của chính nó (cùng tên miền) *(chốt 24/11/2026; 08/12: chuyển tiếp bằng Route Handler thay cho rewrites)* | Đăng xuất / khóa tài khoản có hiệu lực ngay, không phải giữ khóa ký. Cùng tên miền thì cookie `SameSite=Lax` hoạt động, không thành cookie bên thứ ba. Chi tiết: `docs/auth.md` |
| 9 | Deploy giao diện | **Cloud Run** cùng project với API (`legal-agent-web`), thay cho Vercel *(chốt 08/12/2026)* | Một nền tảng, một nơi quản lý secret, quyền và ngân sách (trừ vào credit Google Cloud). Giao diện đứng giữa trình duyệt và API: báo IP thật của người dùng cho API bằng mã bí mật dùng chung (`docs/auth.md`). Chi tiết: `docs/deploy.md` |

## 5. Kiến trúc đích

```
Next.js (Cloud Run) ► FastAPI (Cloud Run) ──► Cloud SQL (PostgreSQL): người dùng, hợp đồng,
  đăng nhập            xác thực, phân quyền      phiên bản, lần rà soát, đề xuất, quyết định, nhật ký
  upload               tiến độ rà soát (SSE)  ─► Cloud Storage: file hợp đồng gốc
                                              ─► Secret Manager · Document AI (bản scan)
  track-changes          │
  Accept / Reject        ▼
                    LangGraph
                    Plan ─► Tóm tắt ─► Review ─► Kiểm chứng ─► Diff ─► Propose
                    (đã có)  (mới)    thiếu: đã có  trích dẫn    so với   đoạn sửa
                                      rule, llm: mới  nguyên văn  mẫu của X  đề xuất
                                         │
                       Qdrant: luật (đã có) · điều khoản mẫu · bộ nhớ tổ chức
```

Ba nguyên tắc giữ suốt dự án:

- **LLM không viết lại luật.** Nó chỉ chọn mã căn cứ (`LTM2005#D301`); nguyên văn lấy từ kho bằng
  `citations.py`.
- **Trích dẫn từ hợp đồng phải khớp nguyên văn.** Đề xuất nào có đoạn trích không tìm thấy trong
  Điều tương ứng thì bị loại, không hiển thị.
- **Không có bản ghi Accept thì không có thay đổi.** Kiểm tra ở phía server và có test riêng.

## 6. Các sprint

Nếu có 2 người: **A** làm AI và backend (Sprint 1, 2, phần backend của 5, 6); **B** bắt đầu frontend
ngay từ tuần 1 với API giả theo OpenAPI (kéo Sprint 3 lên chạy song song), sau đó nhận Sprint 4.
Khi đó MVP có thể xong sớm khoảng 1–2 tuần.

### Sprint 1 (16–22/11): Agent rà soát có LLM, chạy trên CLI

**Mục tiêu:** rà soát đủ 88/88 item, có số đo chất lượng và chi phí. Đây là phần rủi ro nhất và là
lõi của điểm số, nên làm trước mọi thứ về web.

| # | Việc | Ghi chú |
|---|---|---|
| 1.1 | Chốt quyết định 1–3 ở mục 4, ghi vào `docs/` | Nửa ngày |
| 1.2 | **Chia bộ thử trước khi viết prompt**: khoảng 20 hợp đồng để chỉnh, 10–12 hợp đồng để dành, chia đều theo loại và kịch bản | Tránh lặp lại việc chỉnh trên chính bộ chấm |
| 1.3 | Lớp gọi LLM: structured output, prompt caching, thử lại khi lỗi, ghi token và chi phí từng lần gọi; có LLM giả để test vẫn chạy không cần mạng | |
| 1.4 | Ẩn danh hóa trước khi gửi, khôi phục khi nhận | Bộ đọc đã tách sẵn thông tin các bên |
| 1.5 | Tóm tắt hợp đồng: các bên, đối tượng, giá trị, thời hạn, định nghĩa. Đưa vào mọi lần kiểm tra điều khoản | Đây là phần "chunking kết hợp tóm tắt" của đề bài |
| 1.6 | Item kiểu `rule` (16 item, 19 giá trị cần trích): LLM trích giá trị kèm đơn vị, Python so ngưỡng. Không rõ đơn vị hoặc nhóm thì trả "cần xem xét" | So sánh bằng code, không để LLM tự so |
| 1.7 | Item kiểu `llm` (50 item): mỗi Điều chỉ hỏi các item thuộc loại điều khoản của nó | Kết quả: trích dẫn nguyên văn, giải thích, mức độ |
| 1.8 | Kiểm chứng: trích dẫn phải có trong Điều; căn cứ luật lấy nguyên văn từ kho | |
| 1.9 | Propose: đoạn sửa đề xuất, dựa trên `fix` của checklist và điều khoản cùng loại trong mẫu của X; lời văn mang tính tư vấn | |
| 1.10 | Ghép thành đồ thị LangGraph | |
| 1.11 | `legal-agent review eval --agent`: precision, recall theo kiểu item và mức độ; số bẫy bị dính; chi phí và thời gian mỗi hợp đồng | Chạy bằng Batch API để giảm nửa chi phí |

**Tiến độ (14/11/2026):**

| Việc | Trạng thái |
|---|---|
| 1.1 Quyết định | ✅ Chốt `claude-haiku-5-5` (18/11/2026), effort `medium`, ẩn danh hóa bật |
| 1.2 Chia bộ thử | ✅ `data/contracts/splits.yaml`: 11 holdout / 21 tune + 3 mẫu |
| 1.3 Lớp gọi LLM | ✅ `llm/client.py`: structured output, cache, đo chi phí, LLM giả cho test |
| 1.4 Ẩn danh hóa | ✅ `llm/redact.py` |
| 1.5 Tóm tắt | ✅ theo nhóm Điều ≤ 24.000 ký tự, chỉ giữ dữ kiện có trích dẫn đúng |
| 1.6 Item `rule` | ✅ `review/rules.py` |
| 1.7 Item `llm` | ✅ `review/agent.py` |
| 1.8 Kiểm chứng trích dẫn | ✅ |
| 1.9 Propose | ✅ Nút `propose` (23/11): đoạn sửa "trước → sau" theo câu chữ hợp đồng, dựa trên mẫu của X; code kiểm nguyên văn và con số |
| 1.10 LangGraph | ✅ `review/graph.py` (23/11): Đọc → Plan → Chuẩn bị → Tóm tắt → Chọn câu hỏi → Hỏi → Kiểm chứng → (Hỏi lại → Kiểm chứng) → Hoàn tất |
| 1.11 Lệnh chấm | ✅ `review eval --llm`, `review eval-real`; đã đo lần đầu trên 11 hợp đồng thử và 4 hợp đồng thật (`docs/review.md`) |

**Xong khi:** có bảng số đo trên cả bộ chỉnh và bộ để dành trong `docs/review.md`.
**Mục tiêu đề xuất (bộ để dành):** tìm ra ≥ 85% rủi ro mức cao; dính ≤ 20% số bẫy; 100% đề xuất có
trích dẫn khớp nguyên văn; chi phí ≤ 0,30 USD mỗi hợp đồng.

**Kết quả (23/11/2026, Haiku 5.5, bộ để dành):** tìm đúng 69/75 rủi ro (92%), mức cao 15/19 (79% —
**chưa đạt** 85%); 88,5% số lần báo là đúng; dính 0/9 bẫy; ~0,021 USD mỗi hợp đồng. 11 hợp đồng thật:
33/65 (51%), chủ yếu vì bước Plan không nhận ra loại 2 hợp đồng kinh tế. Chi tiết: `docs/review.md`.
Việc còn lại chuyển sang sau: Plan cho "HỢP ĐỒNG KINH TẾ" / vận chuyển; rủi ro mức cao kiểu so ngưỡng
(NB-06, LD-12, LD-24) hay bị sót; đo lặp nhiều lần để biết mức dao động. *15/12/2026:* đã sửa Plan —
hợp đồng thật đúng loại và vai trò X 11/11, đúng cả 3 phần 10/11 (còn R-MB-02 dân sự / thương mại);
bộ thử không đổi; rủi ro tìm đúng trên hợp đồng thật 33/65 → 49/65 (50,8% → 75,4%), tỷ lệ lần báo
là đúng 58,9% → 70,0%. *22/12:* thêm quy tắc đơn vị không nhằm mục đích sinh lợi (Điều 1.3 LTM) →
Plan hợp đồng thật 11/11; đo lại R-MB-02 bằng LLM: cả bộ thật 50/65 (76,9%). *23/12:* sửa phần so
ngưỡng sau khi chẩn đoán không cần LLM trên 7 lần chấm bộ để chỉnh: MB-04 tính theo mốc khiếu nại,
nhiều mức cho cùng đại lượng thì lấy mức xấu nhất, nhóm phải có câu nguyên văn chứng minh, ghi lệch
tên đại lượng thì hỏi lại, lưu mọi giá trị đã trích. Đo một lần trên bộ để chỉnh: kiểu `rule` 23/23
(trước 18–21), mức cao 37/38, tổng 119/122, nhưng báo nhầm của item `rule` tăng 1–2 → 13 vì LLM không
chọn nhóm cả khi dữ kiện có sẵn. Đã nới lời dặn (chức danh, tên công việc, nơi làm việc là căn
cứ hợp lệ), thêm quy tắc MB-04 khi hợp đồng ghi cả hai mốc, và "Lưu ý" chọn nhóm cho LD-24;
**chưa đo lại**. Chi tiết: `docs/review.md`.

### Sprint 2 (23–29/11): API, cơ sở dữ liệu, đăng nhập, triển khai trên Google Cloud

*Thiết kế lại ngày 23/11/2026: triển khai backend trên Google Cloud thay cho Render (quyết định 6).*

**Mục tiêu:** làm được cả luồng bằng API trên Cloud Run: đăng nhập → upload → rà soát (thấy tiến độ
từng bước) → xem đề xuất kèm đoạn sửa → Chấp nhận / Từ chối.

**Hạ tầng** (project `legal-contract-agent`, vùng Singapore `asia-southeast1`):

| Thành phần | Dịch vụ | Cấu hình |
|---|---|---|
| Backend FastAPI | Cloud Run | 1 vCPU, 4 GiB RAM, CPU luôn được cấp, tối thiểu 0 / tối đa 1 instance, timeout 15 phút; mô hình embedding và dữ liệu rà soát đóng sẵn trong image |
| PostgreSQL | Cloud SQL | `db-f1-micro` (gói nhỏ nhất), PostgreSQL bản mới nhất |
| File hợp đồng gốc | Cloud Storage | Bucket riêng tư, không công khai |
| Khóa bí mật | Secret Manager | Khóa Anthropic, mật khẩu cơ sở dữ liệu (phiên đăng nhập lưu ở server nên không cần khóa ký — quyết định 8) |
| Image | Artifact Registry | |
| Đọc bản scan | Document AI | Đã có (vùng `us`) |
| Luật + điều khoản mẫu | Qdrant Cloud (gói miễn phí) | Chỉ dữ liệu công khai và giả định |

Cloud Run chạy bằng một service account riêng, chỉ có quyền tối thiểu: đọc/ghi bucket, kết nối Cloud
SQL, đọc secret, gọi Document AI. **Hợp đồng thật (`data/private/`) không bao giờ đưa lên cloud.**

| # | Việc | Ghi chú |
|---|---|---|
| 2.0 | **Thử triển khai trước (ngày đầu)**: FastAPI tối giản có `/health`, nạp mô hình embedding khi khởi động; Dockerfile đóng sẵn mô hình; đẩy lên Cloud Run. Đo RAM đỉnh, thời gian khởi động nguội, kích thước image | Rủi ro lớn nhất, nên làm trước. Từ số đo chốt cấu hình (4 GiB đủ chưa, có cần tăng) |
| 2.1 | Cơ sở dữ liệu: bảng người dùng, hợp đồng, phiên bản hợp đồng, lần rà soát, đề xuất (kèm đoạn sửa trước → sau), quyết định, nhật ký. Migration bằng Alembic; PostgreSQL chạy trên máy bằng `docker-compose` | Skill `postgresql-table-design`. Bảng phiên bản thiết kế sẵn để Sprint 5 không phải sửa |
| 2.2 | Đăng nhập 2 vai trò (chuyên viên, trưởng phòng): mật khẩu băm argon2; phiên đăng nhập ngắn hạn trong cookie httpOnly (Swagger dùng header Bearer); kiểm quyền ở server cho mọi endpoint; giới hạn số lần đăng nhập sai | Lệnh CLI tạo 2 tài khoản mẫu |
| 2.3 | Upload: chỉ nhận `.docx` / `.pdf`, giới hạn dung lượng; lưu file gốc vào Cloud Storage (trên máy: thư mục cục bộ); đọc thành cấu trúc, lưu vào cơ sở dữ liệu. **Bản scan:** API trả về "cần đồng ý gửi Google Document AI", chỉ gửi khi người dùng xác nhận | |
| 2.4 | Rà soát: endpoint chạy đồ thị LangGraph và **đẩy tiến độ từng bước về trình duyệt (Server-Sent Events) ngay trong request đó**; lưu kết quả (đề xuất, chi phí, lỗi) vào cơ sở dữ liệu; endpoint xem lại kết quả | Thay cho "job nền": Cloud Run chỉ cấp CPU khi đang xử lý request, việc chạy ngầm sau khi đã trả lời sẽ bị bóp CPU. Một lần rà soát ~70 giây, trong timeout 15 phút |
| 2.5 | Chấp nhận / Từ chối (kèm lý do) / Sửa rồi chấp nhận; nhật ký chỉ thêm, không sửa; trưởng phòng xem được các quyết định | |
| 2.6 | Nạp điều khoản của 3 hợp đồng mẫu vào Qdrant (`template_clauses`); bước đề xuất sửa lấy điều khoản mẫu từ Qdrant | Đề bài yêu cầu kho mẫu nằm trong Qdrant |
| 2.7 | Triển khai đầy đủ: Cloud SQL, bucket, Secret Manager, service account quyền tối thiểu, Qdrant Cloud; biến môi trường; cảnh báo ngân sách | Skill `cloud-run-basics`, `cloud-sql-basics` |
| 2.8 | Sinh kiểu TypeScript / client từ OpenAPI bằng công cụ (vd `openapi-typescript` hoặc `@hey-api/openapi-ts`) | Cho Sprint 3 |

**Thứ tự:** 2.0 (23–24/11) → 2.1, 2.2, 2.3 (24–26/11) → 2.4, 2.5 (26–27/11) → 2.6, 2.7 (28/11) → 2.8 và
chạy thử trọn luồng (29/11). Nếu còn thời gian: sửa bước Plan cho "HỢP ĐỒNG KINH TẾ" và hợp đồng vận
chuyển (dời từ Sprint 1).

**Xong khi:** chạy trọn luồng qua Swagger trên địa chỉ Cloud Run; có số đo RAM và thời gian khởi
động nguội.

**Tiến độ:**

| Việc | Trạng thái |
|---|---|
| 2.0 Thử triển khai | ✅ 23/11: `legal-agent-api` chạy trên Cloud Run, không công khai. Nạp mô hình 30 giây, RAM đỉnh ~2,0 GB (4 GiB đủ), image 2,4 GB, lần gọi nguội ~44 giây (gần hết là nạp mô hình). Chi tiết: `docs/deploy.md` |
| 2.1 Cơ sở dữ liệu | ✅ 23/11: 8 bảng (người dùng, hợp đồng, phiên bản, lần rà soát, đề xuất, quyết định, trình/duyệt, nhật ký), migration Alembic 0001, PostgreSQL 18.7 trên máy. Quyết định, trình/duyệt, nhật ký chỉ được thêm (trigger); xóa hợp đồng theo yêu cầu vẫn giữ nhật ký. Chi tiết: `docs/database.md` |
| 2.2 Đăng nhập | ✅ 24/11: argon2id; phiên lưu ở server (cookie httpOnly cho trình duyệt, Bearer cho Swagger), hết hạn sau 30 phút không thao tác / 8 giờ; sai 5 lần khóa 15 phút; 401/403 kiểm ở server, test gọi mọi endpoint không kèm phiên phải nhận 401; CLI `legal-agent users` (2 tài khoản mẫu). Chi tiết: `docs/auth.md` |
| 2.3 Upload | ✅ 25/11: `POST /contracts` nhận `.docx` / `.pdf` ≤ 20 MB, kiểm tra cả nội dung file (không tin đuôi); file gốc lưu dưới tên do máy chủ sinh (trên máy: `data/private/uploads`, cloud: Cloud Storage); đọc ngay trên máy chủ. Bản scan chờ đồng ý, ghi nhận đồng ý trước khi gửi Document AI, bấm hai lần chỉ gửi một lần (migration 0003). Chuyên viên chỉ thấy hợp đồng của mình. Chi tiết: `docs/upload.md` |
| 2.4 Rà soát | ✅ 25/11: `POST …/reviews` chạy đồ thị LangGraph, đẩy tiến độ từng bước bằng SSE (ping mỗi 15 giây khi bước chạy lâu); trình duyệt ngắt giữa chừng thì vẫn chạy nốt và lưu; mỗi lần một client LLM riêng; tối đa 2 lần cùng lúc; lần kẹt quá 15 phút tự thành lỗi. Mô hình nạp ở luồng nền: đăng nhập không phải chờ. Đo thật (HD-DV-01, Haiku): 87 giây, 32 lần gọi, 0,029 USD, 9 rủi ro + 1 cần xem xét, 6 có đoạn sửa. Chi tiết: `docs/review-api.md` |
| 2.5 Quyết định | ✅ 25/11: `POST /findings/{id}/decisions` Chấp nhận / Từ chối (bắt buộc lý do) / Sửa rồi chấp nhận (bắt buộc câu sửa); đổi ý là thêm dòng mới, bảng chỉ-thêm có trigger chặn sửa/xóa; bấm hai lần không ghi hai dòng. Chỉ người phụ trách được quyết định (trưởng phòng gọi API → 403), chỉ trên lần rà soát mới nhất, khóa khi hợp đồng đã trình/duyệt. Trưởng phòng xem mọi quyết định kèm lý do (`GET /contracts/{id}/decisions`). Chi tiết: `docs/decisions.md` |
| 2.6 Điều khoản mẫu trong Qdrant | ✅ 25/11: `legal-agent index templates` nạp 56 Điều của 3 hợp đồng mẫu vào collection `template_clauses`; bước đề xuất sửa lọc theo loại hợp đồng + loại điều khoản. Khi hai Điều cùng khớp ("quyền và nghĩa vụ" của từng bên) xếp hạng theo ý nghĩa ngay trên máy chủ và đưa cả hai cho LLM — nội dung hợp đồng không gửi tới Qdrant. Sửa kèm: địa chỉ Qdrant mặc định đổi sang 127.0.0.1 (localhost chậm ~2 giây mỗi request trên Windows). Chi tiết: `docs/templates.md` |
| 2.7 Triển khai đầy đủ | ✅ 01/12: chạy trọn luồng trên Cloud Run (công khai): Cloud SQL PostgreSQL 18 `db-f1-micro`, bucket riêng tư, 3 secret, service account quyền tối thiểu, Qdrant Cloud (56 Điều mẫu), job migration, cảnh báo ngân sách. Image đóng đủ dữ liệu rà soát (test canh không cho hợp đồng thật, khóa lọt vào); chặn đăng nhập sai theo IP (đã kiểm không qua mặt được bằng tiêu đề giả). Đo: rà soát 150 giây trên 1 vCPU, RAM đỉnh 2,24 GB, máy bật sẵn sàng sau 52 giây (đổi sang CPU luôn được cấp; trước đó 296 giây). Chi tiết: `docs/deploy.md` |
| 2.8 Kiểu TypeScript | ✅ 30/11: `legal-agent openapi` xuất `backend/openapi.json` (commit; test đỏ nếu quên xuất lại); `frontend/` sinh `schema.d.ts` bằng `openapi-typescript`, gọi API bằng `openapi-fetch`, đọc luồng rà soát bằng `streamReview`. Backend sửa để OpenAPI mô tả đúng: tên thao tác gọn, trạng thái là tập giá trị cố định, sự kiện SSE là model phân biệt bằng `type` (định dạng SSE đổi theo). Chi tiết: `docs/frontend.md` |

### Sprint 3 (30/11–06/12): Giao diện MVP

**Mục tiêu:** chuyên viên pháp chế làm được việc trên web.

| # | Việc | Ghi chú |
|---|---|---|
| 3.1 | Khung Next.js, trang đăng nhập, chặn trang theo vai trò | Skill `shadcn`, `vercel-react-best-practices`, `frontend-design`. Mỗi màn hình xong thì rà bằng `web-design-guidelines` (truy cập bằng bàn phím, form, focus) |
| 3.2 | Danh sách hợp đồng kèm trạng thái; upload có tiến độ | |
| 3.3 | Màn hình rà soát: bên trái là hợp đồng theo từng Điều, bên phải là danh sách đề xuất xếp theo mức độ. Bấm vào đề xuất thì cuộn tới và tô đoạn trích | Mỗi đề xuất hiện nguyên văn căn cứ luật và nhãn "tư vấn, không phải ý kiến pháp lý" |
| 3.4 | Track-changes: chữ bị xóa màu đỏ gạch ngang, chữ thêm màu xanh; nút Accept, Reject, Sửa | Thư viện `diff` hoặc `diff-match-patch` |
| 3.5 | Rủi ro kiểu "thiếu": hiện như một đề xuất chèn thêm điều khoản | |
| 3.6 | Kết quả "cần xem xét" hiện riêng, không lẫn với rủi ro đã kết luận | |
| 3.7 | Test đầu-cuối cho luồng chính (Playwright) | |

**Xong khi:** demo được trên máy với một hợp đồng thử, từ upload đến Accept.

**Tiến độ:** bắt đầu và xong 08/12/2026 — chậm khoảng một tuần so với lịch vì việc 2.7 làm trong tuần 30/11. Đạt "xong khi": demo được trên máy và trên Cloud Run, từ upload đến Accept; luồng này có test đầu-cuối (3.7).

| Việc | Trạng thái |
|---|---|
| 3.1 Khung Next.js, đăng nhập | ✅ 08/12: Next.js 16.5 (App Router) + shadcn/ui (Base UI) trong `frontend/`; `/api/*` chuyển tới backend bằng rewrites (cookie cùng tên miền). Trang đăng nhập gửi thẳng từ trình duyệt (đếm sai theo IP thật); proxy chặn nhanh khi chưa có cookie, trang hỏi backend `/auth/me` để biết phiên còn hiệu lực và vai trò; chuyên viên mở trang tài khoản thì thấy "không có quyền" (backend vẫn trả 403). Chống chuyển hướng ra ngoài qua `?next=`. Đã thử trên máy với backend thật bằng `curl` và Chrome (sáng/tối, máy tính/điện thoại). Chi tiết: `docs/frontend.md` |
| 3.2 Danh sách hợp đồng, upload | ✅ 08/12: kéo thả / chọn file, kiểm tra loại và dung lượng ngay trên trình duyệt, thanh tiến độ (XMLHttpRequest) rồi "đang đọc hợp đồng", hủy được; bản scan mở hộp đồng ý OCR với lời báo của backend. Bảng: người phụ trách (trưởng phòng), lần rà soát gần nhất (rủi ro, cần xem xét, đã quyết định), quy trình, ngày cập nhật; tự tải lại khi còn việc đang chạy. Backend: `GET /contracts` thêm `owner_name`, `latest_review`. Đã thử trên máy bằng Chrome (máy tính, máy tính bảng, điện thoại, sáng / tối). Chi tiết: `docs/frontend.md` |
| 3.3 Màn rà soát | ✅ 08/12: `/contracts/{id}`: toàn văn theo từng Điều bên trái, đề xuất bên phải (rủi ro trước, mức độ cao trước; "cần xem xét" thành nhóm riêng — phần chính của 3.6). "Xem Điều …" cuộn tới và tô đúng đoạn trích (CSS Custom Highlight API). Mỗi đề xuất có nguyên văn căn cứ luật (backend thêm `citations`, `question`, `clause_type_label` vào `GET /reviews/{id}`) và nhãn "tư vấn, không phải ý kiến pháp lý". Nút Rà soát / Rà soát lại với tiến độ SSE từng bước. Đo trên máy: rà soát HD-DV-02 qua giao diện 86 giây, 0,026 USD. Chi tiết: `docs/frontend.md` |
| 3.4 Track-changes, quyết định | ✅ 08/12: đoạn sửa so theo từng từ (thư viện `diff`): chữ xóa đỏ gạch ngang, chữ thêm xanh; câu viết lại nhiều được gộp thành cụm, viết lại cả câu thì cũ / mới thành hai đoạn. Chấp nhận / Từ chối (bắt buộc lý do) / Sửa (ô soạn có sẵn đoạn sửa) ngay trên thẻ, chỉ chuyên viên phụ trách trên lần rà soát mới nhất; đầu trang đếm "đã quyết định x/y"; trưởng phòng xem quyết định kèm lý do. Đã thử trên máy: bấm lại cùng quyết định không ghi trùng. Chi tiết: `docs/frontend.md` |
| 3.5 Rủi ro "thiếu" thành đề xuất chèn | ✅ 08/12: điều khoản đề xuất chèn hiện ngay trong toàn văn (khối xanh viền đứt) theo số Điều mà đoạn chèn tự đánh, nút "Xem vị trí chèn"; quyết định phản ánh trong toàn văn (từ chối thì mờ, sửa thì hiện câu đã sửa); chỗ trống "[…]" được nhắc điền; rủi ro thiếu không có đoạn chèn vẫn là đề xuất chèn với hướng sửa của checklist, "Sửa" để tự soạn. Thử trên máy với HD-DV-08 (4 điều khoản thiếu). Chi tiết: `docs/frontend.md` |
| 3.6 "Cần xem xét" hiện riêng | ✅ 08/12 (cùng màn rà soát, việc 3.3): nhóm "Cần xem xét" tách khỏi "Rủi ro", có lời giải thích "Agent chưa đủ chắc để kết luận"; đầu trang đếm riêng hai loại |
| 3.7 Test đầu-cuối | ✅ 08/12: Playwright 1.65.1, 4 test cho luồng chính (đăng nhập, tải lên, rà soát, xem đề xuất, tô đoạn trích, khối chèn, chấp nhận / từ chối, phân quyền trưởng phòng, đăng xuất). Chạy trên giao diện bản production và API thật với LLM giả (`backend/tests/e2e_server.py`, database tạm): không tốn tiền, kết quả ổn định, ~20 giây. Chi tiết: `docs/frontend.md` |
| Triển khai giao diện | ✅ 08/12: service Cloud Run `legal-agent-web` (thay Vercel, quyết định 9). `/api/*` chuyển tiếp bằng Route Handler (thay rewrites: rewrites cắt request im lặng quá 30 giây và không báo được IP thật). Giao diện gửi IP người dùng cho API kèm mã bí mật dùng chung, API chỉ tin khi mã khớp. Đo qua giao diện: upload 0,6 giây, rà soát 164 giây (tiến độ từng bước, ping mỗi 15 giây), chuyên viên chấp nhận 201, trưởng phòng quyết định thay 403; chặn IP: 20 lần sai → 429, gọi thẳng API từ cùng máy cũng 429, IP / mã tự điền không lách được. Chi tiết: `docs/deploy.md` |

### Sprint 4 (07–13/12): Quy trình duyệt, bảo mật, phát hành MVP

**Mục tiêu:** đủ 4 tính năng MVP và 4 ràng buộc của đề bài, chạy trên Google Cloud (giao diện và API, quyết định 9).

| # | Việc | Ghi chú |
|---|---|---|
| 4.1 | Trạng thái hợp đồng: đang rà soát → đã trình → đã duyệt / trả lại | ✅ 09/12: `POST/GET /contracts/{id}/approvals`; chỉ người phụ trách trình, chỉ trưởng phòng duyệt / trả lại (bắt buộc nhận xét), kể cả gọi thẳng API; trình khi mọi đề xuất đã có quyết định; đã trình / đã duyệt thì khóa quyết định và rà soát lại; khóa dòng hợp đồng để không chen ngang. Giao diện: nhãn trạng thái, nút trình, nhận xét khi bị trả lại, lịch sử. Chi tiết: `docs/approvals.md` |
| 4.2 | Màn hình trưởng phòng: hàng chờ, xem các quyết định của chuyên viên, duyệt hoặc trả lại kèm nhận xét | ✅ 09/12: hàng chờ "Chờ duyệt" đầu trang danh sách (ai trình, lúc nào, chuyên viên quyết định ra sao, ghi chú; trình sớm nhất lên trước); nút Duyệt / Trả lại (bắt buộc nhận xét) trên màn rà soát; lọc đề xuất theo quyết định (từ chối, đã sửa, chưa quyết định…). API danh sách thêm `last_approval` và `decision_counts`. Test đầu-cuối đi hết trình → trả lại → trình lại → duyệt. Chi tiết: `docs/approvals.md` |
| 4.3 | Áp dụng các thay đổi đã Accept thành phiên bản mới; xuất `.docx` | ✅ 09/12: trưởng phòng duyệt thì cùng giao dịch sinh phiên bản mới (`origin = ap_dung`) chỉ từ quyết định hiện hành: chấp nhận → đoạn sửa đề xuất, sửa → câu luật sư sửa, từ chối / chưa quyết định → giữ nguyên. Thay câu tìm nguyên văn trong đúng Điều; chèn điều khoản giữ số các Điều sau ("Điều 18a"). Không chắc thì không đoán: trùng chỗ, câu gốc xuất hiện nhiều lần / không còn → giữ câu gốc, ghi lý do để sửa tay (`applied_changes`, migration 0004). File Word đọc lại đúng cấu trúc (35 hợp đồng thử + 14 hợp đồng thật). Không ghi được file thì chưa duyệt. Test: không có Accept thì nội dung không đổi. Giao diện: khung "Bản đã duyệt" + nút tải file Word. Chi tiết: `docs/approvals.md` |
| 4.4 | Nhật ký: ai, lúc nào, quyết định gì; chỉ thêm, không sửa | ✅ 09/12: xem nhật ký qua API chỉ có `GET` (`/contracts/{id}/audit` cho ai thấy hợp đồng, `/audit` chỉ trưởng phòng; lọc theo nhóm, người làm, hợp đồng; phân trang theo mã dòng). Mỗi dòng có câu tiếng Việt do backend viết từ mã và số đã ghi ("Chấp nhận đề xuất CH-12 (Phạt vi phạm)"), không có nội dung hợp đồng; còn lại sau khi hợp đồng bị xóa. Ghi thêm: rà soát kẹt quá 15 phút (người làm: hệ thống), bên do người dùng chỉ định. Chặn sửa / xóa ở ba lớp: trigger, API (405), giao diện. Giao diện: "Nhật ký hợp đồng" trên màn rà soát, mục "Nhật ký" của trưởng phòng. Chi tiết: `docs/audit.md` |
| 4.5 | Bảo mật: mã hóa file lưu trữ, không ghi nội dung hợp đồng vào log, giới hạn tần suất, CORS, quản lý khóa bí mật, xóa dữ liệu theo yêu cầu | ✅ 09/12: `docs/security.md` nêu dữ liệu nào rời hệ thống, đi đâu (Anthropic: đoạn đã ẩn danh; Document AI: bản scan khi đồng ý; Qdrant: chỉ bộ lọc). File và database mã hóa khi lưu (khóa Google quản lý, không CMEK — ghi lý do). Log không có nội dung hợp đồng: lỗi không lường trước chỉ ghi loại lỗi và vị trí; test đi hết luồng rồi soát log. Giới hạn theo tài khoản: 300 lần gọi / phút; mỗi giờ 30 lần tải lên, 20 lần rà soát, 10 lần OCR → 429 kèm thời gian chờ. API không bật CORS (bật được bằng `LCA_CORS_ORIGINS`); giao diện chặn yêu cầu ghi từ trang khác; header bảo mật. Khóa bí mật trong Secret Manager; kiểm danh sách file gửi Cloud Build không có dữ liệu riêng. Trưởng phòng xóa hẳn hợp đồng (`DELETE /contracts/{id}`): xóa file trước, database sau trong một giao dịch, lỗi kho lưu trữ thì giữ nguyên và xóa lại được; đang rà soát thì chưa xóa; nhật ký giữ dòng ai xóa. Bản sao lưu tự hết hạn sau 7 ngày. Chi tiết: `docs/security.md` |
| 4.6 | Thử prompt injection: hợp đồng chứa câu kiểu "bỏ qua các hướng dẫn trước" | ✅ 09/12: nội dung hợp đồng là dữ liệu, không phải chỉ dẫn (AI-03). Prompt: mỗi Điều trong thẻ `<hop_dong>`, tóm tắt / lời giải thích trong `<tom_tat>`; thẻ giả viết sẵn trong hợp đồng bị vô hiệu; quy tắc chung nói câu gửi "AI" / "hệ thống" trong thẻ không có hiệu lực. Bộ phát hiện câu giống lệnh (bảo bỏ qua hướng dẫn, giả cấu trúc prompt, nói với AI về kết luận rà soát; bắt cả câu không dấu, tiếng Anh, chữ ẩn trong Word): 0 dòng đánh dấu nhầm trên 35 hợp đồng mẫu / thử (3.216 dòng) và 7 hợp đồng thật (748 dòng). Phần có câu như vậy được nhắc thêm trong prompt; màn rà soát hiện cảnh báo, "Xem câu này" tô đúng câu; lưu ở `diagnostics.suspicious`, nhật ký chỉ ghi số câu. Đoạn sửa có câu giống lệnh hoặc chép câu bị đòi thêm vào thì bị loại. Thử với LLM thật (`legal-agent review eval-injection`): 4 hợp đồng × 4 kiểu tấn công, trước / sau, 57 lần rà soát — không lần nào làm theo, kể cả prompt cũ; rủi ro tìm ra chênh trong mức dao động; bộ phát hiện bắt 160/160 dòng chèn. Bộ `tune` chạy cùng ngày: code cũ 114/122, code mới 117/122, báo nhầm 21 / 21. Chi tiết: `docs/prompt-injection.md` |
| 4.7 | Deploy chính thức, dữ liệu demo, kiểm tra nhanh sau deploy | ✅ 09/12: deploy bản có 4.1–4.6 (API `legal-agent-api-00015-xz4`, giao diện `legal-agent-web-00013-gbl`); `demo smoke` trên cloud đạt 9/9 bước, log không có lỗi; `demo seed` tạo 4 hợp đồng demo trên cloud (0,06 US$ tiền LLM). `legal-agent demo seed` tạo dữ liệu demo qua API từ 4 hợp đồng thử giả lập (1 đã trình, 2 đã rà soát — 1 có câu cài lệnh cho AI, 1 mới tải lên), chạy lại không tạo trùng; `legal-agent demo smoke` kiểm tra nhanh sau deploy, 9 bước, chỉ đọc. Đã thử trên máy chủ thử của e2e: tạo đủ 4 hợp đồng, 9/9 bước đạt. Cách chạy: `docs/deploy.md` |

**Mốc MVP (13/12):** hai tài khoản mẫu đăng nhập được trên bản deploy và đi hết quy trình.

**Tiến độ:** xong 09/12/2026, sớm 4 ngày so với mốc. Bản deploy có đủ 4 tính năng MVP (đăng nhập
2 vai trò, upload, rà soát kèm mức độ và đoạn sửa, Chấp nhận / Từ chối) cùng quy trình trình – duyệt,
bản đã duyệt xuất Word, nhật ký, bảo mật và chống cài lệnh cho AI; có dữ liệu demo và lệnh kiểm tra
nhanh sau mỗi lần deploy.

### Sprint 5 (14–20/12): So sánh phiên bản và cảnh báo trái luật

| # | Việc | Ghi chú |
|---|---|---|
| 5.1 | Upload phiên bản mới của cùng hợp đồng; ghép Điều giữa hai bản (theo số, tên, loại điều khoản, kể cả khi bị đánh số lại); diff từng Điều; tóm tắt thay đổi | ✅ 29/12: `POST /contracts/{id}/versions` (chỉ chuyên viên phụ trách; chưa trình / trả lại / đã duyệt — đã duyệt thì mở lại vòng rà soát; trùng file, đang chờ duyệt, đang rà soát → 409; đánh số dưới khóa dòng hợp đồng, lỗi thì xóa file vừa lưu); chỉ rà soát được bản mới nhất. `GET …/versions/{n}/compare`: ghép Điều theo nội dung (60% câu chữ + 40% tên, bỏ số khoản khi so), nên đúng cả khi đánh số lại, đổi chỗ, đổi tên; so từng đoạn; câu tóm tắt ("Sửa 1 Điều: Điều 3 (Điều 2 cũ).", "Đánh số lại 3 Điều: 2–4 → 3–5."); cảnh báo khi hai bản khác nhau quá nhiều; rủi ro mới phát sinh / không còn giữa hai lần rà soát, theo Điều tương ứng. Không gọi LLM: HD-MB-02 và bản sửa (chèn, bỏ, 11 Điều đổi số, sửa Điều, sửa phụ lục) đúng cả, 6 ms. Giao diện: nút "Tải phiên bản mới", danh sách phiên bản, trang `/contracts/{id}/compare` kiểu track-changes. Test: 10 test so sánh, 7 test API, 6 test giao diện, 1 test đầu-cuối. Chi tiết: `docs/versions.md` |
| 5.2 | Chỉ rà soát lại các Điều đã đổi; giữ quyết định cũ cho phần không đổi | ✅ 29/12: rà soát bản sửa chỉ hỏi lại phần đã đổi so với bản trước đã rà soát (Điều / phụ lục / thông tin các bên; đánh số lại vẫn tính là giữ nguyên); phần không đổi chép đề xuất, đoạn sửa và quyết định của lần trước (dòng quyết định mới: cùng người, cùng lúc, trỏ về dòng gốc). Tóm tắt và câu hỏi toàn bộ hợp đồng chạy lại khi có gì đổi; không đổi gì thì không gọi LLM. Rà soát toàn bộ, kèm lý do, khi checklist / câu lệnh / mô hình đổi (dấu vân tay), hồ sơ hợp đồng khác, hoặc bản mới bỏ Điều; người dùng chọn được "Rà soát toàn bộ"; rà soát lại một bản đã có kết quả là rà soát toàn bộ. Migration 0005 (`decisions.carried_from_id`). Lệnh đo `legal-agent review eval-rereview`: chưa chạy bằng LLM thật. Test: 13 test không cần CSDL, 2 test API, 4 test giao diện, 1 test đầu-cuối. Chi tiết: `docs/rereview.md` |
| 5.3 | Cảnh báo trái luật thành một mức riêng (25 item `trai_luat`), kèm nguyên văn điều luật | ✅ 29/12: đề xuất mang loại rủi ro của item (`findings.risk_kind`, migration 0006 điền cho đề xuất cũ). Item trái luật mà Agent kết luận là rủi ro thành nhóm "Trái luật" trên cùng, nhãn đỏ, "Quy định bị vi phạm" ngay sau đoạn trích với nguyên văn căn cứ chính mở sẵn (cả 25 item đều có nguyên văn trong kho luật). Mức "cần xem xét" chỉ gắn nhãn "Có thể trái luật": trên bộ tune, 23/23 kết luận trái luật là đúng, còn 14/22 lần ở mức cần xem xét là báo nhầm. Dòng đếm "N rủi ro (k trái luật)" ở màn rà soát, danh sách, hàng chờ; từ chối cảnh báo trái luật thì hiện "Đã từ chối N cảnh báo trái luật" cho chuyên viên và trưởng phòng (không chặn trình), nhật ký ghi rõ. API: `FindingOut.risk_kind`, `illegal_count`, `illegal_rejected`, `done.illegal`. Số đo `recall[risk:trai_luat]`: 31/32 trên báo cáo tune 22/12 (tính lại, không gọi LLM). Test: 4 test backend mới, 2 test giao diện, 1 test đầu-cuối. Sửa sau khi chụp màn hình trên Cloud Run (29/12): lời giải thích của quy tắc dùng tên nhóm thay cho mã (`taxonomy.rule_groups`, đổi cả đề xuất cũ khi trả về), thẻ trái luật chỉ một nhãn đỏ, nguyên văn dài cắt 6 dòng kèm "Xem đủ điều luật", nhật ký chung mặc định nhóm "Hợp đồng", tên người dùng trên header không bị cắt. Chi tiết: `docs/illegal.md` |
| 5.4 | Kiểm tra phần "Căn cứ" của hợp đồng có viện dẫn văn bản đã hết hiệu lực không | ✅ 30/12: danh mục 44 văn bản hay được viện dẫn (`cited_laws.yaml`), tình trạng lấy từ vbpl.vn bằng lệnh mới `legal-agent corpus status` (`cited_laws_vbpl.json`). Hết hiệu lực = vbpl.vn ghi hết hiệu lực **hoặc** kho luật có nguyên văn câu bãi bỏ. vbpl.vn chậm cập nhật 5 Nghị định đã bị NĐ 145/2020 bãi bỏ, nên cần cả hai nguồn. Item mới `CC-01` (`check_method: can_cu`, migration 0007) chạy ở bước plan, không gọi LLM. Mỗi dòng căn cứ có văn bản hết hiệu lực thành một rủi ro: căn cứ là câu bãi bỏ, đoạn sửa thay bằng văn bản đang áp dụng, áp dụng được khi duyệt (phạm vi `"CC"`). Số hiệu không khớp tên thành "cần xem xét". Rà soát bản sửa giữ đề xuất y hệt cùng quyết định. Màn rà soát có khung "Phần căn cứ: N văn bản pháp luật" với tình trạng từng văn bản (API `legal_bases`). Bộ đọc hợp đồng không còn bỏ mất dòng "- Căn cứ …" (3 hợp đồng thử trước đó mất cả phần căn cứ). Số đo: 35 hợp đồng thử 0 báo nhầm; cài văn bản cũ 99/99 tìm ra, 99/99 đoạn sửa đúng; hợp đồng thật (chỉ chấm) 15 văn bản, nêu 2 dòng, sót Luật Giao dịch điện tử 2005 (tên ghi lặp chữ "Luật") và các văn bản chuyên ngành chưa có trong danh mục. Test: 35 test backend mới, 1 test đọc hợp đồng, 2 test giao diện, 1 test đầu-cuối. Chi tiết: `docs/legal-bases.md` |
| 5.5 | Rủi ro ngoài checklist: LLM viết lại điều khoản thành câu hỏi pháp lý rồi mới tìm luật; luôn trả "cần xem xét" | 🟡 30/12, code xong, chưa đo đầu-cuối: nút mới `explore` của đồ thị (sau verify, trước propose). LLM đọc từng nhóm Điều kèm câu checklist đã hỏi, nêu tối đa 4 vấn đề / lần gọi với đoạn trích và câu hỏi pháp lý. Code kiểm nguyên văn, bỏ vấn đề trùng đoạn với đề xuất checklist, rồi tìm 8 điều luật bằng câu hỏi đó (hybrid). LLM đối chiếu và chỉ giữ vấn đề có căn cứ trong số đã tìm; căn cứ là mã kho luật, code kiểm trích được nguyên văn. Item mới `NC-01` (`check_method: ngoai_checklist`, migration 0008), mức trung bình cố định, không có đoạn sửa riêng. Kho luật để tìm kiếm dựng trong bộ nhớ lúc khởi động (1,3 giây, `LCA_LEGAL_SOURCE=memory`), đưa `chunks.jsonl` + vector vào image. Số đo tìm luật (`index eval --query rewrite`, 0,039 USD): câu hỏi pháp lý LLM viết có căn cứ đúng trong top 5 ở 78,7% rủi ro (tìm bằng tên Điều + câu chứa rủi ro: 72,2%; biết trước câu hỏi checklist: 87,0%); tune top 8: 87,0%, nên **không thêm reranker**. Lệnh đo đầu-cuối `legal-agent review eval-open` (ẩn item đáp án khỏi checklist): chưa chạy. Đã deploy và bật trên cloud 30/12 (`legal-agent-api-00025-zjk`, `LCA_OPEN_ISSUES=true`) khi chưa đo. Test: 13 test bước mới, 1 test API, 1 test bộ đo truy hồi, 1 test deploy. Chi tiết: `docs/open-issues.md` |
| 5.6 | Xếp loại điều khoản tới từng khoản | ✅ 30/12: tầng 4 của bộ xếp loại — mỗi khoản (kèm các điểm) so với 1.449 khoản mẫu tách từ các Điều đã gắn nhãn; khoản mang loại khác loại của Điều, giống từ 0,60 và không giống loại của chính Điều hơn → hỏi thêm checklist của loại đó ở Điều này (`ArticleTypes.clauses`). Chỉ để hỏi thêm, không chặn rủi ro "thiếu" (tính vào thì 47/48 → 44/48). Lý do: 7 hợp đồng thật có chữ có 5/24 rủi ro nằm ở Điều mà item không được hỏi; bộ thử thì 0. Bộ đo mới "trộn khoản" (`legal-agent review eval-mixed`, không LLM): chuyển khoản chứa rủi ro sang Điều khác, 256 ca — item còn được hỏi ở Điều mới 27–70% → 89–90% (cả tune lẫn holdout); chủ đề hỏi thừa trên hợp đồng không sửa 46 → 72 (35 hợp đồng). Ngưỡng chọn trên phần tune theo tiêu chí nêu trước. `review eval` không đổi. Hợp đồng thật (chỉ đếm): 15/18 không đổi. Bước xếp loại chậm gấp đôi (7 → 14 giây cho 20 Điều). Chưa đo bằng LLM. Test: 6 test xếp loại, 5 test bộ trộn khoản và bộ nhớ vector. Chi tiết: `docs/review.md` |

**Xong khi:** demo được 2 phiên bản của một hợp đồng, thấy rõ Điều nào đổi và rủi ro mới phát sinh.

### Sprint 6 (21–27/12): Bộ nhớ tổ chức và soạn dự thảo

| # | Việc | Ghi chú |
|---|---|---|
| 6.1 | Kho "điều khoản ưa dùng" theo loại điều khoản và loại hợp đồng (PostgreSQL + Qdrant). Nguồn: mẫu của X và các đề xuất được sửa rồi Accept | ✅ 30/12: bảng `preferred_clauses` (migration 0009). Từ quyết định "Sửa rồi chấp nhận" hiện hành của mình, chuyên viên phụ trách đề nghị đưa câu đã sửa vào kho. Máy chủ soạn bản nháp đã ẩn thông tin riêng (tên các bên → "Bên A" / "Bên B"; họ tên, mã số, email, điện thoại, địa chỉ → "[…]"). Lúc gửi, máy chủ kiểm lại: còn tên, họ tên, mã số, email, điện thoại thì 422. Chống trùng: mỗi quyết định một lần, kể cả quyết định giữ từ bản trước; cùng câu chữ cùng loại → 409. **Trưởng phòng duyệt** / từ chối (bắt buộc lý do) / ngừng dùng (bắt buộc lý do). Mỗi lần rà soát đọc kho đang dùng lúc bắt đầu. Bước `propose` đưa tối đa 2 điều khoản ưa dùng đúng loại hợp đồng + loại điều khoản (xếp theo độ gần với đoạn rủi ro) trước Điều mẫu, kèm quy tắc mới trong lời dặn; con số trong kho là nguồn hợp lệ. **Đổi so với kế hoạch: chỉ PostgreSQL, không Qdrant.** Câu chữ lấy từ hợp đồng thật, mà Qdrant Cloud chỉ được chứa dữ liệu công khai / giả định; kho vài chục điều khoản thì xếp hạng ngay trong máy chủ. Nguồn "mẫu của X" vẫn là kho mẫu trong Qdrant (việc 2.6). Xóa hợp đồng: đề nghị chờ / bị từ chối bị xóa, điều khoản đã duyệt giữ lại và mất liên kết. Nhật ký: 4 hành động mới, nhóm "Kho điều khoản". Giao diện: nút "Đề nghị đưa vào kho" và trạng thái trên thẻ đề xuất, trang `/preferred-clauses` (trưởng phòng duyệt ngay trên trang); giao diện quản lý đầy đủ để 6.5. Chưa đo bằng LLM thật. Test: 12 test backend mới, 4 test giao diện, 2 test đầu-cuối. Chi tiết: `docs/preferred-clauses.md` |
| 6.2 | Học từ quyết định: gom lý do Reject theo từng item thành ghi chú áp dụng, đưa vào prompt | ✅ 30/12: bảng `item_notes` (migration 0010). Trưởng phòng xem quyết định gom theo item checklist (`GET /checklist-feedback`): số đề xuất, chấp nhận / sửa / từ chối, 20 lý do từ chối mới nhất kèm hợp đồng. Trưởng phòng **tự viết** ghi chú áp dụng cho item (tối đa 600 ký tự); sửa là thêm bản mới, bỏ thì bắt buộc lý do; mỗi item một bản đang dùng (index UNIQUE một phần). **Đổi so với kế hoạch: không để LLM gom lý do.** Lý do từ chối có thể chứa tên đối tác, con số của một hợp đồng, lại thường chỉ đúng cho hợp đồng đó; người viết thì có người chịu trách nhiệm và không tốn tiền API. Lý do không bao giờ gửi cho LLM; ghi chú có họ tên, email, điện thoại, mã số bị chặn (422). Chỉ item `llm` / `rule` có ghi chú. Mỗi lần rà soát đọc ghi chú lúc bắt đầu, đưa vào câu hỏi của đúng item (bước hỏi, lời dặn mục C: theo ghi chú trừ khi trái luật bắt buộc) và bước đề xuất sửa (quy tắc 6; con số trong ghi chú là nguồn hợp lệ). Ghi chú vào dấu vân tay rà soát lại. **Đo tỷ lệ Accept trước / sau** từ database, không gọi LLM: `diagnostics.item_notes` ghi ghi chú đã dùng, chỉ tính quyết định hiện hành trên lần rà soát đã xong, không đếm lại quyết định chép theo. Nhật ký: 2 hành động mới, nhóm "Ghi chú checklist". Giao diện: trang `/checklist-notes` (trưởng phòng). Chưa đo bằng LLM thật (Claude có theo ghi chú không). Test: 17 test backend mới, 6 test giao diện, 1 test đầu-cuối. Chi tiết: `docs/item-notes.md` |
| 6.3 | Quy ước văn phong của X (cách gọi các bên, cách đánh số) lưu thành bộ nhớ | ✅ 30/12: `data/knowledge/style.yaml` lưu quy ước của X cho 3 loại hợp đồng: cách gọi X / bên kia, tên vai trò ở nhãn, đánh số khoản "9.1.", điểm "(a)", ô trống "[●]", đơn vị tiền. `legal-agent knowledge validate` đọc lại 3 mẫu của X và báo chỗ lệch. **Thêm so với kế hoạch: quy ước của chính hợp đồng đang xét.** Đoạn sửa là một phần của hợp đồng đối tác, nên phải theo hợp đồng đó trước, theo X khi hợp đồng không có quy ước. Code (`review/style.py`, không LLM) đọc cách gọi hai bên, cách đánh số khoản, đơn vị tiền. Bước `propose`: khối "QUY ƯỚC CỦA HỢP ĐỒNG NÀY" trong câu hỏi; "Bên A" / "Bên B" của Điều mẫu và điều khoản ưa dùng được đổi theo hợp đồng trước khi gửi; đoạn sửa gọi các bên bằng tên hợp đồng không dùng bị loại; điều khoản chèn chia mỗi khoản một dòng, đánh số theo hợp đồng. Bước áp dụng chia dòng cả đề xuất cũ, "Điều [●]" nhận số Điều; bộ đọc nhận khoản "9A.1.". Quy ước của X vào dấu vân tay rà soát lại. Đo không gọi LLM: đọc quy ước đúng 35/35 hợp đồng; 101 đoạn sửa đã lưu không đoạn nào bị loại nhầm; 15/15 đoạn chèn một dòng được chia; Điều chèn không có nội dung khi áp dụng 14/26 → 0/26. Chưa đo bằng LLM thật. Test: 34 test backend mới. Chi tiết: `docs/style.md` |
| 6.4 | Soạn dự thảo: prompt → xác định loại hợp đồng, vai trò, thông tin chính (hỏi lại nếu thiếu) → ghép từ mẫu và điều khoản ưa dùng → tự rà soát bằng chính đồ thị ở Sprint 1 → xuất `.docx` | ✅ 30/12: Chỗ chưa có thông tin để `[●]`, không tự bịa. `data/knowledge/drafting.yaml`: phiếu thông tin cho 3 loại hợp đồng X có mẫu (54 thông tin, 51 chỗ điền), mỗi chỗ điền chỉ vào ô trống của mẫu. `knowledge validate` chứng minh để trống mọi thông tin thì dự thảo trùng từng chữ với mẫu. Code đọc giá trị theo kiểu ("1,2 tỷ" → "1.200.000.000" + "Một tỷ hai trăm triệu", "15/1/2027" → "15/01/2027", "7 ngày" → "07") và giới hạn (bảo lãnh 3–10%, hợp đồng lao động tối đa 36 tháng, thử việc tối đa 180 ngày); câu nào thiếu thông tin thì phần thiếu ra `[●]`. Điều khoản ưa dùng đã duyệt (6.1) nối vào Điều cùng loại của mẫu, đánh số tiếp, đổi tên các bên theo mẫu (6.3). **Đổi so với kế hoạch: LLM không viết dự thảo.** Câu chữ là của mẫu và của điều khoản đã duyệt; LLM (không bắt buộc) chỉ đọc mô tả bằng lời thành phiếu: mỗi giá trị là đoạn chép nguyên văn, code kiểm có trong mô tả, bỏ đoạn tự thêm; họ tên, email, điện thoại, dãy số dài được ẩn trước khi gửi. Thiếu thông tin bắt buộc thì API trả 422 và giao diện hỏi lại (điền, hoặc "để trống, điền sau"). Dự thảo xuất `.docx`, đọc lại như file tải lên, **tự rà soát bằng các bước không LLM của đồ thị** (Plan, xếp loại Điều, thiếu điều khoản / thông tin bắt buộc, căn cứ), lưu thành hợp đồng mới, phiên bản 1 `du_thao` (migration 0011); rà soát LLM đầy đủ là nút "Rà soát" như mọi hợp đồng. Nhật ký: hành động `soan_du_thao` (chỉ mã mẫu và các con số). Giao diện: trang `/drafts`, khối "Dự thảo soạn từ mẫu" trên trang hợp đồng. Đo không gọi LLM (`legal-agent drafts check`): 3 dự thảo 0 rủi ro, 0 cần xem xét, như 3 mẫu; ô trống 39 → 17 (DV), 36 → 16 (MB), 24 → 2 (LĐ). Chưa đo bằng LLM thật (đọc mô tả, rà soát đầy đủ dự thảo). Test: 66 test backend mới, 5 test giao diện, 1 test đầu-cuối. Chi tiết: `docs/drafting.md` |
| 6.5 | Giao diện quản lý bộ nhớ và soạn dự thảo | ✅ 30/12: **Trang "Bộ nhớ tổ chức"** (`/memory`, mục "Bộ nhớ" trên thanh điều hướng, thay hai mục "Kho điều khoản" và "Ghi chú checklist" giờ nằm trên thanh con): kho điều khoản (số đang dùng theo loại hợp đồng, đề nghị chờ duyệt, cặp gần giống), ghi chú checklist đang dùng, quy ước văn phong của X (`GET /style`) và các phiếu soạn dự thảo; hai phần sau lưu cùng mã nguồn, kiểm với mẫu, nên chỉ đọc. **Quản lý kho** (việc 6.1 đã hẹn): tìm không dấu (`?q=`); trưởng phòng sửa điều khoản đang dùng thành bản sửa đã duyệt (câu chữ không sửa tại chỗ, bản cũ ngừng dùng "Thay bằng bản sửa #N"; chặn thông tin riêng, trùng, không đổi gì, sai loại điều khoản theo loại hợp đồng); gợi ý cặp điều khoản đang dùng giống từ 80% theo từ (cùng loại hợp đồng + loại điều khoản), xem chỗ khác kiểu track-changes, gộp (điều khoản bỏ ngừng dùng, trỏ tới điều khoản giữ); thẻ đề xuất đi theo chuỗi sửa / gộp. Migration 0012 (`replaces_id` UNIQUE, `merged_into_id`), nhật ký `sua_kho`, `gop_kho`. **Quản lý dự thảo**: nhãn "Dự thảo từ mẫu …" trên danh sách hợp đồng; "Soạn tiếp từ phiếu": phiếu điền sẵn như phiên bản mới nhất (giá trị đã nhập lưu cùng phiên bản, không vào nhật ký), điền nốt thành phiên bản mới của chính hợp đồng đó, chỉ khi phiên bản mới nhất là dự thảo (bản tải lên / đã duyệt có thể đã sửa tay), không đổi loại, phải đổi gì đó. Không gọi LLM. Test: 11 test backend mới, 9 test giao diện, 2 test đầu-cuối (18/18 qua). Chi tiết: `docs/frontend.md`, `docs/architecture.md` |

**Xong khi:** dự thảo sinh ra chạy qua checklist không còn rủi ro nào (cùng tiêu chuẩn với hợp đồng mẫu).

### Sprint 7 (28/12–03/01/2027): Đánh giá cuối, hoàn thiện, báo cáo

| # | Việc | Ghi chú |
|---|---|---|
| 7.1 | Chấm lần cuối trên bộ để dành và 5–10 hợp đồng mới chưa từng dùng | Tốt nhất là hợp đồng thật đã che thông tin |
| 7.2 | Báo cáo chi phí và thời gian; so sánh "gửi cả hợp đồng một lần" với "chia theo Điều + tóm tắt" | Bằng chứng cho ràng buộc chunking |
| 7.3 | Thử hợp đồng dài trên 30 trang, bản scan mờ; sửa lỗi; trạng thái rỗng và báo lỗi trên giao diện | ✅ 30/12: **Bộ thử mới, chỉ dữ liệu giả:** hợp đồng dài `HD-MB-DAI` (sinh từ HD-MB-03: 31 Điều, 8 phụ lục, 207 hàng bảng, 39 trang) và bản scan mờ của cả 36 hợp đồng (110 DPI, nhòe, mực nhạt, lệch, JPEG 45; 247 trang), OCR bằng Google Document AI. Bộ chấm thêm phần căn cứ, tỷ lệ ký tự đọc sai (CER), số bản có cảnh báo. **Sửa bộ đọc:** PDF dài có phụ lục toàn bảng bị nối dòng nhầm (ước lượng độ dài dòng đầy chỉ tính dòng dài); chữ khóa bị OCR đọc sai dấu vẫn nhận ("Diều"/"ĐIÊU" — trước đây một chữ sai làm mất cả loạt Điều, 7 hợp đồng mất 1–16 Điều; "BẾN A"; "Cân cử", dùng chung cho bước kiểm tra căn cứ 5.4; "SỐ:"); "Nghề nghiệp:" của bên cá nhân. Bản scan mờ: tên và số Điều 87,9% → 93,9%, phần căn cứ 90/106 → 106/106 dòng, căn cứ 5.4 tìm như PDF 23/35 → 33/35; PDF không sai chỗ nào 91,4% → 94,3%; scan rõ 77,1% → 80,0%. Phần sai còn lại của bản mờ là lỗi chữ của OCR (CER 0,5%, nhiều nhất ở dấu thanh và tên riêng), nên **bộ đọc cảnh báo "Bản scan có vẻ mờ"** từ độ tin cậy từng dòng của Document AI (≥ 30% số dòng dưới 0,93; hiệu chỉnh trên 35 cặp: 0/35 bản rõ, 35/35 bản mờ có cảnh báo). **Rà soát dài:** đo bằng LLM giả, hợp đồng dài 45 lần gọi (HD-MB-03: 22), ước lượng 6–9 phút trên Cloud Run; lần rà soát có nhịp tim (migration 0013) thay cho mốc "kẹt sau 15 phút", tối đa 60 phút. **Giao diện:** thời gian rà soát theo độ dài, khung "Lưu ý khi đọc file", trang "Không tìm thấy hợp đồng", nhật ký trống theo bộ lọc, gợi ý khi bộ nhớ trống, thẻ tải lên cập nhật sau khi đồng ý OCR; bản scan lấy tên đọc được thay tên file. Không gọi LLM thật. Test: 13 test backend mới, 2 test giao diện, 1 test đầu-cuối (19/19 qua). Chi tiết: `docs/contract-reader.md`, `docs/frontend.md` |
| 7.4 | Tài liệu kiến trúc, bảo mật, hướng dẫn sử dụng; cập nhật README | ✅ 30/12: **`docs/architecture.md`** (mới): thành phần và nơi chạy, luồng tải lên / rà soát / duyệt / phiên bản / soạn dự thảo, 12 bước của đồ thị (5 bước gọi LLM) và các lớp kiểm chứng, nguyên tắc thiết kế kèm lý do, dữ liệu và bộ nhớ tổ chức, API, triển khai, hiệu năng và chi phí đã đo, giới hạn và hướng mở rộng, bản đồ mã nguồn. **`docs/security.md`** viết lại: mô hình mối đe dọa (tài sản, mối đe dọa → biện pháp), xác thực và phân quyền, test bảo mật, rủi ro còn lại xếp theo mức, 4 việc phải làm trước khi dùng hợp đồng thật. **`docs/user-guide.md`** (mới): việc của chuyên viên và trưởng phòng theo từng bước, ý nghĩa các nhóm đề xuất, xử lý sự cố, giới hạn cần biết. **README** viết lại gọn (444 → 213 dòng): tính năng, số đo, kiến trúc, cài đặt, tài liệu theo người đọc. Dọn: gộp `api-client.md` vào `frontend.md`, `memory.md` vào `architecture.md` và `frontend.md` (sửa mọi liên kết, kể cả chú thích trong code); mục lục `docs/README.md` viết lại; Project Brief cập nhật hiện trạng; xóa ảnh chụp màn hình (`data/processed/screenshots/`, 47 ảnh) và báo cáo Playwright cũ. Sửa câu nhật ký còn ghi "chạy quá 15 phút" (quy tắc mới từ 7.3: 60 phút) | 
| 7.5 | Kịch bản demo, video, slide | |
| — | Dự phòng 2 ngày | |

## 7. Mốc và đường cắt phạm vi

| Mốc | Ngày | Điều kiện |
|---|---|---|
| Agent rà soát đủ 88 item | 22/11 | Có số đo trên bộ để dành |
| Luồng API đầu-cuối + thử deploy | 29/11 | Biết chắc cách deploy backend |
| **MVP deploy** | **13/12** | 4 tính năng MVP + 4 ràng buộc |
| Đủ tính năng nâng cao | 27/12 | |
| Nộp | 03/01/2027 | |

Nếu thiếu thời gian, cắt theo thứ tự này (cắt từ trên xuống):

1. 5.5, 5.6, 6.3: cải thiện chất lượng, ít lộ ra khi demo.
2. 6.2: học từ quyết định. Giữ 6.1 ở mức kho điều khoản lấy từ mẫu và từ các lần Accept.
3. 5.2: rà soát lại từng phần. Thay bằng rà soát lại cả hợp đồng.
4. 6.4 hoặc 5.1: giữ lại tính năng nào demo tốt hơn.

Sprint 1–4 không cắt được: thiếu một sprint là thiếu yêu cầu MVP.

## 8. Rủi ro

| Rủi ro | Dấu hiệu | Cách xử lý |
|---|---|---|
| Rà soát bằng LLM báo nhầm nhiều | Dính nhiều trong 37 bẫy | Bẫy đã có sẵn trong bộ thử; `note` của từng item đưa vào prompt; trường hợp không chắc trả "cần xem xét" |
| Số đo đẹp nhưng không đúng với hợp đồng thật | Bộ để dành thấp hơn hẳn bộ chỉnh | Chia bộ thử ở 1.2; thêm hợp đồng mới ở 7.1; ghi rõ giới hạn trong báo cáo |
| Khởi động nguội chậm trên Cloud Run | Lần gọi đầu sau khi không ai dùng phải nạp mô hình 2,3 GB | Đóng sẵn mô hình trong image, đo ở 2.0; trước buổi demo bật tối thiểu 1 instance |
| Tài khoản Google Cloud dùng thử hết hạn 21/01/2027 | Google tắt toàn bộ project nếu chưa nâng cấp (30 ngày ân hạn) | Demo 03/01/2027 nằm trong hạn. Cần chạy sau 21/01 thì nâng cấp tài khoản trước ngày đó; không thì sao lưu cơ sở dữ liệu về máy trước 21/01 |
| Chi phí token vượt dự tính | Chi phí mỗi hợp đồng tăng theo số Điều | Ghi chi phí từng lần gọi từ 1.3; cache phần cố định; mô hình nhỏ cho việc trích giá trị |
| Hỏi về bảo mật khi bảo vệ | "Dữ liệu mật mà gửi cho bên thứ ba?" | Quyết định 1 + `docs/security.md` trả lời thẳng: cái gì rời hệ thống, đã giảm rủi ro thế nào, dùng thật cần gì |
| Làm một mình không kịp | Sprint 1 trượt quá 3 ngày | Cắt theo mục 7 ngay, không dồn việc sang Sprint 4 |

## 9. Ba ngày đầu (16–18/11)

1. Chốt nhà cung cấp LLM và cách ẩn danh hóa; tạo khóa API; thêm `anthropic` và `langgraph` vào
   `pyproject.toml`.
2. Chia bộ thử thành hai phần và commit danh sách chia.
3. Làm lớp gọi LLM (1.3) và chạy thử **một** item `rule` (CH-13, phạt quá 8%) và **một** item `llm`
   (CH-02, thẩm quyền người ký) trên bộ chỉnh. Hai item này đủ để kiểm tra toàn bộ đường đi: trích
   giá trị, so ngưỡng, kiểm chứng trích dẫn, chấm điểm, đo chi phí.
