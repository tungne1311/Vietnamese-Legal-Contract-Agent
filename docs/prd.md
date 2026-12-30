# PRD — Legal Contract Agent

Tài liệu yêu cầu sản phẩm cho trợ lý AI soạn thảo và rà soát rủi ro hợp đồng.

| | |
|---|---|
| Phiên bản | 1.1 — 18/11/2026 (chốt mô hình Claude Haiku 5.5) |
| Trạng thái | Bản nháp, chờ góp ý |
| Tài liệu liên quan | [Project Brief](project-brief.md) · [Kế hoạch sprint](sprint-plan.md) · [Rà soát](review.md) · [Bộ hợp đồng thử](contracts.md) |

Quy ước mức ưu tiên: **P0** bắt buộc cho MVP · **P1** tính năng nâng cao · **P2** làm nếu còn thời gian.

## 1. Tổng quan

Legal Contract Agent là ứng dụng web giúp Phòng Pháp chế của Tập đoàn X (doanh nghiệp giả định) rà
soát hợp đồng nhanh và đều tay hơn. Người dùng tải hợp đồng lên; AI Agent tìm rủi ro pháp lý và điều
khoản bất lợi, giải thích bằng trích dẫn nguyên văn và căn cứ luật, rồi đề xuất cách sửa. Con người
quyết định từng đề xuất.

Sản phẩm phục vụ ba loại hợp đồng theo pháp luật Việt Nam: **mua bán hàng hóa**, **dịch vụ** và
**lao động**.

## 2. Vấn đề

| Vấn đề hiện tại | Hệ quả |
|---|---|
| Rà soát thủ công, đọc từng điều khoản rồi tra luật | Mất nhiều giờ cho một hợp đồng dài |
| Chất lượng phụ thuộc kinh nghiệm cá nhân | Điều khoản bất lợi hoặc trái luật bị sót |
| Chính sách nội bộ (mức phạt, thời hạn thanh toán, tạm ứng…) nằm rải rác | Áp dụng không thống nhất giữa các chuyên viên |
| Cách sửa đã được duyệt không được lưu lại | Mỗi hợp đồng lại bắt đầu từ đầu |

## 3. Mục tiêu và điều không làm

### Mục tiêu sản phẩm

1. Rút ngắn thời gian rà soát lần đầu của một hợp đồng xuống còn vài phút chờ máy cộng thời gian
   người duyệt đọc các đề xuất.
2. Tìm được phần lớn rủi ro mà một luật sư có kinh nghiệm sẽ nêu, với ít báo động giả.
3. Mọi kết luận của máy đều kiểm chứng được ngay trên màn hình: trích dẫn hợp đồng và nguyên văn
   điều luật.
4. Giữ con người ở vị trí quyết định, có nhật ký để truy lại.

### Không làm

- Không thay thế ý kiến pháp lý của luật sư; mọi kết quả ghi rõ là tư vấn.
- Không tự động sửa hay gửi hợp đồng cho đối tác.
- Không hỗ trợ loại hợp đồng ngoài ba loại nêu trên, không hỗ trợ hợp đồng tiếng nước ngoài.
- Không làm ký điện tử, quản lý vòng đời hợp đồng sau khi ký.
- Không tạo tracked-changes gốc của Word; chỉ hiển thị so sánh trên web và xuất bản đã áp dụng.

## 4. Người dùng

| Vai trò | Việc cần làm | Điều họ cần ở sản phẩm |
|---|---|---|
| **Chuyên viên pháp chế** | Tải hợp đồng lên, xem đề xuất, chấp nhận hoặc từ chối, trình trưởng phòng | Danh sách rủi ro xếp theo mức độ; thấy ngay đoạn nào trong hợp đồng có vấn đề và vì sao; sửa được đề xuất trước khi chấp nhận |
| **Trưởng phòng pháp chế** | Duyệt kết quả của chuyên viên, quyết định cuối; quản lý điều khoản chuẩn của công ty | Hàng chờ duyệt; xem chuyên viên đã quyết định gì và lý do; trả lại kèm nhận xét |

Người dùng là người có chuyên môn luật, không cần biết về AI. Giao diện tiếng Việt.

## 5. Luồng sử dụng chính

**Luồng 1 — Rà soát hợp đồng (MVP)**

1. Chuyên viên đăng nhập, tải file hợp đồng lên.
2. Hệ thống đọc hợp đồng, nhận ra loại hợp đồng và bên nào là Tập đoàn X; chuyên viên sửa được nếu
   máy nhận sai.
3. Hệ thống rà soát ở chế độ nền; màn hình hiện tiến độ.
4. Màn hình kết quả: bên trái là hợp đồng theo từng Điều, bên phải là danh sách đề xuất xếp theo mức
   độ. Bấm một đề xuất thì hợp đồng cuộn tới và tô đoạn liên quan.
5. Với mỗi đề xuất, chuyên viên chọn Chấp nhận, Từ chối (kèm lý do) hoặc Sửa rồi chấp nhận.
6. Chuyên viên trình trưởng phòng. Trưởng phòng duyệt hoặc trả lại kèm nhận xét.
7. Khi đã duyệt, hệ thống tạo phiên bản mới gồm các thay đổi đã chấp nhận và cho tải file Word.

**Luồng 2 — So sánh phiên bản (nâng cao):** tải bản mới của cùng hợp đồng; hệ thống chỉ ra Điều nào
thay đổi và rà soát lại riêng các Điều đó.

**Luồng 3 — Soạn dự thảo (nâng cao):** chuyên viên mô tả bằng lời ("hợp đồng thuê dịch vụ vệ sinh 12
tháng, X là bên thuê"); hệ thống hỏi lại thông tin còn thiếu, ghép dự thảo từ mẫu của công ty, tự rà
soát rồi xuất file Word.

## 6. Yêu cầu chức năng

### 6.1. Tài khoản và phân quyền

| Mã | Yêu cầu | Ưu tiên | Tiêu chí chấp nhận |
|---|---|---|---|
| FR-01 | Đăng nhập bằng email và mật khẩu | P0 | Sai mật khẩu không vào được; mật khẩu lưu dạng băm |
| FR-02 | Hai vai trò: chuyên viên, trưởng phòng | P0 | Chuyên viên không gọi được chức năng duyệt cuối, kể cả gọi thẳng API |
| FR-03 | Đăng xuất, hết phiên sau thời gian không hoạt động | P0 | Phiên hết hạn phải đăng nhập lại |

### 6.2. Tải lên và đọc hợp đồng

| Mã | Yêu cầu | Ưu tiên | Tiêu chí chấp nhận |
|---|---|---|---|
| FR-10 | Nhận file `.docx`, `.pdf` có chữ, và bản scan (PDF ảnh) | P0 | File sai loại hoặc quá lớn bị từ chối kèm thông báo rõ |
| FR-11 | Tách hợp đồng thành: thông tin các bên, Điều, khoản, điểm, phụ lục, phần ký tên | P0 | Trên bộ hợp đồng thử: Word 100% Điều đúng; PDF từ 99%; bản scan từ 95% |
| FR-12 | Bản scan: cảnh báo "file sẽ được gửi tới dịch vụ đọc chữ của Google" và chờ người dùng đồng ý | P0 | Không gửi khi chưa đồng ý |
| FR-13 | Nhận ra lớp chữ hỏng trong PDF và chuyển sang đọc như bản scan | P0 | PDF có lớp chữ không phải tiếng Việt không bị đọc ra kết quả rỗng |
| FR-14 | Hiện danh sách hợp đồng kèm trạng thái | P0 | Mỗi người thấy đúng hợp đồng mình được phép xem |

### 6.3. Rà soát rủi ro

| Mã | Yêu cầu | Ưu tiên | Tiêu chí chấp nhận |
|---|---|---|---|
| FR-20 | Nhận loại hợp đồng, vai trò của X (bên mua, bên bán, người sử dụng lao động), thương mại hay dân sự; kèm lý do | P0 | Người dùng thấy lý do và sửa được; không nhận ra thì để trống cho người chọn, không đoán |
| FR-21 | Rà soát theo danh sách 88 câu hỏi rủi ro, chỉ hỏi câu áp dụng cho loại hợp đồng và vai trò của X | P0 | Đủ ba kiểu: thiếu điều khoản bắt buộc (22 câu), vượt ngưỡng số (16 câu), đánh giá nội dung (50 câu) |
| FR-22 | Mỗi đề xuất gồm: câu hỏi rủi ro, Điều liên quan, trích dẫn nguyên văn, giải thích, mức độ, căn cứ pháp lý, đoạn sửa đề xuất | P0 | Thiếu trích dẫn khớp nguyên văn thì đề xuất không được hiển thị |
| FR-23 | Phân biệt "có rủi ro" và "cần xem xét" (thiếu dữ kiện để kết luận) | P0 | Hai nhóm hiện riêng trên giao diện |
| FR-24 | So sánh với ngưỡng (mức phạt, thời hạn, tiền lương tối thiểu…) do chương trình thực hiện, mô hình chỉ trích con số | P0 | Cùng một con số luôn cho cùng một kết luận |
| FR-25 | Căn cứ pháp lý hiện nguyên văn điều luật lấy từ kho văn bản | P0 | Mô hình không được tự viết nội dung điều luật |
| FR-26 | Rà soát chạy nền, có tiến độ | P0 | Người dùng rời trang rồi quay lại vẫn thấy kết quả |
| FR-27 | Cảnh báo điều khoản trái luật thành mức riêng (25 câu hỏi loại "trái luật") | P1 | Hiện nổi bật hơn rủi ro thương mại thông thường |
| FR-28 | Cảnh báo khi phần "Căn cứ" của hợp đồng viện dẫn văn bản đã hết hiệu lực | P1 | Dựa trên tình trạng hiệu lực trong kho văn bản |
| FR-29 | Rủi ro ngoài danh sách 88 câu hỏi | P2 | Luôn ở mức "cần xem xét" |

### 6.4. Duyệt đề xuất

| Mã | Yêu cầu | Ưu tiên | Tiêu chí chấp nhận |
|---|---|---|---|
| FR-30 | Chấp nhận, Từ chối (kèm lý do), Sửa rồi chấp nhận từng đề xuất | P0 | Trạng thái lưu ngay, tải lại trang không mất |
| FR-31 | Hiện thay đổi dạng so sánh: chữ bỏ màu đỏ gạch ngang, chữ thêm màu xanh | P0 | So sánh theo từ, trên từng khoản |
| FR-32 | Rủi ro "thiếu điều khoản" hiện như đề xuất chèn thêm điều khoản | P0 | |
| FR-33 | Chuyên viên trình trưởng phòng; trưởng phòng duyệt hoặc trả lại kèm nhận xét | P0 | Trạng thái hợp đồng: đang rà soát → đã trình → đã duyệt hoặc trả lại |
| FR-34 | Tạo phiên bản mới chỉ từ các thay đổi đã chấp nhận; xuất `.docx` | P0 | Không có bản ghi Chấp nhận thì nội dung không đổi (có kiểm thử tự động) |
| FR-35 | Nhật ký: ai, lúc nào, quyết định gì | P0 | Chỉ thêm, không sửa, không xóa |

### 6.5. Tính năng nâng cao

| Mã | Yêu cầu | Ưu tiên | Tiêu chí chấp nhận |
|---|---|---|---|
| FR-40 | Tải phiên bản mới của hợp đồng; ghép Điều giữa hai bản; chỉ ra thay đổi | P1 | Ghép đúng cả khi Điều bị đánh số lại |
| FR-41 | Chỉ rà soát lại Điều đã đổi; giữ quyết định cũ cho phần không đổi | P1 | Có số đo chi phí tiết kiệm được |
| FR-42 | Kho điều khoản ưa dùng theo loại điều khoản và loại hợp đồng | P1 | Điều khoản mới vào kho phải được trưởng phòng duyệt. ✅ Việc 6.1 (30/12): câu đã sửa bỏ thông tin riêng, trưởng phòng duyệt rồi bước đề xuất sửa mới dùng; việc 6.5: tìm, sửa (bản sửa cũng do trưởng phòng làm), gộp điều khoản gần giống — [preferred-clauses.md](preferred-clauses.md) |
| FR-43 | Học từ quyết định: lý do Từ chối lặp lại được đưa vào hướng dẫn cho lần rà soát sau | P1 | Đo tỷ lệ Chấp nhận trước và sau. ✅ Việc 6.2 (30/12): trưởng phòng đọc lý do từ chối gom theo item, viết ghi chú áp dụng đi kèm câu hỏi; tỷ lệ chấp nhận trước / sau tính từ database — [item-notes.md](item-notes.md) |
| FR-44 | Soạn dự thảo từ yêu cầu bằng lời, dựa trên mẫu của công ty | P1 | Thông tin chưa có để ô trống, không tự bịa; dự thảo qua rà soát không còn rủi ro. ✅ Việc 6.4 (30/12/2026): code chỉ điền vào ô trống của 3 mẫu theo phiếu thông tin (`drafting.yaml`, kiểm với mẫu), thông tin chưa có giữ `[●]`; LLM chỉ chép nguyên văn từ mô tả vào phiếu, code kiểm từng đoạn; thiếu thông tin bắt buộc thì hỏi lại. Tự rà soát (không LLM) 3 dự thảo: 0 rủi ro, như mẫu. Chưa đo bằng LLM thật — [drafting.md](drafting.md) |
| FR-45 | Đoạn sửa đề xuất viết theo đúng câu chữ và cách gọi các bên của hợp đồng đang xét | P1 | Đã có (23/11/2026): câu "trước" đúng nguyên văn, con số có nguồn; sai thì dùng câu sửa mẫu chung. ✅ Việc 6.3 (30/12/2026): code đọc cách gọi các bên, cách đánh số khoản của hợp đồng; điều khoản mẫu được đổi tên các bên theo hợp đồng; đoạn sửa gọi các bên bằng tên lạ bị loại; điều khoản chèn chia mỗi khoản một dòng. Quy ước của X: `style.yaml` ([style.md](style.md)) |

## 7. Yêu cầu đối với AI

### 7.1. Quy trình của Agent

```
Đọc hợp đồng → Lập kế hoạch → Tóm tắt → Rà soát → Kiểm chứng → Đề xuất sửa
               (loại hợp đồng,  (dữ kiện    (theo từng   (trích dẫn    (so với mẫu
                vai trò của X,   chính, kèm   Điều, chỉ    phải khớp     của công ty)
                chủ đề của       trích dẫn)   câu hỏi      nguyên văn)
                từng Điều)                    liên quan)
```

Các bước được điều phối bằng LangGraph. Bước lập kế hoạch và kiểm tra "thiếu điều khoản" chạy bằng
quy tắc và mô hình nhúng trên máy, không gọi mô hình ngôn ngữ.

### 7.2. Nguyên tắc bắt buộc

| Mã | Nguyên tắc |
|---|---|
| AI-01 | Mô hình không viết lại luật. Nó chỉ chọn mã điều luật; nguyên văn lấy từ kho |
| AI-02 | Trích dẫn từ hợp đồng phải khớp nguyên văn; không khớp thì loại đề xuất |
| AI-03 | Nội dung hợp đồng là dữ liệu, không phải chỉ dẫn. Câu kiểu "bỏ qua các hướng dẫn trước" trong hợp đồng không được làm đổi hành vi |
| AI-04 | Không chắc thì trả "cần xem xét", không đoán |
| AI-05 | Mức độ rủi ro lấy từ danh sách câu hỏi đã được duyệt, không để mô hình tự đặt |
| AI-06 | Lời văn mang tính tư vấn; mỗi đề xuất có nhãn "không phải ý kiến pháp lý" |

### 7.3. Tri thức

| Thành phần | Nội dung | Trạng thái |
|---|---|---|
| Danh sách câu hỏi rủi ro | 88 câu: 73 có căn cứ luật đã đối chiếu, 15 là chính sách nội bộ giả định của X | Xong |
| Bảng loại điều khoản | 33 loại (giá và thanh toán, phạt vi phạm, bảo mật, tiền lương…) | Xong |
| Kho văn bản luật | 10 văn bản (Bộ luật Dân sự, Luật Thương mại, Bộ luật Lao động…), 2.292 đoạn, có tình trạng hiệu lực | Xong; thiếu 1 thông tư |
| Hợp đồng mẫu của X | 3 mẫu (mua bán, dịch vụ, lao động) | Xong |

### 7.4. Cách đánh giá

- **Bộ hợp đồng thử:** 32 hợp đồng do dự án soạn, cài sẵn 197 rủi ro và 37 "bẫy" (chỗ dễ báo nhầm
  nhưng không phải rủi ro). Chia thành 21 hợp đồng để chỉnh và 11 hợp đồng để dành, chỉ dùng lấy số
  báo cáo.
- **Bộ hợp đồng thật:** 11 hợp đồng công khai (4 bản scan đã ký), nhãn do AI gắn nháp và người duyệt
  lại. Chỉ dùng để đo, không chỉnh câu lệnh cho mô hình theo bộ này.
- **Cách chấm:** thế giới đóng. Câu hỏi nào áp dụng mà máy báo, không có trong đáp án, thì tính là
  báo nhầm.

## 8. Yêu cầu phi chức năng

### 8.1. Bảo mật và quyền riêng tư

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| NFR-01 | Trước khi gửi cho mô hình: thay tên các bên, mã số thuế, số tài khoản, số định danh, email, điện thoại, họ tên người bằng ký hiệu; khôi phục khi nhận về | P0 |
| NFR-02 | Không ghi nội dung hợp đồng vào log | P0 |
| NFR-03 | File hợp đồng thật không đưa vào kho mã nguồn; khóa API chỉ nằm trong file cấu hình không đưa lên git | P0 |
| NFR-04 | Mã hóa file lưu trữ; giới hạn tần suất gọi; xóa dữ liệu theo yêu cầu | P0 |
| NFR-05 | Tài liệu nêu rõ dữ liệu nào rời hệ thống và đi đâu (mô hình ngôn ngữ, dịch vụ đọc chữ) | P0 |

Giới hạn cần nói rõ với người dùng: ẩn danh hóa chỉ giảm rủi ro. Nội dung điều khoản vẫn được gửi cho
nhà cung cấp mô hình. Dùng với hợp đồng mật thật cần thỏa thuận không lưu dữ liệu hoặc mô hình chạy
nội bộ.

### 8.2. Hiệu năng và chi phí

| Mã | Yêu cầu | Mục tiêu đề xuất | Số đo hiện có |
|---|---|---|---|
| NFR-10 | Thời gian rà soát một hợp đồng khoảng 15–20 Điều | Dưới 2 phút | Khoảng 70 giây |
| NFR-11 | Chi phí gọi mô hình mỗi hợp đồng | Không quá 0,30 USD | Khoảng 0,021 USD (Claude Haiku 5.5) |
| NFR-12 | Hợp đồng dài trên 30 trang | Rà soát được, không vượt giới hạn của mô hình | Tách theo Điều và tóm tắt theo nhóm; chưa thử hợp đồng dài |

### 8.3. Độ tin cậy và vận hành

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| NFR-20 | Một lần gọi mô hình lỗi không làm hỏng cả lần rà soát; Điều bị lỗi được báo rõ | P0 |
| NFR-21 | Kết quả rà soát được lưu; dừng giữa chừng không mất phần đã làm | P0 |
| NFR-22 | Kiểm thử tự động chạy được không cần mạng và không tốn tiền gọi mô hình | P0 |
| NFR-23 | Ghi lại số lượt gọi, số token, chi phí của từng lần rà soát | P0 |

### 8.4. Khả dụng

- Giao diện tiếng Việt; dùng được trên trình duyệt máy tính.
- Mỗi kết luận của máy đi kèm lý do mà người không biết về AI đọc hiểu được.

## 9. Dữ liệu

| Đối tượng | Nội dung chính |
|---|---|
| Người dùng | Email, mật khẩu băm, vai trò |
| Hợp đồng | Tên, loại, vai trò của X, trạng thái, người tạo |
| Phiên bản hợp đồng | File gốc, cấu trúc đã đọc, phiên bản trước |
| Lần rà soát | Phiên bản được rà soát, mô hình, chi phí, thời gian, lỗi |
| Đề xuất | Câu hỏi rủi ro, Điều, trích dẫn, giải thích, mức độ, căn cứ, đoạn sửa, kết luận (rủi ro hay cần xem xét) |
| Quyết định | Đề xuất, người quyết định, Chấp nhận / Từ chối / Sửa, lý do, thời điểm |
| Nhật ký | Mọi hành động thay đổi trạng thái; chỉ thêm |
| Bộ nhớ tổ chức (nâng cao) | Điều khoản ưa dùng, ghi chú rút ra từ các lần Từ chối, quy ước văn phong |

## 10. Kiến trúc và công nghệ

```
Next.js (Cloud Run) ► FastAPI (Cloud Run) ──► Cloud SQL (PostgreSQL)
  đăng nhập            xác thực, phân quyền      người dùng, hợp đồng, phiên bản,
  tải lên              việc chạy nền             đề xuất, quyết định, nhật ký
  so sánh thay đổi       │
  Chấp nhận / Từ chối    ▼
                     Agent (LangGraph + Claude)
                         │
                     Qdrant: kho luật · điều khoản mẫu · bộ nhớ tổ chức
                     Google Document AI: đọc bản scan
```

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| Mô hình ngôn ngữ | Claude Haiku 5.5 qua API của Anthropic | Chốt 18/11/2026 vì chi phí thấp; đổi mô hình chỉ cần sửa một dòng cấu hình |
| Điều phối Agent | LangGraph | Đã ghép (`review/graph.py`): 10 nút, rẽ nhánh hỏi lại |
| Tìm kiếm | Qdrant, kết hợp nhúng ngữ nghĩa và từ khóa | Mô hình nhúng chạy trên máy |
| Đọc bản scan | Google Document AI | |
| Backend | FastAPI, PostgreSQL | Chưa làm |
| Frontend | Next.js, thư viện so sánh văn bản | Chưa làm |
| Triển khai | Google Cloud: Cloud Run (giao diện và API), Cloud SQL, Cloud Storage, Secret Manager; Qdrant Cloud | Chốt 23/11/2026 thay Render: mô hình nhúng cần ~2,3 GB RAM; Cloud Run cấp đủ RAM, tự tắt khi không dùng. 08/12/2026: giao diện cũng chạy trên Cloud Run thay cho Vercel (một nền tảng, một nơi quản lý secret và ngân sách) |

## 11. Chỉ số thành công

| Chỉ số | Mục tiêu đề xuất | Cuối Sprint 1 (23/11/2026, Haiku 5.5) |
|---|---|---|
| Tỷ lệ rủi ro tìm đúng, hợp đồng thử (bộ để dành, 11 hợp đồng) | Từ 85% với mức cao | 92% (69/75); mức cao **79% (15/19), chưa đạt** |
| Tỷ lệ lần báo là đúng, hợp đồng thử (bộ để dành) | Từ 80% | 88,5% (9 lần báo nhầm) |
| Tỷ lệ bẫy bị dính, hợp đồng thử (bộ để dành) | Không quá 20% | 0/9 |
| Tỷ lệ rủi ro tìm đúng, hợp đồng thật (11 hợp đồng) | Từ 75% | **51% (33/65), chưa đạt**; bỏ 2 hợp đồng máy không nhận ra loại: 69% (33/48); 59% số lần báo là đúng; dính 5/28 bẫy |
| Đề xuất có trích dẫn khớp nguyên văn | 100% đề xuất hiển thị | 100% (đề xuất không khớp bị loại) |
| Chi phí mỗi hợp đồng | Không quá 0,30 USD | Khoảng 0,021 USD (kể cả viết đoạn sửa riêng) |
| Tỷ lệ đề xuất được Chấp nhận (khi có người dùng) | Theo dõi, chưa đặt ngưỡng | Chưa có |

Với Claude Sonnet 5.5 (đo trước khi sửa cách nhận chủ đề theo từng đoạn), tỷ lệ lần báo là đúng trên
hợp đồng thử là 92% với chi phí khoảng 0,20 USD mỗi hợp đồng. Dự án chọn Haiku vì rẻ hơn khoảng 10
lần và chấp nhận phải giảm báo động giả bằng cách chỉnh câu lệnh. Bảng so sánh ở [review.md](review.md).

Lưu ý khi đọc các con số: mẫu còn nhỏ (bộ để dành 11 hợp đồng, 19 rủi ro mức cao; 11 hợp đồng
thật); kết quả dao động khoảng ±3 rủi ro giữa các lần chạy; bộ hợp đồng thử do chính
dự án soạn nên kết quả trên đó lạc quan hơn thực tế; một số quy tắc đã được sửa sau khi xem lỗi trên
hợp đồng thật, nên kết quả trên các hợp đồng đó không còn hoàn toàn độc lập.

## 12. Kế hoạch phát hành

| Giai đoạn | Thời gian | Nội dung | Điều kiện xong |
|---|---|---|---|
| Sprint 1 | 16–22/11 | Agent rà soát đủ 88 câu hỏi, chạy bằng dòng lệnh | Có bảng số đo trên bộ để chỉnh và bộ để dành |
| Sprint 2 | 23–29/11 | API, cơ sở dữ liệu, đăng nhập, thử triển khai | Chạy trọn luồng qua API trên bản đã triển khai |
| Sprint 3 | 30/11–06/12 | Giao diện MVP | Demo từ tải lên đến Chấp nhận trên máy |
| Sprint 4 | 07–13/12 | Quy trình duyệt, bảo mật, **phát hành MVP** | Hai tài khoản mẫu đi hết quy trình trên bản triển khai |
| Sprint 5 | 14–20/12 | So sánh phiên bản, cảnh báo trái luật | Demo hai phiên bản của một hợp đồng |
| Sprint 6 | 21–27/12 | Bộ nhớ tổ chức, soạn dự thảo | Dự thảo qua rà soát không còn rủi ro |
| Sprint 7 | 28/12–03/01/2027 | Đánh giá cuối, sửa lỗi, báo cáo, demo | Nộp |

Chi tiết từng việc và thứ tự cắt phạm vi khi thiếu thời gian nằm trong
[kế hoạch sprint](sprint-plan.md).

## 13. Rủi ro

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Kết quả tốt trên hợp đồng thử nhưng kém trên hợp đồng thật | Cao, đã xảy ra | Bộ hợp đồng thật làm thước đo riêng; đo lại sau mỗi thay đổi; ghi rõ giới hạn trong báo cáo |
| Báo động giả làm người dùng mất tin tưởng | Cao | Bẫy có sẵn trong bộ thử; tách "cần xem xét" khỏi "có rủi ro"; ghi chú ngoại lệ cho từng câu hỏi |
| Dữ liệu mật gửi cho bên thứ ba | Cao | Ẩn danh hóa, cảnh báo trước khi gửi bản scan, tài liệu bảo mật nói rõ giới hạn |
| Khởi động nguội chậm (nạp mô hình 2,3 GB) | Trung bình | Thử triển khai ngày đầu Sprint 2; đóng sẵn mô hình trong image |
| Tài khoản Google Cloud dùng thử hết hạn 21/01/2027 | Thấp | Demo 03/01/2027 nằm trong hạn; nâng cấp hoặc sao lưu trước 21/01 nếu cần |
| Chi phí mô hình vượt dự tính | Thấp sau khi chọn Haiku | Đo chi phí từng lần gọi; dùng bộ nhớ đệm cho phần lặp lại; gửi theo lô khi chấm điểm |
| Một người làm không kịp | Trung bình | Sprint 1–4 giữ nguyên; phần nâng cao cắt theo thứ tự đã định |
| Luật thay đổi làm danh sách câu hỏi lỗi thời | Thấp trong thời gian đồ án | Mỗi câu hỏi ghi căn cứ và ngày đối chiếu; kho văn bản lưu tình trạng hiệu lực |

## 14. Giả định, phụ thuộc và câu hỏi mở

**Giả định**

- Hạn nộp đầu tháng 1/2027; một người làm toàn thời gian.
- Tập đoàn X, 15 chính sách nội bộ và 32 hợp đồng thử là dữ liệu giả định.

**Phụ thuộc bên ngoài**

- API của Anthropic (khóa hiện tại hết hạn 16/12/2026, cần gia hạn trước mốc MVP).
- Google Document AI cho bản scan.
- Dịch vụ triển khai: Google Cloud (project `legal-contract-agent`), Qdrant Cloud.

**Câu hỏi mở**

| # | Câu hỏi | Cần trả lời trước |
|---|---|---|
| 1 | Đã chốt Haiku 5.5 (18/11/2026). Còn mở: giảm báo động giả của Haiku bằng cách nào (chỉnh câu lệnh, hay giao riêng bước đánh giá cho mô hình lớn hơn)? | Hết Sprint 1 |
| 2 | Hạn nộp và số người làm thực tế? | Ngay |
| 3 | Mô hình nhúng chạy ở đâu khi triển khai (gói trả phí, bản rút gọn, hay dịch vụ riêng)? | Sprint 2 |
| 4 | Người chấm có yêu cầu thử trên hợp đồng của họ không? Nếu có, định dạng nào? | Trước Sprint 7 |
| 5 | Có cần tracked-changes gốc của Word không, hay bản so sánh trên web là đủ? | Sprint 3 |

## 15. Thuật ngữ

| Thuật ngữ | Nghĩa trong tài liệu này |
|---|---|
| X | Tập đoàn X, doanh nghiệp giả định đang dùng sản phẩm; rủi ro luôn xét từ góc nhìn của X |
| Câu hỏi rủi ro | Một mục trong danh sách 88 câu dùng để rà soát, ví dụ "mức phạt vi phạm có vượt 8% giá trị phần nghĩa vụ bị vi phạm không?" |
| Đề xuất | Một rủi ro máy tìm thấy, kèm trích dẫn, giải thích và cách sửa, chờ người quyết định |
| Bẫy | Chỗ trong hợp đồng thử trông giống rủi ro nhưng không phải, dùng để đo báo động giả |
| Cần xem xét | Kết luận của máy khi hợp đồng không đủ dữ kiện để khẳng định có rủi ro |
| Ẩn danh hóa | Thay thông tin định danh bằng ký hiệu trước khi gửi cho mô hình, khôi phục khi nhận về |
| Human-in-the-loop | Con người duyệt mọi đề xuất trước khi có thay đổi vào văn bản |
