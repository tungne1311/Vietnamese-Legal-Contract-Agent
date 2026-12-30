# ruff: noqa: E501 — câu chữ hợp đồng và dòng bảng để nguyên một dòng cho dễ đọc, dễ sửa
"""Sinh hợp đồng thử DÀI (trên 30 trang) để thử bộ đọc, OCR, giao diện và thời gian rà soát (việc 7.3).

Nền là hợp đồng thử HD-MB-03 (thiết bị bếp căng tin cho X, 19 Điều, giữ nguyên các rủi ro đã cài).
Script thêm 12 Điều về lắp đặt, tài liệu, đào tạo, bảo trì, phụ tùng, sửa chữa, nhân sự, an toàn,
môi trường, bảo hiểm, thay đổi khối lượng, giám sát (viết trung tính, KHÔNG cài thêm rủi ro) sau
Điều 7, đánh số lại các Điều 8–19 cũ thành 20–31 (kể cả số khoản và chỗ dẫn chiếu "khoản 16.2"),
và thêm 7 phụ lục dài (đặc tính kỹ thuật, phụ tùng, lịch bảo trì, bảng kiểm nghiệm thu, mức dịch vụ
sửa chữa, nhân sự, biểu mẫu). Dữ liệu GIẢ ĐỊNH; bảng sinh theo seed cố định nên lần nào chạy cũng ra
cùng một file.

Kết quả: data/contracts/long/HD-MB-DAI.yaml — để riêng, không thuộc bộ 35 hợp đồng mẫu/thử
(không vào splits, không vào bộ xếp loại, không đổi số đo cũ).

    python scripts/make_long_contract.py
"""

import random
import re
import sys

import yaml

from legal_agent.config import get_settings
from legal_agent.contracts.loader import LONG_DIR, TEST_DIR, load_contract
from legal_agent.contracts.models import Appendix, ContractArticle, ContractDoc, Table
from legal_agent.contracts.validation import validate_contracts
from legal_agent.knowledge import load_knowledge

SOURCE = "HD-MB-03"
DOC_ID = "HD-MB-DAI"
OLD_NUMBER = "58/2026/HĐMB/X-PT"
NEW_NUMBER = "64/2026/HĐMB/X-PT"
INSERT_AFTER = 7  # chèn Điều mới sau Điều 7; Điều 8–19 cũ thành 20–31

NEW_ARTICLES: list[tuple[str, list[str], list[str]]] = [
    (
        "Lắp đặt, đấu nối và chạy thử",
        ["giao_nhan_tien_do", "nghiem_thu"],
        [
            "Bên B lắp đặt Hàng hóa tại địa điểm giao hàng nêu tại khoản 4.2, bao gồm: định vị thiết bị theo bản vẽ mặt bằng bếp đã được Bên A phê duyệt; đấu nối điện, gas, nước cấp, nước thải và hệ thống hút khói; cung cấp vật tư phụ cần thiết cho việc lắp đặt.",
            "Thời hạn lắp đặt và chạy thử là 10 ngày kể từ ngày ký Biên bản giao nhận. Bên B lập kế hoạch lắp đặt chi tiết gửi Bên A trước ít nhất 05 ngày làm việc; việc thi công ngoài giờ hành chính phải được Bên A chấp thuận để không ảnh hưởng hoạt động của căng tin.",
            "Bên B chạy thử từng thiết bị và chạy thử liên động toàn bộ bếp với điện, gas, nước thực tế theo quy trình tại Phụ lục 05. Chi phí năng lượng, nguyên liệu dùng cho chạy thử do Bên B chịu, trừ khi hai Bên thỏa thuận khác bằng văn bản.",
            "Bên B chịu trách nhiệm sửa chữa, hoàn trả nguyên trạng các hư hỏng đối với công trình, thiết bị hiện có của Bên A do việc lắp đặt gây ra.",
            "Việc lắp đặt và chạy thử chỉ được coi là hoàn thành khi hai Bên ký Biên bản nghiệm thu theo Điều 5 và mẫu tại Phụ lục 08.",
        ],
    ),
    (
        "Hồ sơ, tài liệu kỹ thuật",
        ["doi_tuong"],
        [
            "Cùng với Hàng hóa, Bên B bàn giao cho Bên A: hướng dẫn sử dụng, hướng dẫn vận hành an toàn và hướng dẫn bảo dưỡng bằng tiếng Việt; catalogue và thông số kỹ thuật của nhà sản xuất; bản vẽ lắp đặt hoàn công; phiếu bảo hành; C/O, C/Q theo khoản 2.2.",
            "Tài liệu bằng tiếng nước ngoài phải kèm bản dịch tiếng Việt. Bản dịch do Bên B cung cấp được dùng để vận hành nhưng không làm giảm nghĩa vụ của Bên B theo tiêu chuẩn của nhà sản xuất.",
            "Bên A được sao chụp, sử dụng các tài liệu này cho mục đích vận hành, bảo trì Hàng hóa, kể cả giao cho nhà cung cấp dịch vụ khác sau khi hết thời hạn bảo trì theo Điều 11.",
            "Thiếu tài liệu theo khoản 9.1 là căn cứ để Bên A chưa ký Biên bản nghiệm thu.",
        ],
    ),
    (
        "Đào tạo và hướng dẫn vận hành",
        ["quyen_nghia_vu"],
        [
            "Bên B tổ chức đào tạo miễn phí cho tối đa 15 nhân viên bếp và 03 nhân viên kỹ thuật của Bên A về vận hành, vệ sinh, xử lý sự cố đơn giản và an toàn khi sử dụng Hàng hóa.",
            "Thời lượng đào tạo tối thiểu 02 buổi (mỗi buổi 04 giờ) đối với nhân viên bếp và 01 buổi chuyên sâu đối với nhân viên kỹ thuật, tổ chức tại địa điểm giao hàng trong thời gian chạy thử.",
            "Người hướng dẫn của Bên B phải có kinh nghiệm vận hành thiết bị cùng loại tối thiểu 02 năm; riêng lò hấp nướng đa năng và máy rửa bát phải do kỹ thuật viên được nhà sản xuất chứng nhận hướng dẫn.",
            "Kết thúc đào tạo, hai Bên ký biên bản xác nhận danh sách học viên và nội dung đào tạo. Trong 06 tháng đầu sử dụng, Bên B hướng dẫn bổ sung qua điện thoại hoặc tại chỗ khi Bên A yêu cầu, không tính phí.",
        ],
    ),
    (
        "Bảo trì định kỳ",
        ["chat_luong_bao_hanh"],
        [
            "Trong thời hạn bảo hành theo khoản 6.2, Bên B thực hiện bảo trì định kỳ theo kế hoạch tại Phụ lục 04; chi phí bảo trì định kỳ trong thời hạn này đã bao gồm trong giá Hợp đồng.",
            "Sau khi hết thời hạn bảo hành, theo yêu cầu bằng văn bản của Bên A, Bên B tiếp tục bảo trì định kỳ trong 24 tháng với phí bảo trì 3.500.000 VNĐ/lượt (đã gồm GTGT), không bao gồm phụ tùng thay thế. Bên A không có nghĩa vụ phải sử dụng dịch vụ bảo trì của Bên B sau thời hạn bảo hành.",
            "Mỗi lượt bảo trì, Bên B kiểm tra, vệ sinh, hiệu chỉnh thiết bị theo hạng mục tại Phụ lục 04 và lập biên bản bảo trì theo mẫu tại Phụ lục 08, nêu rõ tình trạng thiết bị, khuyến nghị và phụ tùng cần thay thế.",
            "Lịch bảo trì cụ thể được thống nhất trước ít nhất 05 ngày làm việc, ưu tiên thực hiện vào thứ Bảy hoặc ngoài giờ phục vụ của căng tin.",
        ],
    ),
    (
        "Cung cấp phụ tùng, vật tư thay thế",
        ["chat_luong_bao_hanh", "gia_thanh_toan"],
        [
            "Bên B bảo đảm cung cấp phụ tùng, vật tư thay thế chính hãng hoặc tương đương được Bên A chấp thuận cho Hàng hóa trong thời gian tối thiểu 05 năm kể từ ngày ký Biên bản nghiệm thu.",
            "Đơn giá phụ tùng tại Phụ lục 03 cố định trong 24 tháng kể từ ngày ký Biên bản nghiệm thu. Sau thời hạn này, đơn giá chỉ được điều chỉnh khi hai Bên thỏa thuận bằng văn bản và không vượt quá giá bán lẻ công bố của nhà sản xuất tại thời điểm điều chỉnh.",
            "Thời gian cung cấp phụ tùng theo cột “Thời gian cung cấp” tại Phụ lục 03, tính từ ngày Bên B nhận đơn đặt hàng của Bên A. Phụ tùng thay thế được bảo hành 06 tháng kể từ ngày lắp đặt.",
            "Phụ tùng thay thế trong thời hạn bảo hành do lỗi của Hàng hóa được cung cấp miễn phí theo Điều 6.",
        ],
    ),
    (
        "Sửa chữa và thời gian phản hồi",
        ["chat_luong_bao_hanh"],
        [
            "Bên B duy trì đường dây hỗ trợ kỹ thuật hoạt động từ 06 giờ đến 22 giờ tất cả các ngày trong tuần, kể cả ngày nghỉ lễ, Tết.",
            "Sự cố được phân loại và xử lý theo mức độ và thời gian phản hồi tại Phụ lục 06. Thời gian quy định tại Phụ lục 06 không làm thay đổi thời hạn bảo hành tại khoản 6.2 mà quy định cụ thể cách thực hiện.",
            "Trường hợp thiết bị không thể sửa chữa xong trong thời hạn tại Phụ lục 06, Bên B bố trí thiết bị thay thế tạm thời có tính năng tương đương trong thời gian sửa chữa, không tính phí.",
            "Bên B lập phiếu sửa chữa cho mỗi lần xử lý sự cố theo mẫu tại Phụ lục 08, có xác nhận của đại diện Bên A.",
        ],
    ),
    (
        "Nhân sự của Bên B tại địa điểm của Bên A",
        ["quyen_nghia_vu"],
        [
            "Bên B bố trí nhân sự lắp đặt, bảo trì theo danh sách tại Phụ lục 07. Thay đổi nhân sự chủ chốt phải thông báo trước cho Bên A bằng văn bản và người thay thế phải có trình độ tương đương.",
            "Nhân sự của Bên B phải tuân thủ nội quy tòa nhà, quy định an ninh, vệ sinh an toàn thực phẩm của Bên A; mặc đồng phục, đeo thẻ nhận diện khi làm việc.",
            "Bên A có quyền yêu cầu Bên B thay thế nhân sự vi phạm nội quy hoặc không đủ năng lực; Bên B thay thế trong vòng 03 ngày làm việc kể từ ngày nhận yêu cầu.",
            "Bên B chịu trách nhiệm toàn bộ về tiền lương, bảo hiểm và các chế độ khác đối với nhân sự của mình. Giữa Bên A và nhân sự của Bên B không phát sinh quan hệ lao động.",
        ],
    ),
    (
        "An toàn lao động và phòng cháy, chữa cháy",
        ["quyen_nghia_vu"],
        [
            "Bên B tuân thủ quy định của pháp luật về an toàn, vệ sinh lao động và phòng cháy, chữa cháy trong quá trình lắp đặt, chạy thử, bảo trì; trang bị đầy đủ phương tiện bảo vệ cá nhân cho nhân sự của mình.",
            "Công việc đấu nối gas, hàn, cắt và các công việc có nguy cơ cháy nổ chỉ được thực hiện khi có giấy phép làm việc do Ban quản lý tòa nhà cấp và có người giám sát của Bên B tại chỗ.",
            "Hệ thống gas sau khi đấu nối phải được kiểm tra rò rỉ, thử áp và lập biên bản trước khi đưa vào sử dụng.",
            "Bên B chịu trách nhiệm đối với tai nạn lao động của nhân sự Bên B và thiệt hại cho người, tài sản của Bên A, bên thứ ba do lỗi của Bên B gây ra.",
        ],
    ),
    (
        "Bảo vệ môi trường và thu gom bao bì",
        ["quyen_nghia_vu"],
        [
            "Bên B thu gom, vận chuyển toàn bộ bao bì, vật liệu đóng gói, phế thải phát sinh từ việc lắp đặt ra khỏi tòa nhà trong ngày, theo đúng quy định về quản lý chất thải.",
            "Môi chất lạnh của tủ mát phải là loại được phép sử dụng tại Việt Nam; Bên B không được xả môi chất lạnh ra môi trường khi lắp đặt, bảo trì.",
            "Khi thay thế, Bên B thu hồi phụ tùng, linh kiện cũ, hư hỏng để xử lý theo quy định, trừ khi Bên A yêu cầu giữ lại để đối chiếu.",
        ],
    ),
    (
        "Bảo hiểm",
        ["quyen_nghia_vu"],
        [
            "Bên B mua bảo hiểm cho Hàng hóa trong quá trình vận chuyển, lưu kho và lắp đặt đến khi ký Biên bản giao nhận, với số tiền bảo hiểm không thấp hơn giá trị Hàng hóa.",
            "Bên B mua bảo hiểm trách nhiệm đối với bên thứ ba trong quá trình thi công lắp đặt với mức trách nhiệm tối thiểu 500.000.000 VNĐ/vụ, và bảo hiểm tai nạn cho nhân sự của mình.",
            "Bên B cung cấp bản sao giấy chứng nhận bảo hiểm cho Bên A trước khi bắt đầu lắp đặt. Việc mua bảo hiểm không làm giảm trách nhiệm của Bên B theo Hợp đồng.",
        ],
    ),
    (
        "Thay đổi khối lượng",
        ["doi_tuong", "gia_thanh_toan"],
        [
            "Bên A có quyền đề nghị tăng hoặc giảm số lượng Hàng hóa tối đa 10% cho mỗi dòng hàng tại Phụ lục 01, bằng văn bản gửi Bên B trước ngày giao hàng ít nhất 10 ngày.",
            "Phần tăng, giảm được tính theo đơn giá tại Phụ lục 01; thời hạn giao phần tăng thêm do hai Bên thỏa thuận nhưng không quá 15 ngày kể từ ngày Bên B nhận đề nghị.",
            "Thay đổi ngoài phạm vi khoản 18.1 hoặc thay đổi chủng loại, model Hàng hóa phải được hai Bên thỏa thuận bằng phụ lục Hợp đồng.",
        ],
    ),
    (
        "Kiểm tra, giám sát của Bên A",
        ["nghiem_thu", "quyen_nghia_vu"],
        [
            "Bên A có quyền cử người giám sát việc vận chuyển, lắp đặt, chạy thử, bảo trì; yêu cầu Bên B tạm dừng công việc khi phát hiện vi phạm về an toàn hoặc chất lượng.",
            "Bên A có quyền kiểm tra nguồn gốc, mác vật liệu của Hàng hóa tại kho của Bên B hoặc tại địa điểm giao hàng; Bên B tạo điều kiện và cung cấp tài liệu liên quan.",
            "Việc Bên A kiểm tra, giám sát hoặc không kiểm tra, giám sát không làm giảm trách nhiệm của Bên B đối với chất lượng Hàng hóa và công việc theo Hợp đồng.",
        ],
    ),
]

# Sáu dòng hàng của Phụ lục 01 (HD-MB-03): tên ngắn, đặc tính kỹ thuật, phụ tùng, việc bảo trì,
# hạng mục kiểm tra khi nghiệm thu
EQUIPMENT: list[dict] = [
    {
        "name": "Tủ nấu cơm công nghiệp 24 khay",
        "specs": [
            "Kích thước tổng thể (D x R x C): 700 x 600 x 1.650 mm; vỏ và khay inox 304 dày tối thiểu 0,8 mm.",
            "Số khay: 24 khay inox, mỗi khay nấu được 4–5 kg gạo; tổng công suất 100–120 kg gạo/mẻ.",
            "Nguồn nhiệt kép: gas LPG (02 béc đốt, có van an toàn ngắt gas khi tắt lửa) và điện 380 V/3 pha, công suất điện 18 kW.",
            "Bộ điều khiển: rơ le nhiệt tự ngắt khi cạn nước, đồng hồ hẹn giờ cơ 0–120 phút, đèn báo nguồn, đèn báo cạn nước.",
            "Cửa tủ có gioăng silicon chịu nhiệt đến 250 °C, khóa cửa cơ khí hai điểm; van xả đáy bằng đồng.",
            "Thời gian nấu chín một mẻ đầy tải: không quá 60 phút kể từ khi nước sôi.",
        ],
        "parts": [
            "Gioăng cửa silicon",
            "Béc đốt gas",
            "Van an toàn gas",
            "Đánh lửa điện tử",
            "Rơ le nhiệt",
            "Thanh nhiệt 6 kW",
            "Đồng hồ hẹn giờ",
            "Phao báo cạn nước",
            "Van xả đáy",
            "Khay inox",
            "Đèn báo nguồn",
            "Cầu đấu điện",
            "Bản lề cửa",
            "Tay khóa cửa",
        ],
        "tasks": [
            "Vệ sinh khoang nấu, khay, tẩy cặn đáy nồi hơi",
            "Kiểm tra béc đốt, van an toàn gas, thử rò rỉ gas",
            "Kiểm tra thanh nhiệt, rơ le nhiệt, phao báo cạn nước",
            "Kiểm tra gioăng cửa, bản lề, khóa cửa",
        ],
        "checks": [
            (
                "Vật liệu vỏ, khay",
                "Thử bằng thuốc thử hoặc máy phân tích kim loại cầm tay",
                "Đúng inox 304",
            ),
            (
                "Cấp nhiệt bằng gas",
                "Vận hành 02 béc đốt 30 phút",
                "Lửa xanh, đều; van an toàn ngắt khi tắt lửa",
            ),
            (
                "Cấp nhiệt bằng điện",
                "Vận hành 30 phút, đo dòng điện từng pha",
                "Dòng điện lệch pha không quá 10%",
            ),
            ("Bảo vệ cạn nước", "Xả nước đến mức thấp", "Rơ le ngắt nhiệt, đèn báo sáng"),
            ("Nấu thử đầy tải", "Nấu 24 khay gạo", "Cơm chín đều sau không quá 60 phút"),
        ],
    },
    {
        "name": "Bếp á đôi công nghiệp có quạt thổi",
        "specs": [
            "Kích thước (D x R x C): 1.800 x 1.000 x 800/1.200 mm; khung và mặt bếp inox 304 dày 1,2 mm.",
            "02 họng đốt gas áp suất cao, mỗi họng công suất 25 kW; quạt thổi gió 220 V/180 W.",
            "Có vòi cấp nước lạnh xoay 180° và máng thoát nước phía trước; chân bếp có tăng chỉnh độ cao.",
            "Van gas có khóa an toàn, đánh lửa bằng magneto; ống dẫn gas chịu áp lực đạt tiêu chuẩn.",
        ],
        "parts": [
            "Họng đốt gas",
            "Quạt thổi gió",
            "Van khóa gas",
            "Ống dẫn gas chịu áp",
            "Vòi cấp nước xoay",
            "Mồi lửa magneto",
            "Chân tăng chỉnh",
            "Kiềng bếp gang",
            "Van điều áp",
            "Mô tơ quạt",
        ],
        "tasks": [
            "Vệ sinh họng đốt, kiềng bếp, máng thoát nước",
            "Kiểm tra quạt thổi, mô tơ quạt, dây nguồn",
            "Thử kín đường ống gas, van khóa, van điều áp",
        ],
        "checks": [
            (
                "Vật liệu khung, mặt bếp",
                "Thử bằng máy phân tích kim loại cầm tay",
                "Đúng inox 304, dày 1,2 mm",
            ),
            (
                "Họng đốt",
                "Vận hành 02 họng ở công suất tối đa 20 phút",
                "Lửa ổn định, không tắt khi bật quạt",
            ),
            (
                "Đường gas",
                "Thử rò rỉ bằng dung dịch xà phòng và đồng hồ áp",
                "Không rò rỉ, áp suất ổn định",
            ),
            ("Cấp, thoát nước", "Mở vòi 10 phút", "Không rò rỉ, thoát nước hết"),
        ],
    },
    {
        "name": "Lò hấp nướng đa năng 10 khay GN 1/1",
        "specs": [
            "Model Rational iCombi Pro 10-1/1, sản xuất tại Đức; điện 3 pha 380–415 V, công suất 18,9 kW.",
            "Dung lượng 10 khay GN 1/1; chế độ hơi nước 30–130 °C, nhiệt khô 30–300 °C, kết hợp hơi nước và nhiệt khô.",
            "Hệ thống tự làm sạch, tự tẩy cặn; đầu dò nhiệt lõi 6 điểm; màn hình cảm ứng tiếng Việt.",
            "Yêu cầu nước cấp: áp suất 1,5–6 bar, có bộ lọc làm mềm nước kèm theo; thoát nước DN 50.",
            "Bảo hành của nhà sản xuất 24 tháng cho bộ phận sinh hơi; Bên B thực hiện bảo hành tại chỗ theo khoản 6.2.",
        ],
        "parts": [
            "Đầu dò nhiệt lõi",
            "Bơm tuần hoàn",
            "Van điện từ cấp nước",
            "Quạt đối lưu",
            "Gioăng cửa lò",
            "Bộ lọc làm mềm nước",
            "Viên tẩy cặn (hộp 150 viên)",
            "Viên làm sạch (hộp 150 viên)",
            "Bo mạch điều khiển",
            "Màn hình cảm ứng",
            "Đèn chiếu sáng khoang lò",
            "Cảm biến độ ẩm",
            "Khay GN 1/1 inox",
        ],
        "tasks": [
            "Kiểm tra chương trình tự làm sạch, tẩy cặn bộ sinh hơi",
            "Thay lõi lọc làm mềm nước, đo độ cứng nước cấp",
            "Kiểm tra quạt đối lưu, đầu dò nhiệt lõi, gioăng cửa",
            "Cập nhật phần mềm điều khiển theo khuyến nghị của nhà sản xuất",
        ],
        "checks": [
            ("Nguồn gốc", "Đối chiếu số serial, C/O, C/Q", "Đúng model, sản xuất tại Đức"),
            ("Chế độ hơi nước", "Chạy 100 °C trong 20 phút", "Nhiệt độ ổn định ±2 °C"),
            (
                "Chế độ nhiệt khô",
                "Chạy 250 °C trong 20 phút",
                "Đạt nhiệt độ trong không quá 10 phút",
            ),
            ("Tự làm sạch", "Chạy chương trình làm sạch ngắn", "Hoàn thành, không báo lỗi"),
            ("Đầu dò nhiệt lõi", "So với nhiệt kế chuẩn", "Sai số không quá 1 °C"),
        ],
    },
    {
        "name": "Tủ mát công nghiệp 4 cánh",
        "specs": [
            "Dung tích 1.200 lít; nhiệt độ 0–5 °C; vỏ trong và ngoài inox 304; cách nhiệt PU dày 60 mm.",
            "Máy nén kín, môi chất lạnh R290; quạt dàn lạnh đối lưu cưỡng bức; xả đá tự động.",
            "Bộ điều khiển nhiệt độ điện tử, hiển thị số, cảnh báo khi nhiệt độ vượt ngưỡng; 4 cánh có khóa.",
            "Nguồn điện 220 V/1 pha, công suất tiêu thụ không quá 650 W.",
        ],
        "parts": [
            "Máy nén",
            "Quạt dàn lạnh",
            "Quạt dàn nóng",
            "Bộ điều khiển nhiệt độ",
            "Cảm biến nhiệt độ",
            "Gioăng cánh tủ",
            "Bản lề cánh",
            "Tay nắm cánh",
            "Khay kệ inox",
            "Rơ le khởi động máy nén",
            "Tụ điện máy nén",
        ],
        "tasks": [
            "Vệ sinh dàn nóng, dàn lạnh, máng thoát nước xả đá",
            "Đo áp suất môi chất lạnh, dòng điện máy nén",
            "Kiểm tra gioăng cánh, bản lề, bộ điều khiển nhiệt độ",
        ],
        "checks": [
            ("Nhiệt độ làm lạnh", "Chạy không tải 4 giờ, đo tại 3 vị trí", "Từ 0 °C đến 5 °C"),
            ("Môi chất lạnh", "Kiểm tra nhãn máy nén", "R290, được phép sử dụng"),
            ("Cảnh báo nhiệt độ", "Mở cánh 10 phút", "Có cảnh báo khi vượt ngưỡng"),
            ("Độ kín cánh", "Thử bằng tờ giấy kẹp gioăng", "Không rút được giấy khi cánh đóng"),
        ],
    },
    {
        "name": "Chậu rửa inox 3 hố có bàn chờ",
        "specs": [
            "Kích thước 1.800 x 700 x 850 mm; inox 304 dày 1,2 mm; 03 hố rửa mỗi hố 500 x 500 x 300 mm.",
            "Bàn chờ hai bên có gờ chắn nước; giá kệ dưới bằng inox hộp 25 x 25 mm.",
            "Mỗi hố có xi phông thoát nước, lưới chắn rác; vòi rửa nóng lạnh dạng cần gạt.",
        ],
        "parts": [
            "Vòi rửa nóng lạnh",
            "Xi phông thoát nước",
            "Lưới chắn rác",
            "Chân tăng chỉnh",
            "Ống cấp mềm",
            "Van khóa nước",
        ],
        "tasks": [
            "Kiểm tra rò rỉ vòi, xi phông, ống cấp",
            "Vệ sinh lưới chắn rác, kiểm tra độ thoát nước",
        ],
        "checks": [
            ("Vật liệu", "Thử bằng máy phân tích kim loại cầm tay", "Đúng inox 304, dày 1,2 mm"),
            ("Kích thước", "Đo bằng thước", "Sai lệch không quá 5 mm"),
            ("Cấp, thoát nước", "Xả đầy 03 hố rồi thoát", "Không rò rỉ, thoát hết trong 2 phút"),
        ],
    },
    {
        "name": "Máy rửa bát công nghiệp dạng chụp",
        "specs": [
            "Model Winterhalter PT-M, sản xuất tại Đức; công suất rửa tối đa 720 đĩa/giờ; điện 3 pha 400 V.",
            "Nhiệt độ nước rửa 55–65 °C, nước tráng 85 °C; hệ thống tráng giữ nhiệt độ ổn định.",
            "Bơm định lượng hóa chất rửa và hóa chất làm khô tích hợp; bộ lọc rác nhiều lớp.",
            "Yêu cầu cấp nước nóng hoặc lạnh, áp suất 1–6 bar; thoát nước DN 40.",
        ],
        "parts": [
            "Bơm rửa",
            "Bơm tráng",
            "Bơm định lượng hóa chất",
            "Thanh nhiệt bồn rửa",
            "Thanh nhiệt bồn tráng",
            "Cánh tay rửa",
            "Cánh tay tráng",
            "Bộ lọc rác",
            "Bo mạch điều khiển",
            "Công tắc cửa chụp",
            "Lò xo cân bằng chụp",
            "Gioăng bồn",
            "Rổ rửa bát",
        ],
        "tasks": [
            "Vệ sinh bộ lọc rác, cánh tay rửa, cánh tay tráng",
            "Kiểm tra bơm định lượng, hiệu chỉnh lượng hóa chất",
            "Kiểm tra thanh nhiệt, nhiệt độ nước rửa và nước tráng",
            "Kiểm tra lò xo cân bằng, công tắc cửa chụp",
        ],
        "checks": [
            ("Nguồn gốc", "Đối chiếu số serial, C/O, C/Q", "Đúng model, sản xuất tại Đức"),
            ("Nhiệt độ nước tráng", "Đo bằng nhiệt kế chuẩn sau 3 chu kỳ", "Không thấp hơn 82 °C"),
            ("Công suất rửa", "Rửa thử 10 rổ", "Đạt tối thiểu 700 đĩa/giờ"),
            ("Định lượng hóa chất", "Đo lượng hóa chất mỗi chu kỳ", "Đúng thông số nhà sản xuất"),
        ],
    },
]

STAFF = [
    (
        "Nguyễn Hữu Thắng",
        "Chỉ huy trưởng lắp đặt",
        "Kỹ sư cơ khí; chứng chỉ an toàn lao động nhóm 3",
        "12 năm",
    ),
    ("Trần Quốc Bảo", "Kỹ sư điện", "Kỹ sư điện; chứng chỉ an toàn điện bậc 4/5", "9 năm"),
    (
        "Lê Minh Tuấn",
        "Kỹ thuật viên gas",
        "Chứng chỉ lắp đặt, sửa chữa hệ thống khí đốt hóa lỏng",
        "8 năm",
    ),
    (
        "Phạm Văn Hưng",
        "Kỹ thuật viên lò hấp nướng",
        "Chứng nhận kỹ thuật viên của nhà sản xuất Rational",
        "6 năm",
    ),
    (
        "Đỗ Thanh Sơn",
        "Kỹ thuật viên máy rửa bát",
        "Chứng nhận kỹ thuật viên của nhà sản xuất Winterhalter",
        "5 năm",
    ),
    (
        "Vũ Đức Anh",
        "Kỹ thuật viên điện lạnh",
        "Chứng chỉ nghề điện lạnh bậc 3/7; chứng chỉ xử lý môi chất lạnh",
        "7 năm",
    ),
    (
        "Hoàng Văn Long",
        "Thợ hàn inox",
        "Chứng chỉ thợ hàn TIG; chứng chỉ an toàn hàn cắt",
        "10 năm",
    ),
    ("Bùi Quang Huy", "Thợ lắp đặt", "Chứng chỉ an toàn lao động nhóm 3", "4 năm"),
    (
        "Ngô Thị Lan",
        "Cán bộ an toàn",
        "Chứng chỉ huấn luyện an toàn, vệ sinh lao động nhóm 2; phòng cháy, chữa cháy",
        "6 năm",
    ),
    (
        "Đặng Minh Khoa",
        "Kỹ thuật viên bảo trì",
        "Trung cấp cơ điện; chứng chỉ an toàn điện bậc 3/5",
        "5 năm",
    ),
    (
        "Trịnh Văn Quyết",
        "Kỹ thuật viên bảo trì",
        "Trung cấp cơ điện; chứng chỉ an toàn lao động nhóm 3",
        "3 năm",
    ),
    (
        "Phan Thu Hà",
        "Điều phối hỗ trợ kỹ thuật",
        "Cử nhân quản trị kinh doanh; phụ trách đường dây hỗ trợ",
        "4 năm",
    ),
]

PART_CODES = {"Tủ": "TC", "Bếp": "BA", "Lò": "LH", "Tủ mát": "TM", "Chậu": "CR", "Máy": "MR"}
LEAD_TIMES = [
    "03 ngày làm việc",
    "05 ngày làm việc",
    "07 ngày làm việc",
    "15 ngày (hàng nhập khẩu)",
]
SLA = [
    (
        "Nghiêm trọng",
        "Thiết bị ngừng hoạt động hoặc mất an toàn (rò rỉ gas, chập điện), ảnh hưởng bữa ăn",
        "30 phút",
        "02 giờ",
        "04 giờ",
        "24 giờ",
    ),
    (
        "Cao",
        "Thiết bị hoạt động không đạt công suất hoặc nhiệt độ yêu cầu",
        "01 giờ",
        "04 giờ",
        "08 giờ",
        "48 giờ",
    ),
    (
        "Trung bình",
        "Lỗi một chức năng phụ, có cách làm thay thế",
        "04 giờ",
        "24 giờ",
        "48 giờ",
        "05 ngày làm việc",
    ),
    (
        "Thấp",
        "Lỗi hiển thị, hao mòn phụ kiện không ảnh hưởng vận hành",
        "08 giờ",
        "48 giờ",
        "—",
        "10 ngày làm việc",
    ),
]
QUARTERS = [f"Quý {q}/{y}" for y in (2026, 2027, 2028, 2029) for q in ("I", "II", "III", "IV")][
    2:14
]


def _vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")


def _code(name: str) -> str:
    for prefix, code in sorted(PART_CODES.items(), key=lambda kv: -len(kv[0])):
        if name.startswith(prefix):
            return code
    return "PT"


def appendices(rng: random.Random) -> list[Appendix]:
    attached = f"(Kèm theo Hợp đồng số {NEW_NUMBER} ngày 12/5/2026)"
    specs = [attached]
    for i, eq in enumerate(EQUIPMENT, 1):
        specs.append(f"{i}. {eq['name']}:")
        specs += [f"{chr(96 + j)}) {line}" for j, line in enumerate(eq["specs"], 1)]

    parts_rows, n = [], 0
    for eq in EQUIPMENT:
        code = _code(eq["name"])
        for j, part in enumerate(eq["parts"], 1):
            for variant in ("", " (bộ dự phòng)") if j % 4 == 1 else ("",):
                n += 1
                price = rng.randrange(180, 9_800) * 1_000
                parts_rows.append(
                    [
                        str(n),
                        eq["name"],
                        part + variant,
                        f"PT-{code}-{j:02d}{'D' if variant else ''}",
                        "Bộ" if "bộ" in variant or part.startswith("Bộ") else "Cái",
                        _vnd(price),
                        rng.choice(LEAD_TIMES),
                    ]
                )

    maint_rows, n = [], 0
    for q, quarter in enumerate(QUARTERS):
        in_warranty = q < 4
        for eq in EQUIPMENT:
            n += 1
            task = eq["tasks"][q % len(eq["tasks"])]
            maint_rows.append(
                [
                    str(n),
                    quarter,
                    eq["name"],
                    task,
                    f"{rng.choice((1, 1.5, 2, 3))} giờ".replace(".", ","),
                    "Trong bảo hành, không tính phí"
                    if in_warranty
                    else "Sau bảo hành, phí theo khoản 11.2",
                ]
            )

    check_rows, n = [], 0
    for eq in EQUIPMENT:
        for item, method, passed in eq["checks"]:
            n += 1
            check_rows.append([str(n), eq["name"], item, method, passed])

    staff_rows = [
        [str(i), name, title, cert, years, "Lắp đặt, chạy thử" if i <= 8 else "Bảo trì, sửa chữa"]
        for i, (name, title, cert, years) in enumerate(STAFF, 1)
    ]

    def form(title: str, lines: list[str]) -> list[str]:
        return [title, *lines]

    forms = [
        attached,
        *form(
            "Mẫu 01. BIÊN BẢN GIAO NHẬN HÀNG HÓA",
            [
                "Hôm nay, ngày …… tháng …… năm ……, tại …………………………………………, chúng tôi gồm:",
                "Đại diện Bên A: Ông/Bà ……………………………… Chức vụ: ………………………",
                "Đại diện Bên B: Ông/Bà ……………………………… Chức vụ: ………………………",
                "Hai Bên cùng kiểm đếm và xác nhận Bên B đã giao cho Bên A các kiện hàng sau theo Hợp đồng số "
                + NEW_NUMBER
                + ":",
                "Tên hàng hóa: ……………………… Số kiện: ……… Tình trạng bên ngoài: ………………………",
                "Biên bản này chỉ xác nhận số lượng kiện hàng và tình trạng bên ngoài, không phải nghiệm thu chất lượng.",
            ],
        ),
        *form(
            "Mẫu 02. BIÊN BẢN NGHIỆM THU LẮP ĐẶT VÀ CHẠY THỬ",
            [
                "Căn cứ Điều 5, Điều 8 Hợp đồng và Phụ lục 05, hai Bên tiến hành nghiệm thu các thiết bị sau:",
                "Thiết bị: ……………………… Số serial: ……………………… Kết quả chạy thử: Đạt / Không đạt",
                "Tồn tại cần khắc phục (nếu có): …………………………………………………………………",
                "Thời hạn khắc phục: ……………………………… Hồ sơ, tài liệu đã bàn giao: Đủ / Thiếu",
                "Kết luận: Đồng ý nghiệm thu / Chưa đồng ý nghiệm thu.",
            ],
        ),
        *form(
            "Mẫu 03. PHIẾU YÊU CẦU VÀ XỬ LÝ SỬA CHỮA",
            [
                "Số phiếu: ………… Thời điểm Bên A báo sự cố: …… giờ …… ngày ……/……/……",
                "Thiết bị: ……………………… Mô tả sự cố: ……………………………………………………",
                "Mức độ sự cố theo Phụ lục 06: Nghiêm trọng / Cao / Trung bình / Thấp",
                "Thời điểm kỹ thuật viên có mặt: …… giờ …… ngày ……/……/……",
                "Nguyên nhân và cách khắc phục: ………………………………………………………………",
                "Phụ tùng thay thế (mã theo Phụ lục 03): ……………………… Có tính phí: Có / Không",
            ],
        ),
        *form(
            "Mẫu 04. BIÊN BẢN BẢO TRÌ ĐỊNH KỲ",
            [
                "Kỳ bảo trì: ……………… theo Phụ lục 04. Ngày thực hiện: ……/……/……",
                "Thiết bị và hạng mục đã thực hiện: …………………………………………………………",
                "Tình trạng thiết bị sau bảo trì: ……………………………………………………………",
                "Khuyến nghị, phụ tùng cần thay thế: ………………………………………………………",
                "Phí bảo trì (nếu sau thời hạn bảo hành, theo khoản 11.2): ……………………… VNĐ",
            ],
        ),
    ]

    return [
        Appendix(
            title="PHỤ LỤC 02: ĐẶC TÍNH KỸ THUẬT CHI TIẾT CỦA HÀNG HÓA",
            clause_types=["doi_tuong", "chat_luong_bao_hanh"],
            paragraphs=specs,
        ),
        Appendix(
            title="PHỤ LỤC 03: DANH MỤC PHỤ TÙNG, VẬT TƯ THAY THẾ VÀ ĐƠN GIÁ",
            clause_types=["chat_luong_bao_hanh", "gia_thanh_toan"],
            paragraphs=[
                attached,
                "Đơn giá đã bao gồm thuế GTGT và chi phí giao đến địa điểm giao hàng, chưa gồm công lắp đặt.",
            ],
            table=Table(
                header=[
                    "STT",
                    "Thiết bị",
                    "Phụ tùng, vật tư",
                    "Mã phụ tùng",
                    "Đơn vị tính",
                    "Đơn giá (VNĐ)",
                    "Thời gian cung cấp",
                ],
                rows=parts_rows,
            ),
            notes=[
                "Đơn giá cố định trong 24 tháng kể từ ngày ký Biên bản nghiệm thu theo khoản 12.2 Hợp đồng."
            ],
        ),
        Appendix(
            title="PHỤ LỤC 04: KẾ HOẠCH BẢO TRÌ ĐỊNH KỲ",
            clause_types=["chat_luong_bao_hanh"],
            paragraphs=[
                attached,
                "Mỗi quý một lượt bảo trì cho mỗi thiết bị; ngày cụ thể thống nhất theo khoản 11.4 Hợp đồng.",
            ],
            table=Table(
                header=[
                    "STT",
                    "Kỳ bảo trì",
                    "Thiết bị",
                    "Hạng mục công việc",
                    "Thời gian dự kiến",
                    "Chi phí",
                ],
                rows=maint_rows,
            ),
        ),
        Appendix(
            title="PHỤ LỤC 05: QUY TRÌNH LẮP ĐẶT, CHẠY THỬ VÀ BẢNG KIỂM NGHIỆM THU",
            clause_types=["nghiem_thu", "giao_nhan_tien_do"],
            paragraphs=[
                attached,
                "1. Khảo sát mặt bằng, xác nhận vị trí đấu nối điện, gas, nước cấp, nước thải, hút khói; lập biên bản khảo sát.",
                "2. Trình bản vẽ bố trí thiết bị và kế hoạch lắp đặt để Bên A phê duyệt.",
                "3. Tập kết Hàng hóa, kiểm đếm, ký Biên bản giao nhận theo Mẫu 01 Phụ lục 08.",
                "4. Định vị, cân chỉnh thiết bị; đấu nối điện qua aptomat riêng cho từng thiết bị; đấu nối gas qua van khóa riêng.",
                "5. Thử kín hệ thống gas, đo điện trở cách điện và điện trở nối đất của từng thiết bị.",
                "6. Chạy thử không tải từng thiết bị, sau đó chạy thử có tải theo bảng kiểm dưới đây.",
                "7. Chạy thử liên động toàn bộ bếp trong một ca phục vụ thực tế có giám sát của hai Bên.",
                "8. Đào tạo vận hành theo Điều 10 Hợp đồng; bàn giao hồ sơ, tài liệu theo Điều 9 Hợp đồng.",
                "9. Ký Biên bản nghiệm thu lắp đặt và chạy thử theo Mẫu 02 Phụ lục 08.",
            ],
            table=Table(
                header=["STT", "Thiết bị", "Hạng mục kiểm tra", "Phương pháp", "Tiêu chí đạt"],
                rows=check_rows,
            ),
            notes=[
                "Thiết bị không đạt bất kỳ hạng mục nào thì chưa được nghiệm thu; Bên B khắc phục theo khoản 5.3 Hợp đồng."
            ],
        ),
        Appendix(
            title="PHỤ LỤC 06: MỨC ĐỘ SỰ CỐ VÀ THỜI GIAN XỬ LÝ",
            clause_types=["chat_luong_bao_hanh"],
            paragraphs=[
                attached,
                "Thời gian tính từ khi Bên A báo sự cố qua đường dây hỗ trợ hoặc thư điện tử.",
            ],
            table=Table(
                header=[
                    "Mức độ",
                    "Mô tả",
                    "Phản hồi",
                    "Có mặt tại chỗ",
                    "Khắc phục tạm thời",
                    "Khắc phục hoàn toàn",
                ],
                rows=[list(row) for row in SLA],
            ),
            notes=[
                "Sự cố mức Nghiêm trọng xảy ra ngoài giờ hỗ trợ được xử lý như trong giờ hỗ trợ.",
                "Quá thời hạn khắc phục hoàn toàn thì Bên B bố trí thiết bị thay thế tạm thời theo khoản 13.3 Hợp đồng.",
            ],
        ),
        Appendix(
            title="PHỤ LỤC 07: DANH SÁCH NHÂN SỰ THỰC HIỆN LẮP ĐẶT, BẢO TRÌ",
            clause_types=["quyen_nghia_vu"],
            paragraphs=[attached],
            table=Table(
                header=[
                    "STT",
                    "Họ và tên",
                    "Chức danh",
                    "Chuyên môn, chứng chỉ",
                    "Kinh nghiệm",
                    "Nhiệm vụ",
                ],
                rows=staff_rows,
            ),
            notes=["Thay đổi nhân sự chủ chốt thực hiện theo khoản 14.1 Hợp đồng."],
        ),
        Appendix(
            title="PHỤ LỤC 08: CÁC BIỂU MẪU",
            clause_types=["nghiem_thu", "giao_nhan_tien_do"],
            paragraphs=forms,
        ),
    ]


def renumber(text: str, mapping: dict[str, str]) -> str:
    """Đổi số Điều cũ → mới ở "Điều N" và "khoản N.M" (dẫn chiếu trong hợp đồng, không đụng số
    Điều của luật: chỉ đổi số có trong `mapping`, và luật được dẫn bằng số lớn hơn 19)."""

    def dieu(m: re.Match) -> str:
        return m.group(1) + mapping.get(m.group(2), m.group(2))

    def khoan(m: re.Match) -> str:
        return f"{m.group(1)}{mapping.get(m.group(2), m.group(2))}.{m.group(3)}"

    text = re.sub(r"(Điều )(\d+)(?!\d)", dieu, text)
    return re.sub(r"(khoản )(\d+)\.(\d+)", khoan, text)


def build(source: ContractDoc) -> ContractDoc:
    rng = random.Random(7303)
    shift = len(NEW_ARTICLES)
    mapping = {str(n): str(n + shift) for n in range(INSERT_AFTER + 1, len(source.articles) + 1)}

    def moved(article: ContractArticle) -> ContractArticle:
        new = mapping.get(article.number, article.number)
        paragraphs = []
        for p in article.paragraphs:
            p = re.sub(rf"^{article.number}\.(\d+)\.", rf"{new}.\1.", p)
            paragraphs.append(renumber(p, mapping).replace(OLD_NUMBER, NEW_NUMBER))
        return article.model_copy(update={"number": new, "paragraphs": paragraphs})

    head = [moved(a) for a in source.articles[:INSERT_AFTER]]
    added = [
        ContractArticle(
            number=str(INSERT_AFTER + i),
            title=title,
            clause_types=types,
            paragraphs=[f"{INSERT_AFTER + i}.{j}. {p}" for j, p in enumerate(paragraphs, 1)],
        )
        for i, (title, types, paragraphs) in enumerate(NEW_ARTICLES, 1)
    ]
    tail = [moved(a) for a in source.articles[INSERT_AFTER:]]

    first = source.appendices[0]
    pl01 = first.model_copy(
        update={
            "paragraphs": [p.replace(OLD_NUMBER, NEW_NUMBER) for p in first.paragraphs],
        }
    )
    expected = [
        e.model_copy(update={"article": mapping.get(e.article, e.article) if e.article else None})
        for e in source.expected
    ]
    not_expected = [
        n.model_copy(update={"article": mapping.get(n.article, n.article) if n.article else None})
        for n in source.not_expected
    ]
    return source.model_copy(
        update={
            "id": DOC_ID,
            "summary": (
                "Bản DÀI của HD-MB-03 (việc 7.3): giữ nguyên các rủi ro đã cài, thêm 12 Điều trung "
                "tính về lắp đặt, bảo trì, phụ tùng… và 7 phụ lục dài; dùng để thử bộ đọc, OCR, "
                "giao diện và thời gian rà soát với hợp đồng trên 30 trang."
            ),
            "number": f"Số: {NEW_NUMBER}",
            "articles": [*head, *added, *tail],
            "appendices": [pl01, *appendices(rng)],
            "expected": expected,
            "not_expected": not_expected,
        }
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    source = load_contract(settings.contracts_dir / TEST_DIR / f"{SOURCE}.yaml")
    doc = build(source)
    # Mọi dẫn chiếu "Điều N" / "khoản N.M" trong hợp đồng phải trỏ tới Điều có thật
    numbers = {a.number for a in doc.articles}
    for article in doc.articles:
        for ref in re.findall(r"(?:Điều |khoản )(\d+)(?![\d])", " ".join(article.paragraphs)):
            assert ref in numbers or int(ref) > 100, (article.number, ref)
    report, _ = validate_contracts([doc], load_knowledge(settings.knowledge_dir))
    if not report.ok:
        for error in report.errors:
            print("LỖI:", error)
        raise SystemExit(1)

    out = settings.contracts_dir / LONG_DIR / f"{DOC_ID}.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Hợp đồng thử DÀI — sinh bằng backend/scripts/make_long_contract.py từ HD-MB-03, đừng sửa tay.\n"
        "# Dữ liệu GIẢ ĐỊNH cho đồ án; nhãn chưa qua thẩm định của luật sư. Quy ước: docs/contracts.md\n"
    )
    body = yaml.safe_dump(
        doc.model_dump(mode="json", exclude_defaults=True),
        allow_unicode=True,
        sort_keys=False,
        width=10_000,
    )
    out.write_text(header + body, encoding="utf-8", newline="\n")
    rows = sum(len(a.table.rows) for a in doc.appendices if a.table)
    chars = sum(len(p) for a in doc.articles for p in a.paragraphs)
    print(
        f"{DOC_ID}: {len(doc.articles)} Điều ({chars:,} ký tự), {len(doc.appendices)} phụ lục, "
        f"{rows} dòng bảng → {out.relative_to(settings.data_dir).as_posix()}"
    )


if __name__ == "__main__":
    main()
