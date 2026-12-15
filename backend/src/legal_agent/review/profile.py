"""Bước Plan: loại hợp đồng, vai trò của X, hợp đồng thương mại hay dân sự.

Dựa vào tên hợp đồng và nhãn các bên — những chỗ hợp đồng Việt Nam ghi rất đều tay. Tên chung
chung ("HỢP ĐỒNG", "HỢP ĐỒNG KINH TẾ") thì đọc thêm câu dẫn ("…ký kết hợp đồng cung cấp hàng
hóa…") và Điều nói về đối tượng hợp đồng. Mọi kết luận kèm lý do; không nhận ra thì để None để
người duyệt chọn, không đoán bừa.
"""

import re
import unicodedata

from legal_agent.contract_reader.models import ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import split_details
from legal_agent.knowledge.models import Taxonomy
from legal_agent.review.models import ContractProfile

# Thứ tự kiểm tra quan trọng: "CUNG CẤP DỊCH VỤ" là dịch vụ, "CUNG CẤP THIẾT BỊ" là mua bán,
# "VẬN CHUYỂN HÀNG HÓA" là dịch vụ (hàng hóa chỉ là đối tượng được chở)
_LABOUR = ("HỢP ĐỒNG LAO ĐỘNG", "NGƯỜI LAO ĐỘNG", "BÊN LAO ĐỘNG", "SỬ DỤNG LAO ĐỘNG")
_SERVICE = ("DỊCH VỤ", "TƯ VẤN", "CỘNG TÁC VIÊN", "VẬN CHUYỂN", "VẬN TẢI")
_SALE = ("MUA BÁN", "BÊN MUA", "BÊN BÁN", "CUNG CẤP", "ĐẶT HÀNG", "HÀNG HÓA", "THIẾT BỊ", "VẬT TƯ")
_BY_NAME = (("lao_dong", _LABOUR), ("dich_vu", _SERVICE), ("mua_ban_hang_hoa", _SALE))
# Câu dẫn và Điều đối tượng: lời văn tự do, "người lao động" có thể chỉ nhân sự của nhà cung cấp
# → lao động chỉ nhận khi gọi đúng tên hợp đồng
_BY_CONTENT = (
    ("lao_dong", ("HỢP ĐỒNG LAO ĐỘNG",)),
    ("dich_vu", _SERVICE),
    ("mua_ban_hang_hoa", _SALE),
)
# Điều nói về đối tượng hợp đồng — chỉ xét vài Điều đầu ("Phạm vi bảo hành" ở cuối thì không)
_SUBJECT_TITLE_RE = re.compile(r"ĐỐI TƯỢNG|PHẠM VI|NỘI DUNG (CÔNG VIỆC|HỢP ĐỒNG)")
_SUBJECT_ARTICLES = 3
# Vai trò của X theo nhãn của X; kiểm tra phía "mua" trước ("Bên sử dụng dịch vụ tư vấn", "Bên
# thuê vận chuyển"). Hợp đồng theo đấu thầu: chủ đầu tư mua, nhà thầu cung cấp.
_BUYER = ("MUA", "SỬ DỤNG", "ĐẶT HÀNG", "THUÊ", "KHÁCH HÀNG", "CHỦ ĐẦU TƯ")
_SELLER = ("BÁN", "CUNG CẤP", "CUNG ỨNG", "TƯ VẤN", "CỘNG TÁC VIÊN", "NHÀ THẦU", "VẬN CHUYỂN")
# Bỏ dấu kiểu mới → kiểu cũ ("HOÁ" → "HÓA", "THUỶ" → "THỦY") để so với từ khóa ở trên; chỉ ở
# cuối âm tiết ("HOÁN" giữ nguyên) và không sau Q ("QUÝ" giữ nguyên)
_NEW_STYLE_TONE_RE = re.compile(r"(?<!Q)(O[ÁÀẢÃẠÉÈẺẼẸ]|U[ÝỲỶỸỴ])(?!\w)")
_TONES = {"́", "̀", "̉", "̃", "̣"}  # sắc, huyền, hỏi, ngã, nặng
_PERSON_NAME_RE = re.compile(r"^(ÔNG|BÀ|ANH|CHỊ)\b", re.IGNORECASE)
_PERSON_KEYS = ("ngày sinh", "định danh", "cccd", "cmnd", "căn cước")
# Dấu hiệu bên là tổ chức — để nhận ra mẫu hợp đồng có sẵn cả ô "trường hợp là cá nhân"
_ORGANISATION_NAME_RE = re.compile(
    r"^(CÔNG TY|TỔNG CÔNG TY|TẬP ĐOÀN|CHI NHÁNH|DOANH NGHIỆP|HỢP TÁC XÃ|NGÂN HÀNG|TRƯỜNG|"
    r"TRUNG TÂM|VIỆN|BỆNH VIỆN|ỦY BAN|UBND|SỞ|PHÒNG|BAN QUẢN LÝ|TỔ CHỨC|CƠ QUAN|ĐƠN VỊ)\b",
    re.IGNORECASE,
)
_ORGANISATION_KEYS = ("mã số thuế", "mst", "mã số doanh nghiệp", "trụ sở")
# Ô để trống trong mẫu: "………", "____", "[ ]", "…/…/……"; nhãn con dính phía sau ("Ngày cấp:")
_BLANK_RE = re.compile(r"[.…_]{2,}|\[[^\]]*\]|<[^>]*>")
_SUB_LABEL_RE = re.compile(r"[^\W\d_][^:\d]{0,40}:")


def detect_profile(contract: ParsedContract, taxonomy: Taxonomy) -> ContractProfile:
    reasons: list[str] = []
    contract_type = _contract_type(contract, reasons)
    if contract_type is None:
        reasons.append("Không nhận ra loại hợp đồng — cần người duyệt chọn")

    x_party = next((p for p in contract.parties if p.is_x), None)
    x_role = _x_role(contract_type, x_party, reasons, taxonomy)

    condition = None
    if contract_type and contract_type != "lao_dong":
        person = next((p for p in contract.parties if is_individual(p)), None)
        condition = "dan_su" if person else "thuong_mai"
        reasons.append(
            f"Hợp đồng dân sự: {person.name} là cá nhân"
            if person
            else "Hợp đồng thương mại: cả hai bên là tổ chức"
        )
    return ContractProfile(
        contract_type=contract_type, x_role=x_role, condition=condition, reasons=reasons
    )


def _contract_type(contract: ParsedContract, reasons: list[str]) -> str | None:
    """Tên hợp đồng + nhãn các bên trước; tên chung chung thì câu dẫn, rồi Điều đối tượng."""
    names = " | ".join([contract.title or "", *(p.label for p in contract.parties)])
    sources = [("tên hợp đồng/nhãn các bên", _BY_NAME, names)]
    sources.append(("câu dẫn trước các Điều", _BY_CONTENT, contract.lead_in or ""))
    subject = next(
        (
            a
            for a in contract.articles[:_SUBJECT_ARTICLES]
            if _SUBJECT_TITLE_RE.search(_fold(a.title))
        ),
        None,
    )
    if subject is not None:
        where = f"Điều {subject.number} ({subject.title[:60]})"
        sources.append((where, _BY_CONTENT, f"{subject.title}\n{subject.text}"))
    for where, rules, text in sources:
        folded = _fold(text)
        for code, words in rules:
            if word := next((w for w in words if w in folded), None):
                reasons.append(f"Loại hợp đồng {code}: có cụm “{word}” trong {where}")
                return code
    return None


def _fold(text: str) -> str:
    """Chữ hoa, NFC, gộp khoảng trắng, dấu thanh đặt kiểu cũ — để so với từ khóa."""
    text = " ".join(unicodedata.normalize("NFC", text).upper().split())

    def old_style(match: re.Match[str]) -> str:
        first, second = match.group(0)
        base, *marks = unicodedata.normalize("NFD", second)
        tone = "".join(m for m in marks if m in _TONES)
        rest = "".join(m for m in marks if m not in _TONES)
        return unicodedata.normalize("NFC", first + tone + base + rest)

    return _NEW_STYLE_TONE_RE.sub(old_style, text)


def is_individual(party: ParsedParty) -> bool:
    if _PERSON_NAME_RE.match(party.name):
        return True
    # mục dính nhau ("Ông/bà: …… Số thẻ Căn cước công dân: ……") được tách ra trước
    pairs = [(k.lower(), v) for key, value in party.details for k, v in split_details(key, value)]
    personal = [v for k, v in pairs if any(word in k for word in _PERSON_KEYS)]
    if not personal:
        return False
    organisation = bool(_ORGANISATION_NAME_RE.match(party.name)) or any(
        word in k for k, _ in pairs for word in _ORGANISATION_KEYS
    )
    # Mẫu có cả ô cho tổ chức lẫn ô "trường hợp là cá nhân": ô cá nhân còn TRỐNG thì không tính
    return not organisation or any(is_filled(v) for v in personal)


def is_filled(value: str) -> bool:
    """Giá trị đã điền thật (không phải ô để trống của mẫu)."""
    rest = _SUB_LABEL_RE.sub(" ", _BLANK_RE.sub(" ", value))
    return any(ch.isalnum() for ch in rest)


def _x_role(
    contract_type: str | None,
    x_party: ParsedParty | None,
    reasons: list[str],
    taxonomy: Taxonomy,
) -> str | None:
    if contract_type == "lao_dong":
        return "nsdld"
    if contract_type is None:
        return None
    if x_party is not None:
        label = _fold(x_party.label)
        for role, words in (("ben_mua", _BUYER), ("ben_ban", _SELLER)):
            if word := next((w for w in words if w in label), None):
                reasons.append(f"X là {role}: nhãn của X có “{word}” ({x_party.label})")
                return role
    default = taxonomy.contract_types[contract_type].default_x_role
    reasons.append(f"Không xác định được vai trò của X từ nhãn — dùng mặc định {default}")
    return default
