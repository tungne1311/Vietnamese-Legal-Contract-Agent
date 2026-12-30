"""Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md.

Một điều khoản vào kho qua ba bước:
1. `draft`: từ một quyết định "Sửa rồi chấp nhận" của chuyên viên phụ trách — câu đã sửa, thông tin
   riêng của hợp đồng (tên các bên, họ tên người, mã số, email, điện thoại, địa chỉ) thay bằng
   chỗ trống, tên các bên thành "Bên A" / "Bên B".
2. `propose`: chuyên viên xem, sửa câu chữ rồi đề nghị. Code kiểm lại câu gửi lên không còn tên,
   họ tên, mã số, email, điện thoại của hợp đồng gốc (địa chỉ, địa danh thì để người kiểm: "tại Hà
   Nội" có thể là chủ ý).
3. `review`: trưởng phòng duyệt hoặc từ chối (kèm lý do); đã duyệt thì vẫn ngừng dùng được.

Mỗi lần rà soát đọc các điều khoản đã duyệt (`approved_clauses`); bước đề xuất sửa đưa điều khoản
cùng loại hợp đồng + loại điều khoản cho LLM, trước điều khoản mẫu của X. Kho đổi không làm lần rà
soát bản sửa phải hỏi lại phần không đổi (việc 5.2): đoạn sửa cũ vẫn giữ, chỉ phần được hỏi lần này
dùng kho mới.

Nhật ký chỉ ghi mã và số — câu chữ của điều khoản nằm trong bảng `preferred_clauses`. Không phụ
thuộc FastAPI.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, or_, select

from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import (
    CONTRACT_TYPES,
    PREFERRED_CHARS,
    AuditLog,
    Contract,
    ContractVersion,
    Decision,
    PreferredClause,
    ReviewRun,
)
from legal_agent.db.models import Finding as FindingRow
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.llm.redact import PLACEHOLDER_RE, Redactor
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review.decisions import latest_decisions

Action = Literal["duyet", "tu_choi", "ngung_dung"]
Reason = Literal[
    "khong_co", "khong_duoc_phep", "khong_dung_duoc", "thong_tin_rieng", "trung", "sai_trang_thai"
]

# Ai đổi trạng thái thế nào: hành động → (trạng thái phải đang có, trạng thái mới, mã nhật ký)
_TRANSITIONS: dict[str, tuple[str, str, str]] = {
    "duyet": ("cho_duyet", "da_duyet", "duyet_kho"),
    "tu_choi": ("cho_duyet", "tu_choi", "tu_choi_kho"),
    "ngung_dung": ("da_duyet", "ngung_dung", "ngung_dung_kho"),
}
_STATUS_TEXT = {
    "cho_duyet": "đang chờ duyệt",
    "da_duyet": "đã duyệt",
    "tu_choi": "bị từ chối",
    "ngung_dung": "đã ngừng dùng",
}
_ACTION_TEXT = {"duyet": "duyệt", "tu_choi": "từ chối", "ngung_dung": "ngừng dùng"}
# Không phải loại điều khoản thật (rủi ro ngoài checklist): không có câu chữ ưa dùng
_NOT_CLAUSE_TYPES = frozenset({"ngoai_checklist"})
TITLE_CHARS = 200
_PARTY_NAME_RE = re.compile(r"\[BÊN_([AB])_TÊN\]")
_DIGITS_RE = re.compile(r"\d")
_MIN_ID_DIGITS = 9  # mã số thuế, số tài khoản, CCCD (giống llm/redact.py)


class LibraryRejected(Exception):
    """Không làm được: không có (khong_co), không phải người được làm (khong_duoc_phep), quyết
    định không đưa vào kho được (khong_dung_duoc), câu còn thông tin riêng (thong_tin_rieng), đã có
    trong kho (trung), sai trạng thái (sai_trang_thai)."""

    def __init__(self, message: str, reason: Reason):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Source:
    """Quyết định được đề nghị đưa vào kho, kèm đề xuất / lần rà soát / phiên bản / hợp đồng."""

    decision: Decision
    finding: FindingRow
    run: ReviewRun
    version: ContractVersion
    contract: Contract

    def parsed(self) -> ParsedContract:
        assert self.version.parsed is not None
        return ParsedContract.model_validate(self.version.parsed)


@dataclass(frozen=True)
class Draft:
    """Bản nháp để chuyên viên xem và sửa trước khi đề nghị."""

    contract_type: str
    clause_type: str
    x_party: str
    item: str
    title: str
    body: str


def load_source(session: Session, decision_id: int) -> Source | None:
    decision = session.get(Decision, decision_id)
    if decision is None:
        return None
    finding = session.get_one(FindingRow, decision.finding_id)
    run = session.get_one(ReviewRun, finding.run_id)
    version = session.get_one(ContractVersion, run.version_id)
    contract = session.get_one(Contract, version.contract_id)
    return Source(decision, finding, run, version, contract)


# --- Thông tin riêng ------------------------------------------------------------------------


def _redactor(contract: ParsedContract) -> Redactor:
    return Redactor(contract.parties, contract.signature)


def anonymize(text: str, contract: ParsedContract) -> str:
    """Câu của hợp đồng gốc → câu dùng chung: tên các bên thành "Bên A" / "Bên B", họ tên, mã số,
    địa chỉ, email, điện thoại thành "[…]" (chỗ LLM điền bằng thông tin của hợp đồng sau)."""
    redacted = _redactor(contract).redact(text)
    redacted = _PARTY_NAME_RE.sub(lambda m: f"Bên {m.group(1)}", redacted)
    return PLACEHOLDER_RE.sub("[…]", redacted)


def private_info(text: str, contract: ParsedContract) -> list[str]:
    """Loại thông tin riêng của hợp đồng gốc còn trong câu — rỗng: dùng chung được."""
    redactor = _redactor(contract)
    kinds: list[str] = []
    for mark, original in redactor.found(text):
        if mark.endswith("_TÊN]"):
            kind = "tên các bên"
        elif mark.startswith("[NGƯỜI_KÝ") or original.lower() in redactor.people:
            kind = "họ tên người"
        elif mark.startswith("[EMAIL"):
            kind = "email"
        elif mark.startswith("[ĐT"):
            kind = "số điện thoại"
        elif mark.startswith("[SỐ") or len(_DIGITS_RE.findall(original)) >= _MIN_ID_DIGITS:
            kind = "mã số thuế, số tài khoản hoặc số giấy tờ"
        else:
            continue  # địa chỉ, địa danh: bản nháp đã thay, chuyên viên giữ lại thì là chủ ý
        if kind not in kinds:
            kinds.append(kind)
    return kinds


# --- Đề nghị ----------------------------------------------------------------------------------


def x_party_of(source: Source) -> str | None:
    """X là Bên nào ở lần rà soát đó (người dùng chỉ định, hoặc hệ thống tự nhận ra)."""
    return source.run.diagnostics.get("x_party_override") or source.parsed().x_party


def draft(
    source: Source, items: Mapping[str, ChecklistItem], clause_names: Mapping[str, str]
) -> Draft:
    """Bản nháp từ câu đã sửa. Không đưa vào kho được → LibraryRejected(khong_dung_duoc)."""
    decision, finding = source.decision, source.finding
    if decision.action != "sua_chap_nhan" or not decision.edited_text:
        raise LibraryRejected(
            'Chỉ câu đã "Sửa rồi chấp nhận" mới đưa vào kho được', "khong_dung_duoc"
        )
    item = items.get(finding.item)
    clause_type = item.clause_type if item else None
    if not clause_type or clause_type in _NOT_CLAUSE_TYPES or clause_type not in clause_names:
        raise LibraryRejected(
            f"Đề xuất {finding.item} không thuộc một loại điều khoản trong checklist",
            "khong_dung_duoc",
        )
    contract_type = (source.run.profile or {}).get("contract_type")
    if contract_type not in CONTRACT_TYPES:
        raise LibraryRejected(
            "Lần rà soát này không xác định được loại hợp đồng", "khong_dung_duoc"
        )
    x_party = x_party_of(source)
    if x_party not in ("A", "B"):
        raise LibraryRejected(
            "Chưa rõ X là Bên nào trong hợp đồng này — chỉ định khi rà soát", "khong_dung_duoc"
        )
    return Draft(
        contract_type=contract_type,
        clause_type=clause_type,
        x_party=x_party,
        item=finding.item,
        title=clause_names[clause_type][:TITLE_CHARS],
        body=anonymize(decision.edited_text, source.parsed()),
    )


def _norm(text: str) -> str:
    return " ".join(text.split()).lower()


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    return text or None


def propose(
    session: Session,
    *,
    source: Source,
    user_id: int,
    title: str,
    body: str,
    note: str | None,
    items: Mapping[str, ChecklistItem],
    clause_names: Mapping[str, str],
) -> PreferredClause:
    """Chuyên viên phụ trách đề nghị đưa câu đã sửa (đã ẩn thông tin riêng) vào kho — commit."""
    decision, contract = source.decision, source.contract
    if contract.created_by != user_id or decision.decided_by != user_id:
        raise LibraryRejected(
            "Chỉ chuyên viên phụ trách, người đã sửa câu này, mới đề nghị đưa vào kho",
            "khong_duoc_phep",
        )
    assert decision.id is not None and source.finding.id is not None
    current = latest_decisions(session, [source.finding.id]).get(source.finding.id)
    if current is None or current.id != decision.id:
        raise LibraryRejected("Quyết định này đã được thay bằng quyết định khác", "khong_dung_duoc")
    base = draft(source, items, clause_names)
    title, body = (title or "").strip(), (body or "").strip()
    if not title or len(title) > TITLE_CHARS or not body or len(body) > PREFERRED_CHARS:
        raise LibraryRejected(
            f"Tên tối đa {TITLE_CHARS} ký tự, điều khoản tối đa {PREFERRED_CHARS} ký tự",
            "khong_dung_duoc",
        )
    if kinds := private_info(f"{title}\n{body}", source.parsed()):
        raise LibraryRejected(
            f"Câu còn thông tin riêng của hợp đồng ({', '.join(kinds)}): thay bằng “[…]” hoặc "
            "“Bên A” / “Bên B” trước khi đề nghị",
            "thong_tin_rieng",
        )
    roots = {decision.id, decision.carried_from_id or decision.id}
    existing = session.exec(
        select(PreferredClause).where(
            or_(
                col(PreferredClause.decision_id).in_(roots),
                (col(PreferredClause.contract_type) == base.contract_type)
                & (col(PreferredClause.clause_type) == base.clause_type)
                & col(PreferredClause.status).in_(("cho_duyet", "da_duyet")),
            )
        )
    ).all()
    for clause in existing:
        if clause.decision_id in roots:
            raise LibraryRejected(
                f"Câu này đã được đề nghị đưa vào kho (#{clause.id}, "
                f"{_STATUS_TEXT[clause.status]})",
                "trung",
            )
        if _norm(clause.body) == _norm(body):
            raise LibraryRejected(
                f"Kho đã có điều khoản này (#{clause.id}, {_STATUS_TEXT[clause.status]})", "trung"
            )
    clause = PreferredClause(
        contract_type=base.contract_type,
        clause_type=base.clause_type,
        x_party=base.x_party,
        title=title,
        body=body,
        note=_clean(note),
        item=base.item,
        contract_id=contract.id,
        decision_id=decision.id,
        proposed_by=user_id,
    )
    session.add(clause)
    try:
        session.flush()
    except IntegrityError:  # bấm hai lần cùng lúc: UNIQUE(decision_id)
        session.rollback()
        raise LibraryRejected("Câu này đã được đề nghị đưa vào kho", "trung") from None
    assert clause.id is not None
    session.add(
        AuditLog(
            actor_id=user_id,
            action="de_nghi_kho",
            entity_type="contract",
            entity_id=contract.id,
            details=_details(clause, finding_id=source.finding.id),
        )
    )
    session.commit()
    session.refresh(clause)
    return clause


def _details(clause: PreferredClause, **extra: int) -> dict[str, object]:
    """Mã và số cho nhật ký — không có câu chữ của điều khoản."""
    return {
        "clause_id": clause.id,
        "item": clause.item,
        "clause_type": clause.clause_type,
        "contract_type": clause.contract_type,
        **({"source_contract_id": clause.contract_id} if clause.contract_id else {}),
        **extra,
    }


# --- Duyệt ------------------------------------------------------------------------------------


def review(
    session: Session,
    *,
    clause_id: int,
    user_id: int,
    role: str,
    action: Action,
    note: str | None,
) -> PreferredClause:
    """Trưởng phòng duyệt / từ chối (bắt buộc lý do) điều khoản chờ duyệt, hoặc ngừng dùng (bắt
    buộc lý do) điều khoản đã duyệt — commit."""
    if role != "truong_phong":
        raise LibraryRejected("Chỉ trưởng phòng mới duyệt điều khoản vào kho", "khong_duoc_phep")
    clause = session.exec(
        select(PreferredClause).where(PreferredClause.id == clause_id).with_for_update()
    ).first()
    if clause is None:
        raise LibraryRejected("Không có điều khoản này trong kho", "khong_co")
    expected, status, log_action = _TRANSITIONS[action]
    if clause.status != expected:
        raise LibraryRejected(
            f"Điều khoản {_STATUS_TEXT[clause.status]}, không {_ACTION_TEXT[action]} được",
            "sai_trang_thai",
        )
    note = _clean(note)
    if action != "duyet" and note is None:
        raise LibraryRejected("Phải ghi lý do", "khong_dung_duoc")
    now = datetime.now(UTC)
    if action == "ngung_dung":
        clause.retired_by, clause.retired_at, clause.retire_note = user_id, now, note
    else:
        clause.reviewed_by, clause.reviewed_at, clause.review_note = user_id, now, note
    clause.status = status
    session.add(clause)
    session.add(
        AuditLog(
            actor_id=user_id,
            action=log_action,
            entity_type="preferred_clause",
            entity_id=clause.id,
            details=_details(clause),
        )
    )
    session.commit()
    session.refresh(clause)
    return clause


# --- Đọc --------------------------------------------------------------------------------------


def approved_clauses(session: Session) -> list[TemplateClause]:
    """Các điều khoản đã duyệt, cho MỘT lần rà soát (đọc lúc bắt đầu, không đổi giữa chừng)."""
    rows = session.exec(
        select(PreferredClause)
        .where(PreferredClause.status == "da_duyet")
        .order_by(col(PreferredClause.id))
    ).all()
    return [
        TemplateClause(
            template_id="KHO",
            contract_type=row.contract_type,
            x_party=row.x_party,
            article="",
            title=row.title,
            clause_types=(row.clause_type,),
            body=row.body,
            order=row.id or 0,
            preferred=True,
        )
        for row in rows
    ]


def visible_clauses(
    session: Session,
    *,
    user_id: int,
    role: str,
    status: str | None = None,
    contract_type: str | None = None,
    clause_type: str | None = None,
) -> Sequence[PreferredClause]:
    """Mới đề nghị trước. Trưởng phòng thấy hết; chuyên viên thấy điều khoản đã duyệt / ngừng dùng
    và các đề nghị của chính mình."""
    query = select(PreferredClause)
    if role != "truong_phong":
        query = query.where(
            or_(
                col(PreferredClause.status).in_(("da_duyet", "ngung_dung")),
                PreferredClause.proposed_by == user_id,
            )
        )
    if status is not None:
        query = query.where(PreferredClause.status == status)
    if contract_type is not None:
        query = query.where(PreferredClause.contract_type == contract_type)
    if clause_type is not None:
        query = query.where(PreferredClause.clause_type == clause_type)
    return session.exec(query.order_by(col(PreferredClause.id).desc())).all()


def clauses_of_decisions(
    session: Session, decisions: Iterable[Decision]
) -> dict[int, PreferredClause]:
    """Điều khoản đề nghị từ mỗi quyết định: {mã quyết định: điều khoản}. Quyết định giữ từ lần rà
    soát bản trước (việc 5.2) mang điều khoản của quyết định gốc."""
    roots = {d.id: d.carried_from_id or d.id for d in decisions if d.id is not None}
    if not roots:
        return {}
    rows = session.exec(
        select(PreferredClause).where(col(PreferredClause.decision_id).in_(set(roots.values())))
    ).all()
    by_root = {row.decision_id: row for row in rows}
    return {d: by_root[root] for d, root in roots.items() if root in by_root}
