"""Ẩn danh hóa nội dung hợp đồng trước khi gửi cho LLM bên ngoài, khôi phục khi nhận về.

Thay bằng ký hiệu như [BÊN_A_TÊN], [BÊN_B_2], [SỐ_1]:
- tên các bên và họ tên người (Ông/Bà …) trong phần thông tin các bên;
- giá trị các dòng thông tin các bên (mã số, địa chỉ, người đại diện, tài khoản, CCCD…), trừ các
  dòng không định danh được ai (chức vụ, giới tính, quốc tịch…);
- trong toàn văn: dãy từ 9 chữ số trở lên (MST, CCCD, số tài khoản), email, số điện thoại.

Số tiền, tỷ lệ, thời hạn được GIỮ NGUYÊN vì checklist cần chúng.

Giới hạn: chỉ GIẢM rủi ro. Nội dung điều khoản (giá, phạm vi công việc…) vẫn rời hệ thống, và tên
riêng xuất hiện ngoài phần thông tin các bên (vd tên dự án, địa danh) không được thay.
"""

import re
from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedParty

# Dòng thông tin không định danh được ai — giữ lại vì LLM cần (vd "Chức vụ: Giám đốc")
_KEEP_KEYS = ("chức vụ", "chức danh", "giới tính", "quốc tịch", "trình độ")
_MIN_LEN = 5  # giá trị quá ngắn ("Nam", "Có") thay vào sẽ phá hỏng câu chữ khác
_HONORIFIC_RE = re.compile(r"\b(?:Ông|Bà)\s+((?:[^\W\d_]+\s*){2,5})", re.IGNORECASE)
# Không bắt số nằm trong một số lớn hơn (vd "12.500.000"): trước/sau không được là chữ số, hay
# dấu chấm/phẩy liền với chữ số. Dấu chấm/phẩy cuối câu thì được.
_NOT_BEFORE = r"(?<!\d)(?<!\d[.,])"
_NOT_AFTER = r"(?![.,]?\d)"
_PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("SỐ", re.compile(_NOT_BEFORE + r"\d{9,}" + _NOT_AFTER)),
    ("ĐT", re.compile(_NOT_BEFORE + r"(?:\+84|0)\d{2,3}[ .]\d{3,4}[ .]?\d{3,4}" + _NOT_AFTER)),
]
_PLACEHOLDER_RE = re.compile(r"\[(?:BÊN_[AB]_\w+|EMAIL_\d+|SỐ_\d+|ĐT_\d+)\]")


def people(text: str) -> list[str]:
    """Họ tên người sau "Ông/Bà": các từ viết hoa chữ đầu liền nhau (ít nhất 2 từ)."""
    names = []
    for match in _HONORIFIC_RE.finditer(text):
        words = []
        for word in match.group(1).split():
            if not word[0].isupper():
                break
            words.append(word)
        if len(words) >= 2:
            names.append(" ".join(words))
    return names


class Redactor:
    """Bộ ẩn danh cho MỘT hợp đồng: cùng một giá trị luôn ra cùng một ký hiệu."""

    def __init__(self, parties: Sequence[ParsedParty]) -> None:
        self._mark: dict[str, str] = {}  # nguyên văn (chữ thường) → ký hiệu
        self._original: dict[str, str] = {}  # ký hiệu → nguyên văn
        self._counters: dict[str, int] = {}
        for party in parties:
            prefix = f"BÊN_{party.role}"
            self._register(party.name, prefix, mark=f"[{prefix}_TÊN]")
            for name in people(party.name):
                self._register(name, prefix)
            for key, value in party.details:
                if any(k in (key or "").lower() for k in _KEEP_KEYS):
                    continue
                for name in people(value):
                    self._register(name, prefix)
                self._register(value, prefix)
        # thay cụm dài trước để "Công ty ABC Hà Nội" không bị thay dở thành "[…] Hà Nội"
        keys = sorted(self._mark, key=len, reverse=True)
        self._literal = (
            re.compile("|".join(re.escape(k) for k in keys), re.IGNORECASE) if keys else None
        )

    def _register(self, value: str, prefix: str, mark: str | None = None) -> str | None:
        value = value.strip()
        if len(value) < _MIN_LEN:
            return None
        if value.lower() not in self._mark:
            if mark is None:
                self._counters[prefix] = self._counters.get(prefix, 0) + 1
                mark = f"[{prefix}_{self._counters[prefix]}]"
            self._mark[value.lower()] = mark
            self._original[mark] = value
        return self._mark[value.lower()]

    def redact(self, text: str) -> str:
        if self._literal:
            text = self._literal.sub(lambda m: self._mark[m.group(0).lower()], text)
        for kind, pattern in _PATTERNS:
            text = pattern.sub(lambda m, k=kind: self._register(m.group(0), k) or m.group(0), text)
        return text

    def restore(self, text: str) -> str:
        return _PLACEHOLDER_RE.sub(lambda m: self._original.get(m.group(0), m.group(0)), text)


class NoRedaction:
    """Dùng khi tắt ẩn danh hóa (LCA_LLM_REDACT=false)."""

    def redact(self, text: str) -> str:
        return text

    def restore(self, text: str) -> str:
        return text
