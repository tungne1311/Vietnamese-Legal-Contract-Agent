# Cảnh báo trái luật (việc 5.3)

25 trong 88 item của checklist 0.3 có loại rủi ro `trai_luat`: nội dung **trái quy định bắt buộc của
pháp luật**. Điều khoản như vậy có thể vô hiệu, hoặc khiến một bên bị xử phạt, dù hai bên đã ký. Các
rủi ro khác (bất lợi, mơ hồ, thiếu điều khoản…) là rủi ro thương mại: X có thể chấp nhận sau khi đàm
phán. PRD FR-27 yêu cầu cảnh báo trái luật hiện nổi bật hơn rủi ro thương mại thông thường. Mỗi cảnh
báo kèm nguyên văn điều luật bị vi phạm.

Mã:
- `backend/src/legal_agent/review/models.py`: `Finding.risk_kind`, `ILLEGAL`, `is_illegal`.
- `review/agent.py` (`_make`, `order`) và `review/checks.py`: gán `risk_kind` theo item, xếp cảnh báo
  trái luật lên đầu.
- `api/review_summary.py`: số cảnh báo trái luật, số cảnh báo bị từ chối.
- `migrations/versions/0006_finding_risk_kind.py`: cột `findings.risk_kind`, điền cho đề xuất cũ.
- Giao diện: `frontend/src/lib/review.ts` (`isIllegal`, `maybeIllegal`, `groupFindings`,
  `rejectedIllegal`) và `src/lib/contracts.ts` (`countsLabel`, `illegalRejectedText`).

## Item nào là trái luật

| Nhóm | Item | Ví dụ |
|---|---|---|
| Chung | CH-06, CH-13, CH-25 | Lãi chậm trả vượt 20%/năm; phạt vi phạm vượt 8% (Luật Thương mại); xử lý dữ liệu cá nhân không quy định mục đích, phạm vi |
| Dịch vụ | DV-05, DV-06 | Hợp đồng dịch vụ thực chất là hợp đồng lao động; cho thuê lại lao động trá hình |
| Lao động | LD-10 … LD-28, LD-30 (20 item) | Thử việc quá hạn, giữ giấy tờ gốc, kỳ trả lương quá 1 tháng, nghỉ hằng năm ít hơn luật định… |

Có 11 item kiểm bằng ngưỡng (`rule`, Python so số) và 14 item hỏi LLM. 21 item mức cao, 4 item mức
trung bình. Item nào cũng có căn cứ luật, và mọi căn cứ của cả 25 item đều có nguyên văn trong kho luật
(kiểm ngày 29/12/2026).

## Hai mức: "Trái luật" và "Có thể trái luật"

| Agent kết luận | Hiện ở | Nhãn |
|---|---|---|
| Rủi ro (`outcome = finding`) | Nhóm **Trái luật**, trên cùng | "Trái luật", nền đỏ, viền đỏ bên trái thẻ |
| Cần xem xét (`needs_review`) | Nhóm **Cần xem xét**, như trước | "Có thể trái luật", viền đỏ, không tô nền |

Lý do tách hai mức là số đo trên bộ tune (mục Số đo): Agent kết luận trái luật 23 lần và cả 23 lần đều
đúng. Ở mức "cần xem xét" thì 14 trong 22 lần là báo nhầm. Nếu gắn nhãn đỏ cho cả mức cần xem xét,
luật sư sẽ quen bỏ qua nhãn đỏ.

`is_illegal(f)` (backend) và `isIllegal` (giao diện) chỉ đúng khi `risk_kind = trai_luat` **và**
`outcome = finding`. Mọi con số "trái luật" đều đếm theo định nghĩa này.

## Lưu ở đâu

`findings.risk_kind` lấy từ item checklist lúc rà soát, giống `severity`. Đề xuất là bản chụp của lần
rà soát: checklist đổi sau này không làm đổi nhãn của đề xuất cũ. Lưu trong bảng nên đếm được bằng SQL
(danh sách hợp đồng, hàng chờ duyệt) mà không phải nạp checklist.

Migration 0006 thêm cột (cho phép `NULL`) và một ràng buộc CHECK theo 6 loại rủi ro của
`taxonomy.yaml`. Migration cũng điền `risk_kind` cho các đề xuất đã có, theo bảng item → loại của
checklist 0.3. Bảng này chép thẳng vào file migration, để migration không phụ thuộc vào checklist sau
này. Item không có trong bảng thì để `NULL`.

## API

- `FindingOut.risk_kind`: `trai_luat` / `thieu` / `bat_loi` / `mo_ho` / `kho_thuc_thi` / `noi_bo`, hoặc
  `null`.
- `ReviewSummary` (trong `/reviews/{id}`, danh sách lần rà soát, `latest_review` của `/contracts`):
  - `illegal_count`: số cảnh báo trái luật.
  - `illegal_rejected`: số cảnh báo trái luật có quyết định hiện hành là Từ chối. Đổi ý sang Chấp nhận
    thì không đếm nữa.
- Sự kiện `done` của luồng rà soát: thêm `illegal`.
- Thứ tự đề xuất: cảnh báo trái luật trước, rồi theo mức độ, rồi theo thứ tự trong hợp đồng
  (`ContractAgent.order`; giao diện xếp lại giống vậy bằng `sortFindings`).

## Giao diện

- Cột đề xuất có ba nhóm theo thứ tự: **Trái luật**, **Rủi ro khác**, **Cần xem xét**. Không có cảnh
  báo trái luật thì nhóm thứ hai vẫn tên là "Rủi ro". Nhóm Trái luật có một câu nói hậu quả: điều khoản
  có thể vô hiệu hoặc bị xử phạt dù hai bên đã ký.
- Trong thẻ của item trái luật, mục "Quy định bị vi phạm" nằm ngay sau đoạn trích. Với mức cần xem xét,
  mục này tên là "Quy định có thể bị vi phạm".
- Với mức "Trái luật", căn cứ đầu tiên mở sẵn nguyên văn. Các căn cứ sau thường là ngoại lệ hoặc dẫn
  chiếu nên vẫn thu gọn. Ví dụ với CH-13: Điều 301 Luật Thương mại (mức phạt tối đa 8%) mở sẵn, còn Điều
  266 (ngoại lệ cho dịch vụ giám định) thu gọn.
- Thẻ trái luật chỉ có một nhãn đỏ là "Trái luật". Nhãn mức độ ("Mức cao") của thẻ này để viền xám, vì
  hai nhãn đỏ cạnh nhau làm người đọc không biết nhãn nào quan trọng hơn.
- Nguyên văn điều luật dài (quá 360 ký tự, ví dụ khoản 2 Điều 107 BLLĐ của LD-23) chỉ hiện 6 dòng đầu,
  kèm nút "Xem đủ điều luật". Nhờ vậy thẻ không dài hơn màn hình và vẫn thấy được ô quyết định.
- Dòng đếm "3 rủi ro (1 trái luật), 2 cần xem xét" hiện ở màn rà soát, danh sách hợp đồng và hàng chờ
  duyệt.
- Từ chối một cảnh báo trái luật vẫn bắt buộc ghi lý do như mọi đề xuất. Ô lý do nhắc chuyên viên ghi
  rõ vì sao điều khoản không trái luật, hoặc vì sao vẫn giữ.
- Nếu có cảnh báo trái luật bị từ chối, hệ thống hiện "Đã từ chối N cảnh báo trái luật":
  - ở màn rà soát, cho cả chuyên viên và trưởng phòng, kèm danh sách item và Điều (tiêu đề và viền
    đỏ, danh sách chữ thường cho dễ đọc);
  - ở danh sách hợp đồng;
  - ở hàng chờ duyệt.
- Cảnh báo bị từ chối **không chặn** việc trình. Chuyên viên có thể có lý do: Agent báo nhầm, hoặc
  điều khoản sẽ sửa ở vòng đàm phán sau. Trưởng phòng là người quyết định, và thấy cảnh báo ngay từ
  hàng chờ.

## Nhật ký

- `ra_soat_xong`: thêm `trai_luat` (chỉ có khi lớn hơn 0), ví dụ "Rà soát xong: 3 rủi ro (1 trái luật),
  0 cần xem xét".
- `quyet_dinh`: thêm `trai_luat: true` khi quyết định trên cảnh báo trái luật, ví dụ "Từ chối đề xuất
  CH-13 (Phạt vi phạm) — cảnh báo trái luật". Như các dòng nhật ký khác, chỉ ghi mã, không ghi nội dung
  hợp đồng ([audit.md](audit.md)).

## Số đo

Từ nay, bảng tổng của `legal-agent review eval` có thêm `recall[risk:trai_luat]` và
`expected[risk:trai_luat]`, tính như các nhóm `method:` và `severity:` có sẵn.

Số dưới đây tính lại từ báo cáo đã lưu, không gọi LLM. Báo cáo là `data/processed/review/
tune_buoc_c.json`, chạy ngày 22/12/2026 bằng Haiku trên 24 hợp đồng của bộ tune:

| | Số |
|---|---|
| Item trái luật trong đáp án | 32 |
| Tìm thấy | 31 (96,9%) — sót LD-26 ở HD-LD-06 |
| Kết luận "rủi ro" cho item trái luật | 23, cả 23 đều có trong đáp án |
| Mức "cần xem xét" cho item trái luật | 22: 8 có trong đáp án, 14 báo nhầm |
| Báo nhầm theo item | LD-24 ×7, LD-12 ×3, DV-06, LD-16, LD-27, LD-30 |

Báo nhầm đều ở mức cần xem xét, phần lớn do bước kiểm ngưỡng (11/14). LD-24 (số ngày nghỉ hằng năm)
nhiều nhất. Nếu chỉnh thì chỉnh trên bộ tune rồi đo lại (tốn tiền LLM), không chỉnh theo bộ holdout.

Báo cáo holdout gần nhất (`final_holdout.json`, 23/11) có trước các bước chỉnh B và C, nên không dùng
để kết luận cho bản hiện tại. Đo lại holdout bằng `legal-agent review eval --llm --split holdout` khi cần
(tốn tiền LLM).

## Kiểm tra

- Backend:
  - `test_db.py`: loại rủi ro trong `models.py` khớp `taxonomy.yaml`; migration 0006 điền đúng loại cho
    đề xuất cũ.
  - `test_agent.py`: thứ tự đề xuất; `risk_kind` có trong kết quả.
  - `test_decisions.py`: hai con số đếm, đổi ý, mức cần xem xét không bị đếm, nhật ký.
  - `test_audit.py`: hai câu nhật ký.
- Giao diện:
  - `review.test.ts`: chia nhóm, thứ tự, cảnh báo bị từ chối.
  - `contracts.test.ts`: dòng đếm, câu cảnh báo.
- Đầu-cuối: bản HD-DV-03 có thêm khoản 12.5 phạt 12% (máy chủ thử ghi ra `HD-DV-03-phat-12.docx`). Test
  kiểm tra:
  - CH-13 đứng đầu, trong nhóm "Trái luật (1)";
  - Điều 301 mở sẵn;
  - chuyên viên từ chối kèm lý do rồi trình;
  - trưởng phòng thấy cảnh báo ở danh sách, hàng chờ và màn rà soát;
  - nhật ký ghi đúng hai câu.
