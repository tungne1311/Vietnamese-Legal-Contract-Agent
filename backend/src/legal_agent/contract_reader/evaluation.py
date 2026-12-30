"""Chấm phần đọc hợp đồng bằng hợp đồng thử (data/contracts/) — đã biết đáp án.

File .docx/.pdf được sinh từ YAML, nên YAML là "đáp án": kết quả đọc phải ra đúng các bên,
đúng từng Điều (số, tên, nguyên văn), đúng phụ lục.

Ngoài các chỉ số đúng/sai, bộ chấm đo tỷ lệ ký tự đọc sai (CER) trên toàn bộ chữ của các
Điều — để thấy chất lượng OCR riêng với chuyện tách cấu trúc (một tiêu đề Điều đọc sai làm
"thiếu Điều" nhưng chữ vẫn có thể đúng gần hết).
"""

import difflib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.contracts.models import ContractDoc


@dataclass
class ReadingScore:
    doc_id: str
    articles_expected: int
    articles_found: int
    headings_ok: int = 0  # Điều đọc ra đúng số và đúng tên
    texts_ok: int = 0  # nội dung Điều khớp nguyên văn (không tính khoảng trắng)
    paragraphs_ok: int = 0  # … và tách đúng số đoạn
    title_ok: bool = False
    number_ok: bool = False
    parties_ok: bool = False  # đúng tên và đủ các mục thông tin của Bên A, Bên B
    x_party_ok: bool = False  # nhận đúng X là Bên nào
    preamble_ok: bool = False  # đủ các dòng "Căn cứ …" (để kiểm tra văn bản hết hiệu lực)
    appendices_ok: bool = False
    chars: int = 0  # số ký tự chữ của các Điều trong đáp án
    char_errors: int = 0  # số ký tự phải sửa (thêm, bớt, thay) để ra đúng đáp án
    problems: list[str] = field(default_factory=list)

    @property
    def perfect(self) -> bool:
        return not self.problems


def score_reading(parsed: ParsedContract, truth: ContractDoc) -> ReadingScore:
    found = {a.number: a for a in parsed.articles}
    score = ReadingScore(truth.id, len(truth.articles), len(parsed.articles))
    problems = score.problems
    expected_body = _body((a.number, a.title, a.text) for a in truth.articles)
    score.chars = len(expected_body)
    score.char_errors = char_errors(
        _body((a.number, a.title, a.text) for a in parsed.articles), expected_body
    )

    for expected in truth.articles:
        article = found.get(expected.number)
        if article is None:
            problems.append(f"thiếu Điều {expected.number}")
            continue
        if _same(article.title, expected.title, casefold=True):
            score.headings_ok += 1
        else:
            problems.append(f"Điều {expected.number}: tên “{article.title}” ≠ “{expected.title}”")
        if _same(article.text, expected.text):
            score.texts_ok += 1
            if len(article.lines) == len(expected.paragraphs):
                score.paragraphs_ok += 1
            else:
                got, want = len(article.lines), len(expected.paragraphs)
                problems.append(f"Điều {expected.number}: {got} đoạn ≠ {want}")
        else:
            diff = _first_diff(article.text, expected.text)
            problems.append(f"Điều {expected.number}: nội dung lệch — {diff}")
    extra = sorted(set(found) - {a.number for a in truth.articles})
    if extra:
        problems.append(f"thừa Điều {', '.join(extra)}")

    score.title_ok = _same(parsed.title or "", truth.title, casefold=True)
    score.number_ok = _same(parsed.number or "", truth.number or "")
    by_role = {p.role: p for p in parsed.parties}
    score.parties_ok = len(parsed.parties) == 2 and all(
        p.role in by_role
        and _same(by_role[p.role].name, p.name, casefold=True)
        and [_norm(k).casefold() for k, _ in by_role[p.role].details]
        == [_norm(k).casefold() for k, _ in p.details]  # đủ và đúng từng mục thông tin
        for p in truth.parties
    )
    score.x_party_ok = parsed.x_party == truth.x_party
    score.preamble_ok = len(parsed.preamble) == len(truth.preamble)
    score.appendices_ok = [_norm(a.title).casefold() for a in parsed.appendices] == [
        _norm(a.title).casefold() for a in truth.appendices
    ]
    for ok, label in (
        (score.title_ok, f"tên hợp đồng: “{parsed.title}”"),
        (score.number_ok, f"số hợp đồng: “{parsed.number}”"),
        (score.parties_ok, "các bên: " + "; ".join(f"{p.role}={p.name}" for p in parsed.parties)),
        (score.x_party_ok, f"X là Bên {parsed.x_party} ≠ {truth.x_party}"),
        (score.preamble_ok, f"căn cứ: đọc {len(parsed.preamble)}/{len(truth.preamble)} dòng"),
        (score.appendices_ok, "phụ lục: " + " | ".join(a.title for a in parsed.appendices)),
    ):
        if not ok:
            problems.append(label)
    return score


def summarize(scores: Sequence[ReadingScore]) -> dict[str, float]:
    """Tỷ lệ đúng trên toàn bộ: theo Điều và theo hợp đồng."""
    articles = sum(s.articles_expected for s in scores) or 1
    docs = len(scores) or 1
    return {
        "articles": articles,
        "headings": sum(s.headings_ok for s in scores) / articles,
        "texts": sum(s.texts_ok for s in scores) / articles,
        "paragraphs": sum(s.paragraphs_ok for s in scores) / articles,
        "titles": sum(s.title_ok for s in scores) / docs,
        "numbers": sum(s.number_ok for s in scores) / docs,
        "parties": sum(s.parties_ok for s in scores) / docs,
        "x_party": sum(s.x_party_ok for s in scores) / docs,
        "preamble": sum(s.preamble_ok for s in scores) / docs,
        "appendices": sum(s.appendices_ok for s in scores) / docs,
        "perfect": sum(s.perfect for s in scores) / docs,
        "cer": sum(s.char_errors for s in scores) / (sum(s.chars for s in scores) or 1),
    }


def char_errors(got: str, expected: str) -> int:
    """Số ký tự phải thêm, bớt hoặc thay để `got` thành `expected` (xấp xỉ khoảng cách sửa).

    Gióng hai chuỗi bằng difflib rồi cộng các đoạn khác nhau: đoạn thay tính theo chuỗi dài
    hơn. Không cần thư viện ngoài; với văn bản dài, kết quả sát khoảng cách Levenshtein.
    """
    if got == expected:
        return 0
    matcher = difflib.SequenceMatcher(None, got, expected, autojunk=False)
    return sum(
        max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"
    )


def _same(a: str, b: str, *, casefold: bool = False) -> bool:
    a, b = _norm(a), _norm(b)
    return a.casefold() == b.casefold() if casefold else a == b


def _norm(text: str) -> str:
    return " ".join(text.split())


def _body(articles: Iterable[tuple[str, str, str]]) -> str:
    """Chữ của các Điều theo thứ tự đọc ra, gộp khoảng trắng — để đo CER.

    Tên Điều so không phân biệt hoa thường (hợp đồng hay in hoa "ĐIỀU 5. THANH TOÁN"), như
    khi chấm tên Điều; nội dung so đúng từng ký tự.
    """
    return _norm(
        " ".join(f"Điều {number}. {title.casefold()} {text}" for number, title, text in articles)
    )


def _first_diff(got: str, expected: str, width: int = 30) -> str:
    got, expected = _norm(got), _norm(expected)
    i = next(
        (k for k, (x, y) in enumerate(zip(got, expected, strict=False)) if x != y),
        min(len(got), len(expected)),
    )
    start = max(0, i - 10)
    return f"đọc “…{got[start : i + width]}…” / đúng “…{expected[start : i + width]}…”"
