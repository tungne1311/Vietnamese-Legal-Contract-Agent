# Rủi ro ngoài checklist (việc 5.5)

Checklist của X chỉ hỏi những rủi ro đã biết trước (89 câu). Hợp đồng thật có những điều khoản bất
lợi mà không câu nào hỏi tới. Bước `explore` của Agent tìm phần còn lại. Nó không tự kết luận: mọi đề
xuất của bước này là **"cần xem xét"**, kèm nguyên văn điều luật trong kho, để luật sư quyết định.

Code: [review/open_issues.py](../backend/src/legal_agent/review/open_issues.py). Cách chấm:
[review/open_eval.py](../backend/src/legal_agent/review/open_eval.py).

## Cách làm

```mermaid
flowchart LR
    verify["verify /<br/>verify_again"] --> explore
    subgraph explore["explore (việc 5.5)"]
        direction LR
        e1["1. LLM đọc từng nhóm Điều<br/>nêu vấn đề checklist chưa hỏi<br/>+ câu hỏi pháp lý"] --> e2["2. tìm điều luật<br/>bằng câu hỏi đó<br/>(hybrid, 8 điều)"]
        e2 --> e3["3. LLM đối chiếu<br/>giữ vấn đề có căn cứ"]
    end
    explore --> propose
```

1. **Nêu vấn đề.** Mỗi nhóm Điều / phụ lục (tối đa 12.000 ký tự) là một lần gọi LLM; các nhóm chạy
   song song. Với mỗi phần, LLM thấy danh sách câu checklist **đã hỏi** ở phần đó, và được dặn không
   nêu lại. Mỗi lần gọi trả tối đa 4 vấn đề, mỗi vấn đề gồm: đoạn trích nguyên văn, lý do, và một
   **câu hỏi pháp lý** viết bằng thuật ngữ của luật ("bên cung ứng dịch vụ có được đơn phương …
   không?"), gọi các bên theo vai trò, không có tên riêng.
   Code kiểm:
   - đoạn trích phải có nguyên văn trong hợp đồng;
   - vấn đề trùng đoạn với một đề xuất checklist đã có ở cùng Điều thì bỏ;
   - ký hiệu ẩn danh (`[BÊN_A_TÊN]`…) bị bỏ khỏi câu hỏi trước khi tìm.
2. **Tìm luật bằng câu hỏi pháp lý**, không bằng câu chữ của hợp đồng. Tìm hybrid (ý nghĩa + từ
   khóa), lọc theo loại hợp đồng, lấy 8 điều luật. Phụ lục của Nghị định bị bỏ vì không trích dẫn
   theo Điều được. Vì sao tìm bằng câu hỏi và vì sao lấy 8 điều: xem *Số đo*.
3. **Đối chiếu.** Mỗi vấn đề một lần gọi LLM, các lần chạy song song. LLM đọc nguyên văn 8 điều luật
   (đánh số [1]…[8]) và trả:
   - kết luận `can_xem_xet` hoặc `khong`;
   - điều luật làm căn cứ, chỉ được chọn theo số thứ tự trong danh sách (kèm số khoản nếu xác định
     được);
   - loại rủi ro: trái luật, bất lợi, mơ hồ, hoặc khó thực thi;
   - lời giải thích cho luật sư.

   Code chỉ giữ vấn đề có ít nhất một căn cứ hợp lệ. Mỗi căn cứ thành một mã của kho luật
   ("BLDS2015#D421.2"), và mã đó phải trích được nguyên văn. Khoản LLM chọn chỉ được nhận khi nằm
   trong đoạn luật đã đưa và có trong kho; không thì lấy cả Điều.

Kết quả là đề xuất của item **NC-01** (`check_method: ngoai_checklist`, loại điều khoản "Rủi ro ngoài
checklist"):

| Trường | Giá trị |
|---|---|
| Kết luận | Luôn "cần xem xét" |
| Mức độ | Trung bình, cố định trong checklist (LLM không tự đặt mức độ) |
| Loại rủi ro | LLM chọn cho từng vấn đề. "Trái luật" hiện nhãn "Có thể trái luật" như việc 5.3 |
| Căn cứ | Điều luật LLM chọn trong số đã tìm; nguyên văn hiển thị lấy từ kho, không do LLM viết |
| Đoạn sửa | Không có. Chưa có hướng sửa nào được X duyệt cho rủi ro này; hướng sửa chung của NC-01 nhắc luật sư cân nhắc bổ sung câu hỏi vào checklist |

Vấn đề bị bỏ được ghi vào `rejected`, kèm lý do ("trùng đoạn với đề xuất CH-23", "đã đối chiếu
luật: không cần xem xét", …), để xem lại và chỉnh câu lệnh.

**Rà soát bản sửa (việc 5.2).** NC-01 là câu hỏi theo từng phần, nên đề xuất ở phần không đổi được
chép sang cùng quyết định của luật sư. `explore` chỉ đọc các phần đã đổi. Câu lệnh của bước này nằm
trong dấu vân tay của lần rà soát: đổi câu lệnh, hoặc bật / tắt bước này, thì lần sau rà soát toàn bộ.

**Bảo mật.** Phần hợp đồng gửi cho LLM vẫn được ẩn danh như các bước khác. Ở chế độ mặc định, kho luật
để tìm kiếm được dựng **trong bộ nhớ của API** (`LCA_LEGAL_SOURCE=memory`): câu hỏi tra luật không
rời máy chủ, không cần Qdrant.

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LCA_OPEN_ISSUES` | `true` | `false`: bỏ bước này (chỉ hỏi checklist) |
| `LCA_LEGAL_SOURCE` | `memory` | `memory`: dựng kho từ `data/processed/legal/chunks.jsonl` và vector đã lưu đệm, mất khoảng 1,3 giây (thiếu vector của chunk nào thì báo lỗi, không nhúng lại lúc khởi động). `qdrant`: dùng collection `LCA_QDRANT_COLLECTION` (`legal-agent index build`) |

Đo lại cách A/B/C trên kho trong bộ nhớ ra đúng số đã ghi ngày 22/10 ([retrieval.md](retrieval.md)).
Ngày 21/10, Qdrant chạy riêng và Qdrant trong bộ nhớ cho kết quả gần như trùng (hybrid MRR 0,750 so
với 0,743).

## Số đo

### Tìm luật bằng câu gì (30/12/2026, không gọi LLM trừ cách D/E)

Bộ đề: 108 rủi ro nằm trong một Điều của hợp đồng thử, có căn cứ luật (238 căn cứ). Tìm hybrid, lọc
theo loại hợp đồng. "hit@k": % rủi ro có ít nhất một căn cứ đúng trong k kết quả đầu. Lệnh:
`legal-agent index eval --source contracts --query <cách> --memory`.

| Câu đưa vào tìm kiếm | tune hit@5 | tune hit@8 | tune MRR | holdout hit@5 | cả bộ hit@5 |
|---|---|---|---|---|---|
| A. Nguyên văn cả Điều | 58,0% | 68,1% | 0,366 | 59,0% | 58,3% |
| B. Tên Điều + câu chứa rủi ro | 71,0% | 78,3% | 0,569 | 74,4% | 72,2% |
| C. Câu chứa rủi ro + câu hỏi checklist (biết trước item đáp án) | 88,4% | 92,8% | 0,796 | 84,6% | 87,0% |
| **D. Câu hỏi pháp lý LLM viết** | **79,7%** | **87,0%** | 0,600 | 76,9% | **78,7%** |
| E. Như D, thêm câu chứa rủi ro | 76,8% | 85,5% | 0,628 | 79,5% | 77,8% |

Tune 69 rủi ro, holdout 39. Câu hỏi D/E do Claude Haiku 5.5 viết với đúng câu lệnh của bước nêu vấn
đề: 108 lần gọi, 0,039 USD, lưu đệm ở `data/processed/review/rewrites.json`.

Chọn theo phần tune:

- **Tìm bằng câu hỏi pháp lý (D)**, không kèm đoạn trích. D hơn E ở hit@5 và hit@8 trên tune; E chỉ
  hơn ở hạng 1, mà bước đối chiếu đọc cả danh sách nên hạng 1 không quan trọng. Câu tìm không chứa
  câu chữ của hợp đồng.
- **Lấy 8 điều luật, không thêm reranker.** Với 8 điều, D chứa căn cứ đúng ở 87,0% rủi ro trên tune,
  bằng cách C "biết trước câu hỏi". LLM ở bước đối chiếu đọc cả 8 điều, tức là tự xếp hạng lại.
  Reranker (`AITeamVN/Vietnamese_Reranker`, khoảng 2,3 GB) sẽ không lọt vào 4 GiB RAM của Cloud Run
  cùng mô hình nhúng. Chunk dài nhất của kho đúng 2.000 ký tự, nên 8 điều không phải cắt chữ nào.
- Khoảng cách còn lại so với C (79,7% so với 88,4% ở top 5) là phần LLM chưa nói đúng thuật ngữ của
  luật. Không chỉnh câu lệnh theo từng ca trượt ở đây, vì bộ đề này cũng là đáp án của bước đo
  đầu-cuối dưới đây.

### Đầu-cuối: ẩn item đáp án khỏi checklist

`legal-agent review eval-open --split tune` (GỌI LLM). Hợp đồng thử chỉ có nhãn là item checklist,
nên rủi ro "ngoài checklist" được dựng bằng cách **ẩn** item đáp án: với mỗi hợp đồng, bỏ mọi item
trong nhãn (và item `accept_also`) khỏi danh sách câu đã hỏi, rồi chạy explore và đối chiếu. Chỉ số:

- **Nêu đúng Điều / đúng câu**: explore nêu một vấn đề ở Điều của rủi ro đáp án / có đoạn trích trùng
  câu của nhãn.
- **Giữ sau khi tra luật**: như trên, tính trên đề xuất còn lại sau bước đối chiếu.
- **Căn cứ đúng**: đề xuất giữ lại có căn cứ cùng Điều luật với một căn cứ của item đáp án.
- **Ngoài nhãn**: đề xuất ở Điều không có rủi ro đáp án. Có thể là báo thừa, cũng có thể là rủi ro
  thật mà nhãn không ghi (nhãn chỉ ghi rủi ro của checklist). Trên 3 hợp đồng mẫu MAU-* (0 rủi ro),
  đề xuất gần như chắc là báo thừa.

**Chưa chạy** (30/12/2026): cần gọi LLM, ước tính khoảng 0,4 USD cho 24 hợp đồng của phần tune.

`review eval --llm` cũng chạy bước này: đề xuất NC-01 không được chấm theo nhãn, chỉ được đếm. Bảng
kết quả có thêm dòng "Ngoài checklist", kèm số rủi ro bị sót mà Điều của nó có đề xuất ngoài checklist.

## Giới hạn

- **Chỉ tìm được điều luật có trong kho** (10 văn bản, 2.292 chunk). Vấn đề thuộc văn bản chưa có (vd
  luật chuyên ngành) sẽ bị bỏ ở bước đối chiếu, vì không có căn cứ.
- **Mức độ cố định** (trung bình) cho mọi vấn đề ngoài checklist. Luật sư thấy rủi ro nào hay gặp thì
  nên đưa thành câu hỏi checklist, có mức độ và hướng sửa riêng.
- **Thêm thời gian và chi phí** cho mỗi lần rà soát: một đợt gọi song song để nêu vấn đề, một đợt để
  đối chiếu. Tắt được bằng `LCA_OPEN_ISSUES=false`.
