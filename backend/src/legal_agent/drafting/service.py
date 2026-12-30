"""Soạn một dự thảo trọn vẹn, không phụ thuộc FastAPI: phiếu + mẫu → dự thảo → file Word → đọc lại
như một file tải lên → tự rà soát bằng các bước không cần LLM của đồ thị rà soát (Plan, xếp loại
Điều, rủi ro "thiếu", phần "Căn cứ"). Rà soát đầy đủ bằng LLM là nút "Rà soát" như mọi hợp đồng."""

import functools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from legal_agent import uploads
from legal_agent.config import Settings
from legal_agent.contract_reader import ParsedContract
from legal_agent.contracts.loader import load_contracts
from legal_agent.contracts.models import ContractDoc
from legal_agent.contracts.render import docx_bytes
from legal_agent.drafting.build import (
    Draft,
    DraftError,
    build_draft,
    count_blanks,
    drafting_problems,
    templates_by_id,
)
from legal_agent.drafting.values import Value
from legal_agent.knowledge.loader import load_knowledge
from legal_agent.knowledge.models import DraftForm, Drafting, Taxonomy
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review import review_contract


@dataclass(frozen=True)
class DraftKit:
    """Phiếu soạn + hợp đồng mẫu + taxonomy, đọc một lần cho cả tiến trình."""

    drafting: Drafting
    taxonomy: Taxonomy
    templates: dict[str, ContractDoc]

    def form(self, contract_type: str) -> DraftForm | None:
        return self.drafting.forms.get(contract_type)

    def template(self, contract_type: str) -> ContractDoc:
        return self.templates[self.drafting.forms[contract_type].template]

    def type_name(self, contract_type: str) -> str:
        name = self.taxonomy.contract_types[contract_type].name
        return name.split(" (")[0]  # "Hợp đồng mua bán hàng hóa (nhà cung cấp)" → bỏ phần ngoặc

    def blanks(self, contract_type: str) -> int:
        return count_blanks(self.template(contract_type))


@functools.lru_cache(maxsize=4)
def load_kit(knowledge_dir: Path, contracts_dir: Path) -> DraftKit:
    """Phiếu không khớp mẫu → DraftError (`legal-agent knowledge validate` chặn từ trước)."""
    kb = load_knowledge(knowledge_dir)
    if kb.drafting is None:
        raise DraftError("Chưa có phiếu soạn dự thảo (data/knowledge/drafting.yaml)")
    templates = templates_by_id(load_contracts(contracts_dir))
    problems = drafting_problems(kb.drafting, templates, set(kb.taxonomy.contract_types))
    if problems:
        raise DraftError("; ".join(problems))
    return DraftKit(kb.drafting, kb.taxonomy, templates)


def kit_for(settings: Settings) -> DraftKit:
    return load_kit(settings.knowledge_dir, settings.contracts_dir)


# --- Thông tin lưu kèm phiên bản dự thảo (contract_versions.draft) ----------------------------


class PlacedOut(BaseModel):
    id: int  # mã trong kho điều khoản ưa dùng
    article: str  # Điều của dự thảo nhận điều khoản


class SkippedOut(BaseModel):
    id: int
    reason: str


class SelfCheck(BaseModel):
    """Tự rà soát không LLM: mã item checklist (không có nội dung hợp đồng)."""

    findings: list[str]  # rủi ro đã kết luận (thiếu điều khoản / thông tin bắt buộc, căn cứ)
    needs_review: list[str]


class DraftInfo(BaseModel):
    """= contract_versions.draft: mẫu, mã thông tin, số ô trống, điều khoản ưa dùng, tự rà soát —
    và phiếu như người soạn đã điền (`entered`), để soạn tiếp phiên bản sau từ chính phiếu đó (việc
    6.5). Các giá trị đó cũng nằm trong nội dung hợp đồng của phiên bản; không bao giờ vào nhật
    ký."""

    contract_type: str
    template: str
    # mã → giá trị như người soạn nhập ("600 triệu"); bản soạn trước việc 6.5 không có
    entered: dict[str, str] = Field(default_factory=dict)
    filled: list[str]  # mã các thông tin đã điền
    from_request: list[str]  # trong đó: thông tin lấy từ mô tả bằng lời (LLM chép, code kiểm)
    left_blank: list[str]  # thông tin bắt buộc người soạn chọn để trống
    unused: list[str]  # đã đưa nhưng không có chỗ điền
    blanks_before: int
    blanks_after: int
    preferred: list[PlacedOut]
    skipped: list[SkippedOut]
    self_check: SelfCheck


@dataclass(frozen=True)
class DraftFile:
    draft: Draft
    data: bytes  # .docx
    parsed: ParsedContract
    info: DraftInfo


def self_check(contract: ParsedContract, toolkit: Any) -> SelfCheck:
    """Các bước không cần LLM của đồ thị rà soát, với đúng bộ công cụ của máy chủ."""
    result = review_contract(
        contract,
        toolkit.taxonomy,
        toolkit.items,
        toolkit.classifier,
        cited_laws=toolkit.cited_laws,
    )
    return SelfCheck(
        findings=sorted({f.item for f in result.findings if f.outcome == "finding"}),
        needs_review=sorted({f.item for f in result.findings if f.outcome == "needs_review"}),
    )


def read_docx(data: bytes, settings: Settings, x_party: str) -> ParsedContract:
    """Đọc lại file Word của dự thảo như một file tải lên — rà soát sau này đọc đúng bản này."""
    parsed = uploads.parse_upload(data, uploads.DOCX, "du-thao.docx", settings)
    if parsed.x_party is None and x_party in ("A", "B"):
        parsed = parsed.with_x_party(x_party)  # type: ignore[arg-type]
    return parsed


def make_draft(
    kit: DraftKit,
    contract_type: str,
    values: Mapping[str, Value],
    preferred: Sequence[TemplateClause],
    toolkit: Any,
    settings: Settings,
    *,
    left_blank: Sequence[str] = (),
    from_request: Sequence[str] = (),
    entered: Mapping[str, str] | None = None,
) -> DraftFile:
    form = kit.drafting.forms[contract_type]
    template = kit.template(contract_type)
    draft = build_draft(contract_type, form, template, values, preferred)
    data = docx_bytes(draft.doc)
    parsed = read_docx(data, settings, template.x_party)
    info = DraftInfo(
        contract_type=contract_type,
        template=template.id,
        entered={k: v.strip() for k, v in (entered or {}).items() if k in values},
        filled=draft.filled,
        from_request=sorted(set(from_request) & set(draft.filled)),
        left_blank=sorted(left_blank),
        unused=draft.unused,
        blanks_before=draft.blanks_before,
        blanks_after=draft.blanks_after,
        preferred=[PlacedOut(id=p.id, article=p.article) for p in draft.inserted],
        skipped=[SkippedOut(id=s.id, reason=s.reason) for s in draft.skipped],
        self_check=self_check(parsed, toolkit),
    )
    return DraftFile(draft, data, parsed, info)


def draft_title(kit: DraftKit, contract_type: str, draft: Draft) -> str:
    """ "Dự thảo hợp đồng dịch vụ – Công ty TNHH …" (tên bên kia khi đã điền)."""
    name = kit.type_name(contract_type)
    title = f"Dự thảo {name[0].lower()}{name[1:]}"
    template = kit.template(contract_type)
    other = "B" if template.x_party == "A" else "A"
    before, after = template.party(other).name, draft.doc.party(other).name
    if after != before and "[●]" not in after:
        title += f" – {after}"
    return " ".join(title.split())[:300]
