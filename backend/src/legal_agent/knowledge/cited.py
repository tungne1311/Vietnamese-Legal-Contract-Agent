"""Tra văn bản hay được viện dẫn ở phần "Căn cứ" của hợp đồng (việc 5.4) — docs/legal-bases.md.

Ghép danh mục ghi tay (cited_laws.yaml) với tình trạng lấy từ vbpl.vn (cited_laws_vbpl.json):
tìm văn bản theo số hiệu hoặc theo tên + năm, biết văn bản nào hết hiệu lực và văn bản nào đang
áp dụng thay nó.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from legal_agent.knowledge.models import (
    NAMED_TYPES,
    NO_NUMBER,
    NOT_IN_FORCE,
    CitedLaw,
    CitedLaws,
    VbplStatus,
    VbplStatuses,
)

_DASHES = str.maketrans({"–": "-", "—": "-", "‐": "-"})


def number_key(number: str) -> str:
    """Số hiệu để so: bỏ khoảng trắng, chữ hoa, Đ = D, các loại gạch như nhau.

    "145/2020/NĐ-CP", "145/2020/ND-CP", "145 / 2020 / nđ-cp" → "145/2020/ND-CP"."""
    text = "".join(number.translate(_DASHES).split()).upper()
    return text.replace("Đ", "D")


def name_key(name: str) -> str:
    """Tên để so: chữ thường, bỏ dấu, gộp khoảng trắng — "Bộ  Luật dân sự" → "bo luat dan su"."""
    text = unicodedata.normalize("NFD", name.replace("Đ", "D").replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


@dataclass(frozen=True)
class CitedDoc:
    """Một văn bản trong danh mục, kèm tình trạng trên vbpl.vn (None: chưa lấy)."""

    code: str
    law: CitedLaw
    vbpl: VbplStatus | None

    @property
    def issued(self) -> date | None:
        return self.vbpl.issued if self.vbpl else None

    def checked(self, default: date) -> date:
        """Ngày lấy tình trạng trên vbpl.vn của văn bản này."""
        return (self.vbpl.checked if self.vbpl else None) or default

    @property
    def vbpl_expired(self) -> bool:
        return self.vbpl is not None and self.vbpl.legal_force == NOT_IN_FORCE

    @property
    def expired(self) -> bool:
        """Hết hiệu lực: vbpl.vn ghi "Hết hiệu lực toàn bộ", hoặc kho luật có nguyên văn câu bãi
        bỏ (`ended_by`) — vbpl.vn có khi chậm cập nhật."""
        return self.vbpl_expired or self.law.ended_by is not None

    @property
    def label(self) -> str:
        """Cách gọi ngắn: "Bộ luật Dân sự số 33/2005/QH11", "Bộ luật Lao động năm 1994",
        "Nghị định số 05/2015/NĐ-CP"."""
        if self.law.number == NO_NUMBER:
            year = f" năm {self.issued.year}" if self.issued else ""
            return f"{self.law.name}{year}"
        return f"{self.law.name} số {self.law.number}"

    @property
    def cite_as(self) -> str:
        """Cách ghi trong đoạn sửa của phần "Căn cứ": luật ghi tên + số; Nghị định, Thông tư ghi
        thêm ngày, cơ quan ban hành, trích yếu."""
        if self.law.doc_type in NAMED_TYPES or not (self.law.issuer and self.law.about):
            return self.label
        day = f" ngày {self.issued:%d/%m/%Y}" if self.issued else ""
        return f"{self.label}{day} của {self.law.issuer} {' '.join(self.law.about.split())}"


class CitedLawIndex:
    """Danh mục văn bản + tình trạng hiệu lực, tra theo số hiệu hoặc tên + năm."""

    def __init__(self, laws: CitedLaws, statuses: VbplStatuses) -> None:
        self.checked = statuses.checked
        self.docs = {
            code: CitedDoc(code, law, statuses.documents.get(code))
            for code, law in laws.documents.items()
        }
        self._numbers: dict[str, CitedDoc] = {}
        self._names: dict[tuple[str, int], CitedDoc] = {}
        for doc in self.docs.values():
            for number in (doc.law.number, *doc.law.other_numbers):
                if number != NO_NUMBER:
                    self._numbers.setdefault(number_key(number), doc)
            if doc.law.doc_type in NAMED_TYPES and doc.issued:
                self._names.setdefault((name_key(doc.law.name), doc.issued.year), doc)

    def __bool__(self) -> bool:
        return bool(self.docs)

    def by_number(self, number: str) -> CitedDoc | None:
        return self._numbers.get(number_key(number))

    def by_name(self, name: str, year: int) -> CitedDoc | None:
        """Bộ luật / Luật / Pháp lệnh theo tên + năm thông qua ("Bộ luật Dân sự năm 2005")."""
        return self._names.get((name_key(name), year))

    def replacement(self, doc: CitedDoc) -> CitedDoc | None:
        return self.docs.get(doc.law.replaced_by) if doc.law.replaced_by else None

    def duplicates(self) -> list[str]:
        """Số hiệu, tên + năm trùng nhau giữa hai văn bản — cho bước kiểm tra kho tri thức."""
        seen: dict[str, str] = {}
        problems: list[str] = []
        for doc in self.docs.values():
            keys = [
                number_key(n) for n in (doc.law.number, *doc.law.other_numbers) if n != NO_NUMBER
            ]
            if doc.law.doc_type in NAMED_TYPES and doc.issued:
                keys.append(f"{name_key(doc.law.name)} {doc.issued.year}")
            for key in keys:
                if key in seen and seen[key] != doc.code:
                    problems.append(f"{doc.code} trùng '{key}' với {seen[key]}")
                seen.setdefault(key, doc.code)
        return problems
