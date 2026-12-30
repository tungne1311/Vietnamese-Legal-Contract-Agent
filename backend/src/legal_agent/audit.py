"""Đọc nhật ký (việc 4.4) — docs/audit.md.

Bảng `audit_log` CHỈ THÊM (trigger trong migration 0001 chặn sửa / xóa, kể cả khi xóa hợp đồng theo
yêu cầu). Ở đây chỉ có đọc: lọc, phân trang, và viết mỗi dòng thành một câu tiếng Việt từ mã và số
đã ghi ("Chấp nhận đề xuất CH-12 (Phạt vi phạm)"). Nhật ký không chứa nội dung hợp đồng, nên câu mô
tả cũng không có. Không phụ thuộc FastAPI.
"""

from collections.abc import Callable, Mapping
from typing import Any, Literal

from sqlalchemy import or_
from sqlmodel import Session, col, select

from legal_agent.db.models import AuditLog

# việc với hợp đồng / kho điều khoản ưa dùng (việc 6.1) / ghi chú áp dụng của checklist (việc 6.2)
# / đăng nhập và tài khoản
Group = Literal["hop_dong", "kho_dieu_khoan", "ghi_chu_checklist", "tai_khoan"]
# entity_type của các nhóm không phải tài khoản
_GROUP_ENTITIES: dict[str, str] = {
    "hop_dong": "contract",
    "kho_dieu_khoan": "preferred_clause",
    "ghi_chu_checklist": "item_note",
}

ACTION_LABELS: dict[str, str] = {
    "upload": "Tải lên",
    "soan_du_thao": "Soạn dự thảo",
    "dong_y_ocr": "Đồng ý OCR",
    "doc_ocr": "Đọc bản scan",
    "loi_ocr": "Lỗi OCR",
    "ra_soat": "Rà soát",
    "ra_soat_xong": "Rà soát xong",
    "ra_soat_loi": "Rà soát lỗi",
    "quyet_dinh": "Quyết định",
    "trinh": "Trình",
    "duyet": "Duyệt",
    "tra_lai": "Trả lại",
    "ap_dung": "Bản đã duyệt",
    "xoa_hop_dong": "Xóa hợp đồng",
    "de_nghi_kho": "Đề nghị vào kho",
    "duyet_kho": "Duyệt vào kho",
    "tu_choi_kho": "Từ chối vào kho",
    "ngung_dung_kho": "Ngừng dùng",
    "sua_kho": "Sửa điều khoản trong kho",
    "gop_kho": "Gộp điều khoản trong kho",
    "ghi_chu_item": "Ghi chú checklist",
    "bo_ghi_chu_item": "Bỏ ghi chú checklist",
    "dang_nhap": "Đăng nhập",
    "dang_xuat": "Đăng xuất",
    "dang_nhap_sai": "Đăng nhập sai",
    "dang_nhap_bi_chan": "Đăng nhập bị chặn",
    "khoa_tai_khoan": "Khóa tài khoản",
    "tao_tai_khoan": "Tạo tài khoản",
    "doi_mat_khau": "Đổi mật khẩu",
    "mo_khoa": "Mở khóa",
}
# Quản trị làm qua CLI `legal-agent users` (auth._audit by_admin): không có người làm trong nhật ký
ADMIN_ACTIONS = frozenset({"tao_tai_khoan", "doi_mat_khau", "mo_khoa"})

_DECISIONS = {
    "chap_nhan": "Chấp nhận",
    "tu_choi": "Từ chối",
    "sua_chap_nhan": "Sửa rồi chấp nhận",
}
_LOGIN_FAILURES = {
    "khong_co_tai_khoan": "email không có tài khoản",
    "tai_khoan_ngung": "tài khoản đã ngừng",
}
_ROLES = {"chuyen_vien": "chuyên viên", "truong_phong": "trưởng phòng"}
_FORMATS = {
    "application/pdf": "PDF",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word",
}


def group_of(row: AuditLog) -> Group:
    for group, entity in _GROUP_ENTITIES.items():
        if row.entity_type == entity:
            return group  # type: ignore[return-value]
    return "tai_khoan"


def entries(
    session: Session,
    *,
    contract_id: int | None = None,
    actor_id: int | None = None,
    group: Group | None = None,
    before: int | None = None,
    limit: int = 50,
) -> tuple[list[AuditLog], int | None]:
    """Các dòng mới nhất trước, và mã để xem trang tiếp (cũ hơn) — None nếu đã hết."""
    query = select(AuditLog)
    if contract_id is not None:
        query = query.where(AuditLog.entity_type == "contract", AuditLog.entity_id == contract_id)
    if actor_id is not None:
        query = query.where(AuditLog.actor_id == actor_id)
    if group in _GROUP_ENTITIES:
        query = query.where(AuditLog.entity_type == _GROUP_ENTITIES[group])
    elif group == "tai_khoan":
        query = query.where(
            or_(
                col(AuditLog.entity_type).is_(None),
                col(AuditLog.entity_type).not_in(list(_GROUP_ENTITIES.values())),
            )
        )
    if before is not None:
        query = query.where(col(AuditLog.id) < before)
    rows = list(session.exec(query.order_by(col(AuditLog.id).desc()).limit(limit + 1)).all())
    if len(rows) > limit:
        return rows[:limit], rows[limit - 1].id
    return rows, None


# --- Câu mô tả ------------------------------------------------------------------------------


def describe(action: str, details: Mapping[str, Any], titles: Mapping[str, str]) -> str:
    """Một câu cho một dòng nhật ký. `titles`: mã item checklist → tên loại điều khoản. Dòng cũ
    thiếu trường nào thì bỏ phần đó, không lỗi."""
    write = _WRITERS.get(action)
    return write(details, titles) if write else ACTION_LABELS.get(action, action)


def _version(details: Mapping[str, Any], key: str = "version_no") -> str:
    return f" phiên bản {details[key]}" if details.get(key) is not None else ""


def _decimal(value: float, digits: int) -> str:
    """Dấu phẩy thập phân, bỏ số 0 thừa: 0.25 → "0,25"."""
    return f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")


def _size(size: Any) -> str:
    if not isinstance(size, int):
        return ""
    if size < 1024 * 1024:
        return f"{_decimal(max(size / 1024, 0.1), 1)} KB"
    return f"{_decimal(size / (1024 * 1024), 1)} MB"


def _upload(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    kind, size = _FORMATS.get(d.get("mime_type", ""), ""), _size(d.get("size_bytes"))
    facts = ", ".join(f for f in (kind, size) if f)
    text = f"Tải lên{_version(d)}" + (f" ({facts})" if facts else "")
    if d.get("tu_phien_ban") is not None:  # phiên bản mới của cùng hợp đồng (việc 5.1)
        text += f", sửa tiếp từ phiên bản {d['tu_phien_ban']}"
    if d.get("read_status") == "can_dong_y_ocr":
        text += "; bản scan, chờ đồng ý gửi OCR"
    if d.get("mo_lai"):
        text += "; mở lại hợp đồng đã duyệt để rà soát vòng mới"
    return text


def _draft(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    """Dự thảo soạn từ mẫu (việc 6.4): chỉ mã mẫu và các con số."""
    template = f" từ mẫu {d['mau']}" if d.get("mau") else ""
    from_request = f" ({d['tu_mo_ta']} từ mô tả)" if d.get("tu_mo_ta") else ""
    again = f" (soạn tiếp từ phiên bản {d['tu_phien_ban']})" if d.get("tu_phien_ban") else ""
    text = f"Soạn dự thảo{_version(d)}{again}{template}: điền {d.get('da_dien', 0)} thông tin"
    text += f"{from_request}, còn {d.get('o_trong', 0)} ô trống"
    if d.get("dieu_khoan_ua_dung"):
        text += f", thêm {d['dieu_khoan_ua_dung']} điều khoản ưa dùng"
    return (
        text + f"; tự rà soát: {d.get('rui_ro', 0)} rủi ro, {d.get('can_xem_xet', 0)} cần xem xét"
    )


def _pages(d: Mapping[str, Any]) -> str:
    return f" ({d['so_trang']} trang)" if d.get("so_trang") is not None else ""


def _ocr_consent(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    target = f" tới {d['gui_toi']}" if d.get("gui_toi") else ""
    return f"Đồng ý gửi bản scan{_version(d)}{_pages(d)}{target}"


def _review_started(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    party = f"; chỉ định Tập đoàn X là Bên {d['x_la_ben']}" if d.get("x_la_ben") else ""
    return f"Bắt đầu rà soát{_version(d)}{party}"


def _review_done(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    illegal = f" ({d['trai_luat']} trái luật)" if d.get("trai_luat") else ""  # việc 5.3
    needs = d.get("can_xem_xet", 0)
    text = f"Rà soát xong: {d.get('de_xuat', 0)} rủi ro{illegal}, {needs} cần xem xét"
    cost = d.get("chi_phi_usd")
    if isinstance(cost, int | float):
        text += f", chi phí {_decimal(cost, 3)} US$"
    if suspicious := d.get("cau_nghi_cai_lenh"):
        text += f"; {suspicious} câu nghi cài lệnh cho AI"
    if (base := d.get("dung_lai_tu_phien_ban")) is not None:  # việc 5.2
        text += (
            f"; dùng lại kết quả phiên bản {base} cho {d.get('phan_dung_lai', 0)}/"
            f"{d.get('so_phan', 0)} phần không đổi"
        )
        if kept := d.get("giu_quyet_dinh"):
            text += f", giữ {kept} quyết định"
    elif (base := d.get("toan_bo_so_voi_phien_ban")) is not None:
        text += f"; rà soát toàn bộ, không dùng lại kết quả phiên bản {base}"
    return text


def _review_failed(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    if d.get("ly_do") == "qua_han":
        return "Rà soát bị dừng giữa chừng (máy chủ khởi động lại hoặc chạy quá 60 phút)"
    return "Rà soát bị lỗi, không có kết quả"


def _decision(d: Mapping[str, Any], titles: Mapping[str, str]) -> str:
    item = d.get("item") or ""
    title = f" ({titles[item]})" if item in titles else ""
    verb = _DECISIONS.get(d.get("action", ""), "Quyết định")
    illegal = " — cảnh báo trái luật" if d.get("trai_luat") else ""  # việc 5.3
    return f"{verb} đề xuất {item}{title}".rstrip() + illegal


def _submit(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    again = " lại" if d.get("from") == "tra_lai" else ""
    return f"Trình{again} trưởng phòng{_version(d)}"


def _applied(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    text = f"Tạo bản đã duyệt{_version(d)}: {d.get('da_ap_dung', 0)} thay đổi đã áp dụng"
    if d.get("chua_ap_dung"):
        text += f", {d['chua_ap_dung']} cần sửa tay"
    return text


def _clause(d: Mapping[str, Any], titles: Mapping[str, str]) -> str:
    """Kho điều khoản ưa dùng (việc 6.1), vd: điều khoản #5 (CH-13, Phạt vi phạm)."""
    item = d.get("item") or ""
    facts = ", ".join(f for f in (item, titles.get(item, "")) if f)
    number = f" #{d['clause_id']}" if d.get("clause_id") is not None else ""
    return f"điều khoản{number}" + (f" ({facts})" if facts else "")


def _item(d: Mapping[str, Any], titles: Mapping[str, str]) -> str:
    """Ghi chú áp dụng (việc 6.2), vd: CH-13 (Phạt vi phạm)."""
    item = d.get("item") or ""
    title = titles.get(item, "")
    return f"{item} ({title})" if title else item


def _item_note(d: Mapping[str, Any], titles: Mapping[str, str]) -> str:
    verb = "Sửa ghi chú áp dụng" if d.get("replaces_id") is not None else "Viết ghi chú áp dụng"
    return f"{verb} cho {_item(d, titles)}"


def _login_failed(d: Mapping[str, Any], _: Mapping[str, str]) -> str:
    reason = d.get("ly_do")
    if reason == "sai_mat_khau":
        return "Đăng nhập sai mật khẩu" + (f" (lần {d['lan']})" if d.get("lan") else "")
    return f"Đăng nhập sai: {_LOGIN_FAILURES.get(reason or '', 'không rõ lý do')}"


def _fixed(text: str) -> Callable[[Mapping[str, Any], Mapping[str, str]], str]:
    return lambda _d, _t: text


_WRITERS: dict[str, Callable[[Mapping[str, Any], Mapping[str, str]], str]] = {
    "upload": _upload,
    "soan_du_thao": _draft,
    "dong_y_ocr": _ocr_consent,
    "doc_ocr": lambda d, _: f"Đọc xong bản scan{_version(d)}{_pages(d)}",
    "loi_ocr": lambda d, _: f"Google Document AI không đọc được bản scan{_version(d)}",
    "ra_soat": _review_started,
    "ra_soat_xong": _review_done,
    "ra_soat_loi": _review_failed,
    "quyet_dinh": _decision,
    "trinh": _submit,
    "duyet": lambda d, _: f"Duyệt hợp đồng{_version(d)}",
    "tra_lai": lambda d, _: f"Trả lại cho chuyên viên{_version(d)}",
    "ap_dung": _applied,
    "xoa_hop_dong": lambda d, _: (
        "Xóa hợp đồng theo yêu cầu"
        + (f" ({d['so_phien_ban']} phiên bản cùng file)" if d.get("so_phien_ban") else "")
    ),
    "de_nghi_kho": lambda d, t: f"Đề nghị đưa {_clause(d, t)} vào kho điều khoản ưa dùng",
    "duyet_kho": lambda d, t: f"Duyệt {_clause(d, t)} vào kho điều khoản ưa dùng",
    "tu_choi_kho": lambda d, t: f"Từ chối đưa {_clause(d, t)} vào kho điều khoản ưa dùng",
    "ngung_dung_kho": lambda d, t: f"Ngừng dùng {_clause(d, t)} trong kho điều khoản ưa dùng",
    "sua_kho": lambda d, t: (
        f"Sửa câu chữ trong kho điều khoản ưa dùng: {_clause(d, t)}"
        + (f" thay cho điều khoản #{d['thay_cho']}" if d.get("thay_cho") else "")
    ),
    "gop_kho": lambda d, t: (
        f"Gộp {_clause(d, t)} vào điều khoản #{d['vao']}"
        if d.get("vao")
        else f"Gộp {_clause(d, t)} vào một điều khoản khác"
    ),
    "ghi_chu_item": _item_note,
    "bo_ghi_chu_item": lambda d, t: f"Bỏ ghi chú áp dụng của {_item(d, t)}",
    "dang_nhap": _fixed("Đăng nhập"),
    "dang_xuat": _fixed("Đăng xuất"),
    "dang_nhap_sai": _login_failed,
    "dang_nhap_bi_chan": _fixed("Đăng nhập khi tài khoản đang bị khóa tạm — bị chặn"),
    "khoa_tai_khoan": lambda d, _: (
        "Khóa tài khoản"
        + (f" {d['phut']} phút" if d.get("phut") else "")
        + " do đăng nhập sai nhiều lần"
    ),
    "tao_tai_khoan": lambda d, _: (
        "Tạo tài khoản" + (f" ({_ROLES[d['role']]})" if d.get("role") in _ROLES else "")
    ),
    "doi_mat_khau": _fixed("Đổi mật khẩu"),
    "mo_khoa": _fixed("Mở khóa tài khoản"),
}
