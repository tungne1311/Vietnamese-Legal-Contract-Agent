"""Tách cấu trúc hợp đồng từ các dòng chữ + bảng (đã đọc từ .docx, .pdf hoặc OCR).

Đi lần lượt qua 5 phần của một hợp đồng Việt Nam:

    đầu      quốc hiệu, tên hợp đồng, "Số: …", các dòng "Căn cứ …", "Hôm nay … chúng tôi gồm:"
    các bên  nhãn bên ("BÊN MUA (Bên A):", "NGƯỜI LAO ĐỘNG:"), tên, các dòng "Khóa: giá trị"
    thân     "Điều 5. Tên" / "ĐIỀU 5: TÊN" → khoản ("5.1.", "1.", "(1)") → điểm ("a)")
    chữ ký   "ĐẠI DIỆN BÊN A …" (thường là một bảng) — giữ lại trong `signature`
    phụ lục  "PHỤ LỤC …": các đoạn + bảng

Không dựa vào định dạng (in đậm, cỡ chữ) vì bản PDF/OCR không còn giữ được.
"""

import re
from collections.abc import Iterable, Sequence

from legal_agent.contract_reader.models import (
    Block,
    ParsedAppendix,
    ParsedArticle,
    ParsedClause,
    ParsedContract,
    ParsedParty,
    ParsedPoint,
    ReaderNote,
    TableBlock,
)

_HEADER_NOISE_RE = re.compile(
    r"^(CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM|Độc lập\s*[-–—]\s*Tự do\s*[-–—]\s*Hạnh phúc"
    r"|[-–—_=*.~o0O\s]+)$",
    re.IGNORECASE,
)
_TITLE_RE = re.compile(r"^HỢP ĐỒNG\b")
_NUMBER_RE = re.compile(r"^S[ốỐ]\s*[:：]")  # "Số:" hoặc "SỐ:"
# "Căn cứ" — kể cả khi bản scan mờ bị OCR đọc thành "Cân cử", "Cần cử", "Căn cử" (việc 7.3):
# dòng căn cứ đọc sai bị bỏ, và bước kiểm tra văn bản hết hiệu lực (việc 5.4, legal_bases.py)
# không thấy văn bản đó.
BASIS_WORD = r"C[aăâàằầáắấảẳẩãẵẫạặậ]n\s+c[uưúứùừủửũữụự]"
# Dòng căn cứ, kể cả có gạch đầu dòng ("- Căn cứ …") và dòng "Xét …" (nhu cầu, đề nghị của các bên)
_BASIS_RE = re.compile(rf"^(?:[-–+•*]\s*)?(?:{BASIS_WORD}|Xét)\b")
_INTRO_RE = re.compile(r"chúng tôi gồm|^Hôm nay\b", re.IGNORECASE)
# Nhãn một bên (có thể có số thứ tự đứng trước: "1.BÊN MUA (BÊN A) :", "1. BÊN A: …"):
#   viết HOA ở đầu dòng            "BÊN MUA (sau đây gọi là “Bên A”):", "NGƯỜI LAO ĐỘNG:"
#   chữ thường, ngay sau là : / (   "Bên A : CÔNG TY …"
#   vai trò + "(… Bên A)"           "Chủ đầu tư (sau đây gọi là Bên A)", "NHÀ THẦU (BÊN B): …"
_PARTY_NUMBERING_RE = re.compile(r"^(?:\d{1,2}|[IVX]{1,4})[.)]\s*(?=\S)")
# Bản scan mờ hay đọc "BÊN A" thành "BẾN A"/"BEN A" (việc 7.3) — nhãn đọc sai là mất cả một bên.
# Chữ đọc sai dấu chỉ được nhận khi ngay sau là A/B, để không nhận nhầm tên riêng ("BẾN THÀNH").
_PARTY_RE = re.compile(r"^(BÊN\b|B[EẾỀỂỄỆ]N\s+[AB](?!\w)|NGƯỜI SỬ DỤNG LAO ĐỘNG|NGƯỜI LAO ĐỘNG)")
# Ngoặc phải KẾT THÚC nhãn (sau đó là ":" hoặc hết dòng) — để không nhận nhầm câu bị ngắt dòng
# kiểu "Bên B (kể cả ngoài giờ làm việc) và cung cấp …" trong thân hợp đồng.
_PARTY_MIXED_CASE_RE = re.compile(r"^Bên\s+[AB]\s*(?::|\([^()]{0,40}\)\s*(?::|$))")
_PARTY_ROLE_IN_PARENS_RE = re.compile(
    r"^[^:()]{2,60}\(\s*(?:(?:sau đây\s+)?(?:được\s+)?gọi(?:\s+tắt)?\s+là\s+)?"
    r"[“\"]?\s*Bên\s*[“\"]?\s*[AB]\s*[”\"]?\s*\)\s*(?::|$)",
    re.IGNORECASE,
)
# Phần sau dấu ":" chỉ là tên vai trò, chưa phải tên bên: "BÊN A: BÊN SỬ DỤNG DỊCH VỤ"
_ROLE_DESCRIPTION_RE = re.compile(r"^(BÊN|NGƯỜI)\b")
_ROLE_RE = re.compile(r"\bB[eêếềểễệ]n\s*[“\"]?\s*([AB])(?!\w)", re.IGNORECASE)
_LEAD_IN_RE = re.compile(
    r"(thỏa thuận|thoả thuận|thống nhất|đồng ý)\b.*\b(ký kết|giao kết|điều khoản)", re.IGNORECASE
)
# Câu dẫn thường mở đầu như thế này — PDF/OCR không được nối nó vào dòng thông tin phía trên
_LEAD_IN_START_RE = re.compile(
    r"^(Hai|Các) bên\b|^Sau khi (bàn bạc|thỏa thuận|thoả thuận)", re.IGNORECASE
)
# "Điều" / "ĐIỀU" — kể cả khi OCR đọc sai dấu ở bản scan mờ ("Diều", "DIỀU", "ĐIÊU", "DIỆU", việc
# 7.3): chỉ một tiêu đề đọc sai là mọi Điều phía sau bị bỏ theo, vì Điều sau phải đúng số tiếp theo.
# Vẫn chỉ nhận khi đúng số thứ tự tiếp theo và có tên Điều / viết hoa — trích dẫn không lọt vào.
_ARTICLE_WORD = r"(?:[ĐD][iìíỉĩị][eèéẻẽẹêềếểễệ][uùúủũụ]|[ĐD][IÌÍỈĨỊ][EÈÉẺẼẸÊỀẾỂỄỆ][UÙÚỦŨỤ])"
_ARTICLE_RE = re.compile(rf"^{_ARTICLE_WORD}\s+(\d+[a-z]?)\s*(?:[.:\-–—]\s*(.*))?$")
_APPENDIX_RE = re.compile(r"^PHỤ LỤC\b")
MAX_SIGNATURE_LINES = 30  # bản scan có thể kéo theo chữ rác sau khối ký tên
_SIGNATURE_RE = re.compile(r"^(ĐẠI DIỆN\b|\(Ký\b)")
# Dòng chữ ký khi bảng chữ ký bị PDF/OCR biến thành dòng chữ: viết HOA toàn bộ
_SIGNATURE_LINE_RE = re.compile(r"^(ĐẠI DIỆN|NGƯỜI SỬ DỤNG LAO ĐỘNG|NGƯỜI LAO ĐỘNG|BÊN [AB]\b)")
_BULLET_RE = re.compile(r"^[-–•+]\s+")
# Dòng thông tin các bên ("Địa chỉ: …", "Người đại diện: …") — PDF/OCR không được nối vào dòng trước
_DETAIL_START_RE = re.compile(
    r"^(Mã số|MST|Địa chỉ|Trụ sở|Điện thoại|Fax|E-?mail|Website|Số tài khoản|Tài khoản"
    r"|Người đại diện|Đại diện|Chức vụ|Chức danh|Người giao kết|Giấy ủy quyền|Văn bản ủy quyền"
    r"|Ngày sinh|Giới tính|Quốc tịch|Nơi cư trú|Địa chỉ thường trú|Hộ khẩu|Số định danh|Số CCCD"
    r"|CCCD|CMND|Căn cước|Trình độ|Nghề nghiệp)\b[^:]{0,60}:",
    re.IGNORECASE,
)
# Khoản: "9.2." / "9.2" / "9A.2." (Điều chèn thêm) / "2." / "2)" / "(2)" — số khoản là số cuối
_CLAUSE_RE = re.compile(r"^(?:(\d{1,2}[A-Za-zđĐ]?)\.(\d{1,2})\.?|(\d{1,2})[.)]|\((\d{1,2})\))\s+")
_POINT_RE = re.compile(r"^([a-zđ])[).]\s+")
_DETAIL_RE = re.compile(r"^([^:]{2,80}?)\s*:\s*(.+)$")
# Dòng mang TÊN của bên khi nhãn chưa có tên: "Tên nhà thầu: …", "Ông/bà: …", "Cơ quan, đơn vị: …"
_NAME_KEY_RE = re.compile(
    r"^(Tên|Họ (và )?tên|Ông\s*/\s*bà|Ông\s*\(\s*bà\s*\)|Cơ quan\s*[,/]\s*đơn vị)\b",
    re.IGNORECASE,
)


# Mục thông tin thứ hai nằm lẫn trong giá trị của mục trước (PDF/OCR gộp dòng, hoặc hợp đồng viết
# chung một dòng): "Nơi mở tài khoản: …… Đại diện theo pháp luật: ……", "Ông A Chức vụ: Giám đốc"
_EMBEDDED_DETAIL_RE = re.compile(
    r"(?<=\S)\s+(?=(?:Người đại diện|Đại diện|Chức vụ|Chức danh|Địa chỉ|Điện thoại|Mã số"
    r"|MST|Số tài khoản|Tài khoản|E-?mail|Fax|Ngày sinh|Giới tính|Quốc tịch|Nơi cư trú"
    r"|Số CCCD|CCCD|CMND|Căn cước|Nghề nghiệp)\b[^:]{0,60}:)"
)


def split_details(key: str, value: str) -> list[tuple[str, str]]:
    """Tách "Khóa: giá trị Khóa2: giá trị2" thành nhiều mục."""
    pieces = _EMBEDDED_DETAIL_RE.split(value)
    details = [(key, pieces[0].strip())]
    for piece in pieces[1:]:
        sub_key, _, sub_value = piece.partition(":")
        details.append((sub_key.strip(), sub_value.strip()))
    return details


def is_party_label(text: str) -> bool:
    """Dòng mở đầu thông tin một bên. Không nhận dòng "Căn cứ …" có nhắc tới "(Bên B)"."""
    core = _PARTY_NUMBERING_RE.sub("", text, count=1)
    if _BASIS_RE.match(core):
        return False
    return bool(
        _PARTY_RE.match(core)
        or _PARTY_MIXED_CASE_RE.match(core)
        or _PARTY_ROLE_IN_PARENS_RE.match(core)
    )


def starts_block(text: str) -> bool:
    """Dòng mở đầu một khối mới — không được nối vào dòng trước khi gộp dòng PDF."""
    return (
        is_article_heading(text)
        or is_signature_line(text)
        or (text[:1].isupper() and bool(_LEAD_IN_START_RE.match(text)))
        or any(
            pattern.match(text)
            for pattern in (
                _CLAUSE_RE,
                _POINT_RE,
                _BULLET_RE,
                _APPENDIX_RE,
                _SIGNATURE_RE,
                _BASIS_RE,
                _NUMBER_RE,
                _TITLE_RE,
            )
        )
        or is_party_label(text)
    )


def is_article_heading(text: str) -> bool:
    """“Điều 5. Tên” hoặc “ĐIỀU 5” (tên ở dòng sau) — không phải “…theo Điều 5.” bị ngắt dòng."""
    m = _ARTICLE_RE.match(text)
    return bool(m and (m.group(2) or text.isupper()))


def is_signature_line(text: str) -> bool:
    return bool(_SIGNATURE_RE.match(text) or (_SIGNATURE_LINE_RE.match(text) and text.isupper()))


def parse_contract(
    blocks: Iterable[Block],
    *,
    source: str,
    source_format: str,
    x_tax_codes: Sequence[str] = (),
    x_name_pattern: str | None = None,
) -> ParsedContract:
    parser = _Parser(ParsedContract(source=source, source_format=source_format))
    notes = []
    for block in blocks:
        if isinstance(block, TableBlock):
            parser.table(block.rows)
        elif isinstance(block, ReaderNote):
            notes.append(block.text)
        elif text := " ".join(block.text.split()):
            parser.line(text)
    contract = parser.contract
    contract.warnings[:0] = notes
    mark_x(contract.parties, x_tax_codes, x_name_pattern)
    if not contract.articles:
        contract.warnings.append("Không nhận ra Điều nào (tiêu đề dạng “Điều 1. …”)")
    if len(contract.parties) != 2:
        contract.warnings.append(f"Nhận ra {len(contract.parties)} bên, cần đúng 2")
    return contract


def mark_x(parties: list[ParsedParty], tax_codes: Sequence[str], name_pattern: str | None) -> None:
    """Đánh dấu bên là X: có mã số thuế của X, hoặc tên khớp mẫu tên của X."""
    name_re = re.compile(name_pattern) if name_pattern else None
    for party in parties:
        values = " ".join(v for _, v in party.details)
        by_code = any(code in values for code in tax_codes)
        party.is_x = by_code or bool(name_re and name_re.search(party.name))


class _Parser:
    def __init__(self, contract: ParsedContract) -> None:
        self.contract = contract
        self.phase = "header"  # header → parties → body → signature → appendix
        self.awaiting_name = False
        self.awaiting_title = False

    # --- dòng chữ --------------------------------------------------------------------

    def line(self, text: str) -> None:
        if self.phase in ("header", "parties", "body", "signature") and self._is_next_article(text):
            m = _ARTICLE_RE.match(text)
            self._start_article(m.group(1), m.group(2) or "")
            return
        if _APPENDIX_RE.match(text) and self.phase != "header":
            self.contract.appendices.append(ParsedAppendix(title=text))
            self.phase = "appendix"
            return
        getattr(self, f"_{self.phase}")(text)

    def _header(self, text: str) -> None:
        c = self.contract
        if _HEADER_NOISE_RE.match(text):
            return
        if is_party_label(text):
            self.phase = "parties"
            self._parties(text)
        elif c.title is None and _TITLE_RE.match(text):
            c.title = text
        elif c.number is None and _NUMBER_RE.match(text):  # trước: "SỐ: …" viết hoa toàn bộ
            c.number = text
        elif c.title and not (c.number or c.preamble or c.intro) and text.isupper():
            c.title = f"{c.title} {text}"  # tên hợp đồng xuống 2 dòng
        elif _BASIS_RE.match(text):
            c.preamble.append(text)
        elif _INTRO_RE.search(text):
            c.intro = text

    def _parties(self, text: str) -> None:
        parties = self.contract.parties
        is_detail = _DETAIL_START_RE.match(
            text
        )  # "Người đại diện: … thống nhất …" vẫn là thông tin
        if _LEAD_IN_RE.search(text) and not self.awaiting_name and not is_detail:
            self.contract.lead_in = text
            return
        detail = _DETAIL_RE.match(text)
        if (
            self.awaiting_name
            and parties
            and not detail
            and text.isupper()
            and _ROLE_DESCRIPTION_RE.match(text)
            and not _ROLE_RE.search(text)
        ):  # nhãn hai dòng: "BÊN A" / "BÊN SỬ DỤNG DỊCH VỤ" — tên còn ở phía sau
            parties[-1].label = f"{parties[-1].label} {text}"
            return
        if is_party_label(text):
            label_text = _PARTY_NUMBERING_RE.sub("", text, count=1)
            label, _, rest = label_text.partition(":")
            rest = rest.strip()
            role = m.group(1).upper() if (m := _ROLE_RE.search(label)) else "AB"[len(parties) % 2]
            if rest.isupper() and _ROLE_DESCRIPTION_RE.match(rest) and not _ROLE_RE.search(rest):
                label, rest = f"{label.strip()}: {rest}", ""  # "BÊN A: BÊN SỬ DỤNG DỊCH VỤ"
            parties.append(
                ParsedParty(role=role, label=label_text if not rest else label.strip(), name=rest)
            )
            self.awaiting_name = not rest
            return
        if not parties:
            return
        party = parties[-1]
        if self.awaiting_name:
            if not detail and text.endswith(":"):
                return  # tiêu đề phương án "1.1. Đối với Cơ quan/Tổ chức…:" — tên ở dòng sau
            if detail and _NAME_KEY_RE.match(detail.group(1)):
                # "Cơ quan, đơn vị: …… Địa chỉ: ……" — mục dính phía sau là thông tin riêng
                (_, name), *rest = split_details(detail.group(1), detail.group(2).strip())
                party.name = name
                party.details.extend(rest)
            else:
                party.name = text
            self.awaiting_name = False
        elif not detail and not party.details and text.isupper():
            party.name = f"{party.name} {text}"  # tên dài xuống dòng
        elif detail:
            # giữ nguyên văn từng dòng; mục dính nhau được tách khi rà soát (split_details)
            party.details.append((detail.group(1).strip(), detail.group(2).strip()))
        else:  # dòng rời: nối vào giá trị trước đó
            key, value = party.details[-1] if party.details else ("", "")
            party.details[-1:] = [(key, f"{value} {text}".strip())]

    def _body(self, text: str) -> None:
        if is_signature_line(text):
            self.phase = "signature"
            self._signature(text)
            return
        if not self.contract.articles:  # dòng rời giữa phần các bên và Điều 1
            self.contract.lead_in = self.contract.lead_in or text
            return
        article = self.contract.articles[-1]
        if self.awaiting_title:
            self.awaiting_title = False
            if not starts_block(text) and text.upper() == text:
                article.title = text
                return
        _add_line(article, text)

    def _signature(self, text: str) -> None:
        """Khối chữ ký (chức danh, họ tên) cho tới phụ lục — giữ để rà soát thẩm quyền ký."""
        if len(self.contract.signature) < MAX_SIGNATURE_LINES:
            self.contract.signature.append(text)

    def _appendix(self, text: str) -> None:
        appendix = self.contract.appendices[-1]
        if (
            not (appendix.lines or appendix.tables)
            and text.isupper()
            and not text.startswith("STT")
        ):
            appendix.title = f"{appendix.title} {text}"  # tên phụ lục xuống dòng
        else:
            appendix.lines.append(text)

    def _is_next_article(self, text: str) -> bool:
        """Tiêu đề Điều và đúng số thứ tự tiếp theo (Điều 12 → 13), không phải trích dẫn."""
        if not is_article_heading(text):
            return False
        number = _ARTICLE_RE.match(text).group(1)
        if not self.contract.articles:
            return True
        previous = re.match(r"\d+", self.contract.articles[-1].number)
        current = re.match(r"\d+", number)
        return int(current.group()) == int(previous.group()) + 1 or (
            current.group() == previous.group() and number != self.contract.articles[-1].number
        )  # "Điều 7a" sau "Điều 7"

    def _start_article(self, number: str, title: str) -> None:
        if self.phase == "header" and not self.contract.parties:
            self.contract.warnings.append("Không thấy phần thông tin các bên trước Điều 1")
        self.contract.articles.append(ParsedArticle(number=number, title=title.strip(), lines=[]))
        self.awaiting_title = not title.strip()
        self.phase = "body"

    # --- bảng ------------------------------------------------------------------------

    def table(self, rows: list[list[str]]) -> None:
        cells = [" ".join(cell.split()) for row in rows for cell in row]
        if any(_SIGNATURE_RE.match(c) or c.startswith("NGƯỜI SỬ DỤNG LAO ĐỘNG") for c in cells):
            if self.phase != "appendix":  # bảng chữ ký của phụ lục thì bỏ qua
                self.phase = "signature"
                for row in rows:  # mỗi ô là một bên: giữ từng dòng trong ô (chức danh, họ tên)
                    for cell in row:
                        for line in cell.splitlines():
                            if line.strip():
                                self._signature(" ".join(line.split()))
            return
        clean = [[" ".join(cell.split()) for cell in row] for row in rows]
        if self.phase == "appendix":
            self.contract.appendices[-1].tables.append(clean)
        elif self.phase == "body" and self.contract.articles:
            self.contract.articles[-1].tables.append(clean)
        else:
            self.contract.warnings.append(f"Bỏ qua bảng ở phần {self.phase} ({len(rows)} hàng)")


def strip_clause_marker(text: str) -> str:
    """Đoạn không còn số khoản ở đầu ("3.1. Giá …" → "Giá …"), nhận số khoản y như khi đọc file —
    để so hai phiên bản mà đánh số lại khoản (Điều 3 thành Điều 4) không tính là sửa nội dung."""
    m = _CLAUSE_RE.match(text)
    return text[m.end() :] if m else text


def build_article(
    number: str, title: str, lines: Iterable[str], tables: Iterable[list[list[str]]] = ()
) -> ParsedArticle:
    """Một Điều dựng từ các đoạn có sẵn (vd sau khi áp dụng đề xuất sửa — việc 4.3): khoản / điểm
    được xếp y như khi đọc file."""
    article = ParsedArticle(number=number, title=title, lines=[], tables=list(tables))
    for line in lines:
        _add_line(article, line)
    return article


def _add_line(article: ParsedArticle, text: str) -> None:
    """Thêm một đoạn vào Điều và xếp nó vào khoản / điểm."""
    article.lines.append(text)
    clauses = article.clauses
    if m := _CLAUSE_RE.match(text):
        label = m.group(2) or m.group(3) or m.group(4)
        clauses.append(ParsedClause(label=label, marker=m.group(0).strip(), text=text[m.end() :]))
        return
    if p := _POINT_RE.match(text):
        if not clauses:
            clauses.append(ParsedClause(label=None, text=""))
        clauses[-1].points.append(ParsedPoint(label=p.group(1), text=text[p.end() :]))
        return
    last = clauses[-1] if clauses else None
    if last is None or last.label is None and not last.points:
        clauses.append(ParsedClause(label=None, text=text))  # đoạn không đánh số
    elif last.points:
        point = last.points[-1]
        if point.text.rstrip().endswith(".") and text[:1].isupper():
            clauses.append(ParsedClause(label=None, text=text))  # đoạn sau danh sách điểm
        else:
            point.text += f"\n{text}"
    else:
        last.text += f"\n{text}"  # khoản có nhiều đoạn
