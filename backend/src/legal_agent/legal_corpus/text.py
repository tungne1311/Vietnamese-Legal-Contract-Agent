"""Tiện ích xử lý chuỗi tiếng Việt dùng chung trong legal_corpus."""

import re
import unicodedata
from datetime import date


def slugify(text: str) -> str:
    """'Bộ luật Dân sự 91/2015/QH13' → 'bo-luat-dan-su-91-2015-qh13' (giống slug của vbpl.vn)."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# Một số văn bản gõ nhầm chữ Eth (Ð U+00D0, ð U+00F0) thay cho Đ/đ tiếng Việt (U+0110/U+0111)
_LOOKALIKES = str.maketrans({"Ð": "Đ", "ð": "đ", " ": " "})


def normalize_line(line: str) -> str:
    """Chuẩn hóa Unicode NFC, sửa ký tự nhìn giống, bỏ ký tự điều khiển, gộp khoảng trắng."""
    line = unicodedata.normalize("NFC", line).translate(_LOOKALIKES)
    line = "".join(ch for ch in line if ch in "\t" or unicodedata.category(ch)[0] != "C")
    return re.sub(r"\s+", " ", line).strip()


def parse_vn_date(text: str) -> date | None:
    """'14/12/2020' hoặc '14-12-2020' → date. Ngày giữ chỗ 01/01/1900 → None."""
    match = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if not match:
        return None
    day, month, year = (int(g) for g in match.groups())
    if year <= 1900:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None
