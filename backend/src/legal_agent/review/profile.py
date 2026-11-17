"""Bước Plan: loại hợp đồng, vai trò của X, hợp đồng thương mại hay dân sự.

Dựa vào tên hợp đồng và nhãn các bên — những chỗ hợp đồng Việt Nam ghi rất đều tay. Mọi kết
luận kèm lý do; không nhận ra thì để None để người duyệt chọn, không đoán bừa.
"""

import re

from legal_agent.contract_reader.models import ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import split_details
from legal_agent.knowledge.models import Taxonomy
from legal_agent.review.models import ContractProfile

# Thứ tự kiểm tra quan trọng: "CUNG CẤP DỊCH VỤ" là dịch vụ, "CUNG CẤP THIẾT BỊ" là mua bán
_LABOUR = ("HỢP ĐỒNG LAO ĐỘNG", "NGƯỜI LAO ĐỘNG", "BÊN LAO ĐỘNG", "SỬ DỤNG LAO ĐỘNG")
_SERVICE = ("DỊCH VỤ", "TƯ VẤN", "CỘNG TÁC VIÊN")
_SALE = ("MUA BÁN", "BÊN MUA", "BÊN BÁN", "CUNG CẤP", "ĐẶT HÀNG", "HÀNG HÓA", "THIẾT BỊ", "VẬT TƯ")
# Vai trò của X theo nhãn của X; kiểm tra phía "mua" trước ("Bên sử dụng dịch vụ tư vấn")
_BUYER = ("MUA", "SỬ DỤNG", "ĐẶT HÀNG", "THUÊ", "KHÁCH HÀNG")
_SELLER = ("BÁN", "CUNG CẤP", "CUNG ỨNG", "TƯ VẤN", "CỘNG TÁC VIÊN")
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
    title = (contract.title or "").upper()
    labels = " ".join(p.label.upper() for p in contract.parties)

    contract_type = None
    for code, words in (("lao_dong", _LABOUR), ("dich_vu", _SERVICE), ("mua_ban_hang_hoa", _SALE)):
        if word := next((w for w in words if w in title or w in labels), None):
            contract_type = code
            reasons.append(f"Loại hợp đồng {code}: có cụm “{word}” trong tên hợp đồng/nhãn các bên")
            break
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
        label = x_party.label.upper()
        for role, words in (("ben_mua", _BUYER), ("ben_ban", _SELLER)):
            if word := next((w for w in words if w in label), None):
                reasons.append(f"X là {role}: nhãn của X có “{word}” ({x_party.label})")
                return role
    default = taxonomy.contract_types[contract_type].default_x_role
    reasons.append(f"Không xác định được vai trò của X từ nhãn — dùng mặc định {default}")
    return default
