# Văn bản hết hiệu lực ở phần "Căn cứ" (việc 5.4)

Hợp đồng thường mở đầu bằng các dòng "Căn cứ Bộ luật Dân sự số …; Căn cứ Nghị định số …". Mẫu hợp
đồng được dùng lại nhiều năm, nên phần này hay còn viện dẫn văn bản đã hết hiệu lực (Bộ luật Lao động
2012, Nghị định 05/2015…). Lỗi này không làm hợp đồng vô hiệu, nhưng cho thấy mẫu đã cũ và có thể kéo
theo các Điều dẫn chiếu tới quy định cũ. PRD FR-28 (P1) yêu cầu nêu ra lỗi này, dựa trên tình trạng
hiệu lực lấy từ vbpl.vn.

Phần kiểm tra này chạy bằng code ở bước plan, cùng lúc với kiểm tra thiếu điều khoản, và **không gọi
LLM**. Mỗi dòng căn cứ có văn bản hết hiệu lực thành một đề xuất của item `CC-01`. Đề xuất có đoạn
sửa thay văn bản cũ bằng văn bản đang áp dụng. Trưởng phòng duyệt thì đoạn sửa được ghi vào bản đã
duyệt như mọi đề xuất khác.

Mã:
- `data/knowledge/cited_laws.yaml`: danh mục 44 văn bản hay được viện dẫn, ghi tay.
- `data/knowledge/cited_laws_vbpl.json`: tình trạng trên vbpl.vn, do `legal-agent corpus status` sinh ra.
- `backend/src/legal_agent/knowledge/cited.py`: `CitedLawIndex` tra danh mục theo số hiệu hoặc tên + năm.
- `knowledge/validation.py`: `_check_cited_laws`, `check_cited_law_texts` (chạy trong `knowledge validate`).
- `review/legal_bases.py`: đọc dòng căn cứ (`find_references`), tạo đề xuất (`check_legal_bases`).
- `review/models.py`: `PREAMBLE = "CC"`, `LegalBasis`, `ReviewResult.legal_bases`.
- `review/incremental.py` (`Reuse.preamble`, `Reuse.carry`) và `review/apply.py` (phạm vi `"CC"`).
- `migrations/versions/0007_finding_method_can_cu.py`: `findings.method` nhận thêm `can_cu`.
- Giao diện: `frontend/src/lib/review.ts` (`PREAMBLE`, `locateLabel`, `sortLegalBases`,
  `countLegalBases`), `src/app/(app)/contracts/[id]/legal-bases.tsx`.

## Ba nguồn, một quy tắc

| Nguồn | Cho biết | Ghi ở |
|---|---|---|
| Danh mục ghi tay | Văn bản nào hay được viện dẫn, số hiệu, văn bản nào thay nó (`replaced_by`) | `cited_laws.yaml` |
| vbpl.vn | Số hiệu, loại, ngày ban hành, tình trạng hiệu lực (khối JSON-LD trên trang chi tiết, xem [data-sources.md](data-sources.md#vbplvn)) | `cited_laws_vbpl.json` |
| Kho luật (Công báo) | Nguyên văn câu bãi bỏ trong văn bản mới, vd Điều 689 Bộ luật Dân sự 2015 | `ended_by` trong `cited_laws.yaml` |

**Một văn bản là hết hiệu lực khi** vbpl.vn ghi "Hết hiệu lực toàn bộ" (`NotInForce`), **hoặc** kho
luật có nguyên văn câu bãi bỏ nó (`ended_by`). Cần cả hai nguồn vì vbpl.vn có khi chậm cập nhật. Ngày
30/12/2026, vbpl.vn vẫn ghi Nghị định 44/2013 và 148/2018 là "Còn hiệu lực", và Nghị định 05/2015,
45/2013, 49/2013 là "Hết hiệu lực một phần". Cả năm Nghị định đều bị điểm b, đ, e khoản 2 Điều 114
Nghị định 145/2020 bãi bỏ từ 01/02/2021. Khi hai nguồn lệch nhau, lời giải thích ghi rõ: "vbpl.vn
(30/12/2026) vẫn ghi “Còn hiệu lực” — chưa cập nhật."

"Hết hiệu lực một phần" (`PartiallyInForce`) **không** phải lỗi. Bộ luật Lao động 2019, Luật Thương
mại 2005 và Luật Doanh nghiệp 2020 đều ở trạng thái này vì có điều đã được sửa đổi, nhưng vẫn là văn
bản đang áp dụng. Trạng thái này chỉ hiện trong danh sách văn bản đã kiểm.

## Danh mục `cited_laws.yaml`

44 văn bản ngày 30/12/2026, khóa là mã (trùng mã trong `legal_sources.yaml` nếu kho có toàn văn):

| Nhóm | Số | Ví dụ |
|---|---|---|
| Đang áp dụng, kho có toàn văn | 11 | BLDS2015, BLLD2019, LTM2005, LDN2020, NĐ 145/2020 |
| Đang áp dụng, kho chưa có toàn văn | 8 | Luật Giao dịch điện tử 2023, Luật Việc làm 2025, NĐ 98/2021 |
| Hết hiệu lực, có nguyên văn câu bãi bỏ | 11 | BLDS2005 (Điều 689 BLDS 2015), BLLĐ 2012 (khoản 1 Điều 220 BLLĐ 2019), 5 Nghị định bị NĐ 145/2020 bãi bỏ |
| Hết hiệu lực theo vbpl.vn | 14 | BLDS 1995, BLLĐ 1994, Luật Thương mại 1997, Luật Doanh nghiệp 2005, NĐ 123/2020 |

Trường của mỗi văn bản:

| Trường | Ý nghĩa |
|---|---|
| `number`, `doc_type`, `name` | Số hiệu, loại văn bản, tên như vbpl.vn ghi. Văn bản cũ không đánh số ghi `Không số` (BLDS 1995, BLLĐ 1994, LTM 1997). Bộ luật / Luật / Pháp lệnh: `name` là tên; Nghị định, Thông tư: `name` là loại văn bản |
| `vbpl` | Trang văn bản trên vbpl.vn, để `corpus status` lấy tình trạng |
| `issuer`, `about` | Cơ quan ban hành và trích yếu, để viết đoạn sửa cho Nghị định, Thông tư ("Nghị định số 145/2020/NĐ-CP ngày 14/12/2020 của Chính phủ quy định chi tiết …") |
| `replaced_by` | Mã văn bản đang áp dụng thay nó; đoạn sửa dùng văn bản này |
| `ended_by`, `ended_on` | Điều / khoản / điểm trong kho luật ghi văn bản này hết hiệu lực, và ngày đó |
| `other_numbers` | Số hiệu khác hay gặp. Pháp lệnh Trọng tài thương mại có số thật là 08/2003, nhưng khoản 2 Điều 81 Luật Trọng tài thương mại 2010 ghi "03/2003", nên cả hai số đều tra ra văn bản này |

Thêm hoặc sửa một văn bản:

```powershell
# sửa cited_laws.yaml, rồi lấy tình trạng trên vbpl.vn (nghỉ 2 giây giữa 2 lần tải)
legal-agent corpus status --only LVL2025
legal-agent knowledge validate
```

`corpus status` không có `--only` thì tải lại cả 44 văn bản. Lần tải lỗi thì giữ tình trạng cũ của văn
bản đó. Mỗi văn bản ghi ngày lấy riêng (`checked`), và lời giải thích dùng ngày này. Tệp hiện tại lấy
một lượt ngày 30/12/2026 nên chưa có ngày riêng, và dùng ngày chung của tệp. `knowledge validate` báo lỗi khi:
- số hiệu, loại văn bản khác vbpl.vn hoặc khác `legal_sources.yaml`;
- văn bản chưa có tình trạng vbpl.vn hoặc ngày ban hành;
- `replaced_by` trỏ tới văn bản không có, văn bản cũng đã hết hiệu lực, hoặc văn bản mà vbpl.vn chưa
  ghi là còn hiệu lực;
- văn bản có `replaced_by` mà chưa hết hiệu lực;
- `ended_on` khác ngày có hiệu lực của văn bản bãi bỏ;
- nguyên văn `ended_by` không có số hiệu (hoặc tên) của văn bản cũ và cụm "hết hiệu lực";
- hai văn bản trùng số hiệu, hoặc trùng tên + năm.

Văn bản hết hiệu lực mà chưa rõ văn bản thay thế thì thành một mục "CẦN LÀM". Ngày 30/12/2026 chỉ còn
một mục: NĐ 123/2020 (hóa đơn, chứng từ). vbpl.vn ghi hết hiệu lực nhưng danh mục chưa có văn bản thay
thế, nên đề xuất cho văn bản này không có đoạn sửa.

## Đọc phần căn cứ

Bộ đọc hợp đồng lấy các dòng mở đầu bằng "Căn cứ" hoặc "Xét", kể cả khi có gạch đầu dòng ("- Căn cứ …",
"– Căn cứ …"). Trước việc 5.4, bộ đọc bỏ mất các dòng có gạch đầu dòng: 3 hợp đồng thử (HD-MB-04, 06,
10) mất cả phần căn cứ. Sau khi sửa, cả 35 hợp đồng thử đọc đủ 106 dòng căn cứ như trong file gốc.

Bản scan mờ (việc 7.3): OCR hay đọc "Căn cứ" thành "Cân cử", "Cần cử"…, làm mất 16/106 dòng căn cứ.
Bộ đọc và `find_references` giờ dùng chung một mẫu `BASIS_WORD` (`contract_reader/structure.py`) nhận
chữ này với mọi dấu đọc sai ở a và u: bản scan mờ đọc đủ 106/106 dòng, và ở 33/35 hợp đồng tìm ra đúng
các văn bản như trên PDF (trước 23/35). Hai hợp đồng còn lại do OCR đọc sai chính số hiệu ("QH15" →
"QHIS") — không nới mẫu số hiệu để khỏi khớp nhầm văn bản khác.

Trong mỗi dòng, `find_references` tìm từng văn bản pháp luật:
- Một văn bản bắt đầu bằng loại văn bản viết hoa chữ đầu (Bộ luật, Luật, Pháp lệnh, Nghị định, Nghị
  quyết, Thông tư, Quyết định), đứng sau "Căn cứ", dấu phẩy, "và", "hoặc"…. "… của Bộ luật Lao động"
  trong trích yếu của một Nghị định không tính là văn bản thứ hai.
- Tra theo **số hiệu** ("45/2019/QH14", "145/2020/ND-CP" không dấu cũng được). Không có số hiệu thì Bộ
  luật / Luật / Pháp lệnh tra theo **tên + năm** ("Luật Thương mại năm 1997", "Bộ luật Dân sự ngày 14
  tháng 6 năm 2005").
- Số hiệu không thuộc cơ quan nhà nước (vd "12/2026/NQ-HĐQT" của hội đồng quản trị) thì bỏ qua. Dòng
  "Căn cứ nhu cầu của hai bên" hay "quy định của pháp luật hiện hành" không có văn bản nào.
- Đuôi chung "và các văn bản sửa đổi, bổ sung / hướng dẫn thi hành" không thuộc văn bản nào.

Mỗi văn bản tìm được có một tình trạng (`LegalBasis.status`):

| Tình trạng | Khi nào | Thành đề xuất |
|---|---|---|
| `het_hieu_luc` | Văn bản trong danh mục đã hết hiệu lực (quy tắc ở trên) | Rủi ro, kèm đoạn sửa |
| `sai_so_hieu` | Số hiệu là của văn bản khác tên, vd "Bộ luật Dân sự số 45/2019/QH14" | Cần xem xét, không có đoạn sửa |
| `het_hieu_luc_mot_phan` | vbpl.vn ghi hết hiệu lực một phần | Không |
| `con_hieu_luc` | Còn hiệu lực | Không |
| `chua_co` | Văn bản nhà nước không có trong danh mục | Không, chỉ liệt kê để chuyên viên tự tra |
| `khong_ro` | Không ghi số hiệu hay năm ("Luật Doanh nghiệp hiện hành") | Không |

## Đề xuất

Item `CC-01` (checklist, mức thấp, loại rủi ro `mo_ho`, áp dụng cho cả ba loại hợp đồng) có
`check_method: can_cu` và `legal_basis: []`. Căn cứ pháp lý của từng đề xuất là câu bãi bỏ của văn bản
cũ trong kho luật. Item không có căn cứ chung vì mỗi văn bản cũ có câu bãi bỏ riêng. Item này cũng
không phải chính sách của X (`is_policy` loại `can_cu`), nên không cần phê duyệt.

Mỗi dòng căn cứ có vấn đề cho **một** đề xuất:

| Trường | Giá trị |
|---|---|
| `article` | `"CC"`: giao diện ghi "Phần căn cứ", nút "Xem phần căn cứ" |
| `quote` | Cả dòng căn cứ |
| `explanation` | "Bộ luật Dân sự số 33/2005/QH11 đã hết hiệu lực từ ngày 01/01/2017 (Điều 689 Bộ luật Dân sự số 91/2015/QH13). Văn bản đang áp dụng: Bộ luật Dân sự số 91/2015/QH13." Văn bản chỉ vbpl.vn ghi hết hiệu lực thì ghi nguồn: "(vbpl.vn, 30/12/2026: “Hết hiệu lực toàn bộ”)" |
| `legal_basis` | `ended_by` của các văn bản cũ trong dòng, vd `BLDS2015#D689`; rỗng nếu chỉ vbpl.vn ghi hết hiệu lực |
| `proposal` | `thay`: dòng cũ → dòng mới, thay đúng đoạn viện dẫn văn bản cũ (kể cả ngày, trích yếu đi kèm) bằng cách ghi văn bản mới (`cite_as`) |

Không có đoạn sửa khi:
- **văn bản thay thế đã có trong phần căn cứ**, vd "Căn cứ Bộ luật Lao động số 10/2012/QH13 và Bộ luật
  Lao động số 45/2019/QH14". Lời giải thích thêm "Phần căn cứ đã có …: nên bỏ văn bản cũ", và chuyên
  viên tự sửa bằng "Sửa rồi chấp nhận";
- chưa rõ văn bản thay thế (NĐ 123/2020);
- số hiệu không khớp tên (`sai_so_hieu`): không đoán được người soạn nhầm số hay nhầm tên.

Agent có LLM không viết lại đoạn sửa này. `ContractAgent.propose` bỏ qua mọi đề xuất đã có đoạn sửa.

## Trong luồng rà soát

- **Bước plan** (`review_contract(…, cited_laws=…)`): thêm đề xuất `can_cu` vào danh sách đề xuất của
  bước plan, đặt danh sách văn bản đã kiểm vào `ReviewResult.legal_bases`. Không truyền danh mục (bộ
  công cụ cũ, test) thì không kiểm. API, `review run`, `review eval` đều truyền danh mục.
- **Lưu**: đề xuất vào bảng `findings` với `method = can_cu` (migration 0007 sửa ràng buộc CHECK). Danh
  sách văn bản vào `review_runs.diagnostics["legal_bases"]`, chỉ gồm câu căn cứ và mã văn bản. Sự kiện
  `plan` có thêm số đề xuất cho phần căn cứ (`preamble`), và `missing` chỉ còn đếm điều khoản thiếu.
- **Rà soát bản sửa** (việc 5.2, [rereview.md](rereview.md)): phần căn cứ luôn được kiểm lại. Dòng nào
  ra đề xuất **y hệt** lần trước (cùng dòng, lời giải thích, căn cứ, đoạn sửa) thì chép đề xuất cũ để
  giữ quyết định của luật sư. Dòng đã sửa thì đề xuất cũ không còn.
- **Duyệt** (việc 4.3, [approvals.md](approvals.md)): phạm vi `"CC"` của `apply_changes` là các dòng
  căn cứ, mỗi dòng một đoạn. Câu cần thay phải còn nguyên văn trong một dòng. Bản đã duyệt (file Word)
  ghi phần căn cứ mới.
- **Dấu vân tay checklist** đổi vì có thêm item `CC-01`. Lần rà soát bản sửa đầu tiên sau khi triển khai
  sẽ rà soát toàn bộ, với lý do "Checklist hoặc cách hỏi LLM đã đổi". Đây là hành vi mong muốn.

## API và giao diện

`GET /reviews/{run_id}` có thêm `legal_bases`: mỗi văn bản gồm `text`
(như hợp đồng ghi), `status`, `code`, `label` (tên chuẩn), `replaced_by`. Lần rà soát trước việc 5.4 trả
về danh sách rỗng. `FindingOut.method` có thêm `can_cu`, `article` có thêm `"CC"`.

Màn rà soát:
- Thẻ đề xuất `CC-01` ("Căn cứ ký kết") nằm trong nhóm Rủi ro hoặc Cần xem xét như mọi đề xuất. Nút
  "Xem phần căn cứ" cuộn tới phần căn cứ trong toàn văn (neo `#can-cu`) và tô dòng đó. Đoạn sửa hiện
  như track-changes, nên chỉ phần số hiệu đổi.
- Khung "Phần căn cứ: N văn bản pháp luật" ở đầu cột đề xuất (dưới cảnh báo câu cài lệnh nếu có), thu
  gọn còn hai dòng, đếm theo tình trạng, vd "1 hết hiệu
  lực · 1 hết hiệu lực một phần · 1 còn hiệu lực". Bấm vào thì mở danh sách, văn bản cần chú ý lên
  trước, kèm "Đang áp dụng: …". Khung hiện cả khi không có rủi ro, để chuyên viên biết phần căn cứ đã
  được kiểm những gì. Văn bản "chưa có trong danh mục" thì chưa được kiểm.

## Số đo

**Bộ thử (35 hợp đồng, 106 dòng căn cứ)**: 66 văn bản được viện dẫn, cả 66 đều tra ra trong danh mục
(BLDS 2015 ×22, LTM 2005 ×19, BLLĐ 2019 ×13, Luật Bảo vệ dữ liệu cá nhân 2025 ×6, Luật BHXH 2024 ×5,
NĐ 98/2021 ×1). Hợp đồng thử chỉ viện dẫn văn bản đang áp dụng, và **không có báo nhầm** nào (0 đề
xuất `can_cu`). Các số của `review eval` không đổi: loại điều khoản 98,1%, rủi ro "thiếu" 47/48 và 1
báo nhầm.

**Bộ thử cài văn bản cũ**: trong mỗi văn bản được viện dẫn, thay văn bản đó bằng từng văn bản cũ mà nó
thay thế (vd "Bộ luật Dân sự số 91/2015/QH13" → "số 33/2005/QH11", "Luật Thương mại số 36/2005/QH11" →
"Luật Thương mại năm 1997"), rồi kiểm từng dòng:

| Số đo | Kết quả |
|---|---|
| Văn bản cũ cài vào | 99 |
| Tìm ra (đúng một đề xuất, mức rủi ro) | 99/99 |
| Đoạn sửa ghi đúng văn bản đang áp dụng ở đúng chỗ | 99/99 |
| Đoạn sửa trả về đúng dòng gốc | 86/99. 13 dòng gốc ghi thêm ngày ban hành ("… số 91/2015/QH13 ngày 24 tháng 11 năm 2015"), đoạn sửa chỉ ghi tên + số |
| Có nguyên văn câu bãi bỏ làm căn cứ | 40/99 (11 trong 24 văn bản cũ có `ended_by`) |

**Hợp đồng thật** (chỉ chấm, **không** chỉnh quy tắc hay danh mục theo kết quả này). 7 trong 11 hợp đồng
có lớp chữ được đọc tại máy, không gửi OCR. 4 hợp đồng có phần căn cứ, 3 trong số đó viện dẫn 15 văn
bản: 2 còn hiệu
lực, 4 hết hiệu lực một phần, 1 hết hiệu lực (NĐ 123/2020, báo đúng, không có đoạn sửa), 1 sai số hiệu,
7 chưa có trong danh mục. Có hai chỗ bỏ sót, cả hai **để nguyên**:
- Một dòng ghi "Luật Luật Giao dịch điện tử số 51/2005/QH11" (lặp chữ "Luật"). Tên không khớp nên dòng
  này thành "cần xem xét — số hiệu không khớp tên", không thành "hết hiệu lực". Luật Giao dịch điện tử
  2005 đã hết hiệu lực từ 01/7/2024.
- Danh mục chưa có các văn bản chuyên ngành mà hợp đồng thật viện dẫn, như viễn thông, công nghệ thông
  tin, đấu thầu. Ví dụ Luật Đấu thầu 2013 đã hết hiệu lực nhưng hiện là "chưa có trong danh mục". Đây
  là giới hạn về độ phủ, không phải lỗi đọc.

## Giới hạn

- Chỉ kiểm văn bản **có trong danh mục**. Danh mục tập trung vào luật của ba loại hợp đồng; văn bản
  chuyên ngành phải thêm tay (`cited_laws.yaml` + `corpus status`). Văn bản ngoài danh mục ghi "chưa có
  trong danh mục" để chuyên viên tự tra, không bị coi là đúng.
- Tình trạng vbpl.vn là ảnh chụp ngày chạy `corpus status` (ghi trong lời giải thích). Cần chạy lại
  định kỳ; bản triển khai không tự tải vbpl.vn khi rà soát.
- Chỉ kiểm phần căn cứ. Dẫn chiếu tới văn bản cũ **trong các Điều** ("theo Điều 38 Bộ luật Lao động
  2012…") chưa được kiểm. Hướng sửa chung của `CC-01` nhắc chuyên viên rà lại các Điều đó.
- Không biết hợp đồng cố ý viện dẫn văn bản cũ (vd giao dịch xác lập trước ngày luật mới có hiệu lực).
  Ghi chú của đoạn sửa nhắc giữ văn bản cũ trong trường hợp đó.

## Kiểm tra

```powershell
cd backend
pytest tests/test_legal_bases.py   # đọc dòng căn cứ, đề xuất, áp dụng khi duyệt, chép khi rà soát lại, kiểm danh mục
legal-agent knowledge validate     # danh mục khớp vbpl.vn, legal_sources.yaml; nguyên văn câu bãi bỏ
cd ../frontend; npm run test:e2e   # test "phần căn cứ viện dẫn văn bản hết hiệu lực…"
```
