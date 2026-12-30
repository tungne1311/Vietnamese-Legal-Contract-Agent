"""Ẩn danh hóa nội dung hợp đồng trước khi gửi cho LLM bên ngoài, khôi phục khi nhận về.

Thay bằng ký hiệu như [BÊN_A_TÊN], [BÊN_B_2], [SỐ_1]:
- tên các bên và họ tên người (Ông/Bà …) trong phần thông tin các bên;
- họ tên người trong khối ký tên cuối hợp đồng (nhận theo họ phổ biến của người Việt);
- giá trị các dòng thông tin các bên (mã số, địa chỉ, tài khoản, CCCD…), trừ các mục không định
  danh được ai (chức vụ, giới tính, quốc tịch, thông tin ủy quyền…). Mục dính nhau trên một dòng
  ("Người đại diện: Bà … – Chức vụ: Giám đốc") được tách ra trước, nên chức vụ vẫn tới được LLM;
- một người luôn mang cùng một ký hiệu, dù xuất hiện ở dòng người đại diện hay ở khối ký tên;
- trong toàn văn: dãy từ 9 chữ số trở lên (MST, CCCD, số tài khoản), email, số điện thoại.

Số tiền, tỷ lệ, thời hạn được GIỮ NGUYÊN vì checklist cần chúng.

Giới hạn: chỉ GIẢM rủi ro. Nội dung điều khoản (giá, phạm vi công việc…) vẫn rời hệ thống, và tên
riêng xuất hiện ngoài phần thông tin các bên (vd tên dự án, địa danh) không được thay.
"""

import re
from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedParty
from legal_agent.contract_reader.structure import split_details

# Dòng thông tin không định danh được ai — giữ lại vì LLM cần (vd "Chức vụ: Giám đốc")
_KEEP_KEYS = ("chức vụ", "chức danh", "giới tính", "quốc tịch", "trình độ", "ủy quyền")
_HONORIFIC_WORD_RE = re.compile(r"\b(?:Ông|Bà)\b", re.IGNORECASE)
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
# Ký hiệu ẩn danh trong một đoạn văn bản (vd câu hỏi tra luật của bước rủi ro ngoài checklist bỏ
# chúng đi trước khi tìm — review/open_issues.py)
PLACEHOLDER_RE = re.compile(r"\[(?:BÊN_[AB]_\w+|NGƯỜI_(?:KÝ_)?\d+|EMAIL_\d+|SỐ_\d+|ĐT_\d+)\]")
_PLACEHOLDER_RE = PLACEHOLDER_RE
# Họ phổ biến của người Việt — để nhận họ tên trong khối ký tên (không có "Ông/Bà" đứng trước)
_SURNAME_LIST = (
    "nguyễn trần lê phạm hoàng huỳnh phan vũ võ đặng bùi đỗ hồ ngô dương lý đào đoàn vương "
    "trịnh đinh lâm phùng mai tô trương hà tạ cao lưu châu thái quách từ la kiều thạch tăng "
    "doãn chu lương triệu tôn khổng nghiêm giang lại"
)
_SURNAMES = frozenset(_SURNAME_LIST.split())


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


def _without(value: str, names: Sequence[str]) -> list[str]:
    """Các đoạn còn lại của một giá trị sau khi bỏ họ tên và chữ "Ông/Bà" đứng trước."""
    if not names:
        return [value]
    pattern = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    pieces = re.split(pattern, value, flags=re.IGNORECASE)
    return [
        piece
        for piece in (_HONORIFIC_WORD_RE.sub(" ", p).strip(" \t–—-,;:.()") for p in pieces)
        if piece
    ]


def _is_name_word(word: str) -> bool:
    return word.isalpha() and word[0].isupper()


def signature_names(lines: Sequence[str]) -> list[str]:
    """Họ tên trong khối ký tên: bắt đầu bằng một họ phổ biến, 2–5 từ viết hoa chữ đầu liền nhau.

    Hai tên chung một dòng (bảng chữ ký hai cột bị gộp) được tách ở họ của người thứ hai: một
    từ là họ, đứng sau ít nhất 3 từ và còn từ viết hoa theo sau. Tên trùng với một họ ("Nguyễn Thị
    Mai", "Trần Thu Hà") vì thế không bị cắt mất.
    """
    names = []
    for line in lines:
        words = line.split()
        i = 0
        while i < len(words):
            if words[i].lower() not in _SURNAMES or not words[i][0].isupper():
                i += 1
                continue
            j = i + 1
            while j < len(words) and j - i < 5 and _is_name_word(words[j]):
                starts_next_name = (
                    j - i >= 3
                    and words[j].lower() in _SURNAMES
                    and j + 1 < len(words)
                    and _is_name_word(words[j + 1])
                )
                if starts_next_name:
                    break
                j += 1
            if j - i >= 2:
                names.append(" ".join(words[i:j]))
            i = j
    return names


_KIND_TEXT = {
    "EMAIL": "email",
    "SỐ": "mã số thuế, số tài khoản hoặc số giấy tờ",
    "ĐT": "số điện thoại",
}


def private_patterns(text: str) -> list[str]:
    """Thông tin riêng nhận ra được mà không cần biết hợp đồng nào: họ tên sau "Ông/Bà", email,
    điện thoại, dãy từ 9 chữ số. Dùng cho văn bản đi kèm MỌI lần rà soát (ghi chú áp dụng của item
    checklist, việc 6.2). Tên công ty, địa chỉ thì không nhận ra được — người viết phải tự bỏ."""
    kinds = ["họ tên người"] if people(text) else []
    kinds += [_KIND_TEXT[kind] for kind, pattern in _PATTERNS if pattern.search(text)]
    return kinds


class Redactor:
    """Bộ ẩn danh cho MỘT hợp đồng: cùng một giá trị luôn ra cùng một ký hiệu."""

    def __init__(
        self,
        parties: Sequence[ParsedParty],
        signature: Sequence[str] = (),
        names: Sequence[str] = (),
    ) -> None:
        """names: họ tên người tìm được ở chỗ khác (văn bản tự do, `text_redactor`) → [NGƯỜI_n]."""
        self._mark: dict[str, str] = {}  # nguyên văn (chữ thường) → ký hiệu
        self._original: dict[str, str] = {}  # ký hiệu → nguyên văn
        self._counters: dict[str, int] = {}
        # họ tên người (chữ thường) — kho điều khoản ưa dùng chặn họ tên, còn địa chỉ thì không
        # (review/library.py)
        self.people: set[str] = set()
        for party in parties:
            prefix = f"BÊN_{party.role}"
            self._register(party.name, prefix, mark=f"[{prefix}_TÊN]")
            for name in people(party.name):
                self._register_person(name, prefix)
            for line_key, line_value in party.details:
                for key, value in split_details(line_key, line_value):
                    names = people(value)
                    for name in names:  # họ tên luôn được thay, kể cả trong mục được giữ
                        self._register_person(name, prefix)
                    if any(k in (key or "").lower() for k in _KEEP_KEYS):
                        continue
                    # phần còn lại của giá trị (địa chỉ, số tài khoản…) thay bằng ký hiệu riêng,
                    # để họ tên giữ đúng ký hiệu của người đó
                    for rest in _without(value, names):
                        self._register(rest, prefix)
        for name in signature_names(signature):
            self._register_person(name, "NGƯỜI_KÝ")
        for name in names:
            self._register_person(name, "NGƯỜI")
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

    def _register_person(self, name: str, prefix: str) -> None:
        if self._register(name, prefix) is not None:
            self.people.add(name.strip().lower())

    def redact(self, text: str) -> str:
        if self._literal:
            text = self._literal.sub(lambda m: self._mark[m.group(0).lower()], text)
        for kind, pattern in _PATTERNS:
            text = pattern.sub(lambda m, k=kind: self._register(m.group(0), k) or m.group(0), text)
        return text

    def restore(self, text: str) -> str:
        return _PLACEHOLDER_RE.sub(lambda m: self._original.get(m.group(0), m.group(0)), text)

    def found(self, text: str) -> list[tuple[str, str]]:
        """Các chỗ `redact` sẽ thay trong đoạn này: (ký hiệu, nguyên văn), mỗi ký hiệu một lần."""
        marks = dict.fromkeys(PLACEHOLDER_RE.findall(self.redact(text)))
        return [(mark, self._original[mark]) for mark in marks if mark in self._original]


def text_redactor(text: str) -> Redactor:
    """Bộ ẩn danh cho một đoạn văn bản tự do không gắn với hợp đồng nào (mô tả yêu cầu soạn dự
    thảo, việc 6.4): họ tên sau "Ông/Bà" hoặc bắt đầu bằng một họ phổ biến, email, điện thoại,
    dãy từ 9 chữ số. Tên công ty, địa chỉ không nhận ra được nên vẫn được gửi đi."""
    return Redactor([], names=[*people(text), *signature_names(text.splitlines())])


class NoRedaction:
    """Dùng khi tắt ẩn danh hóa (LCA_LLM_REDACT=false)."""

    def redact(self, text: str) -> str:
        return text

    def restore(self, text: str) -> str:
        return text
