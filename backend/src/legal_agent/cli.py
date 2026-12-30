"""Dòng lệnh: `legal-agent --help`."""

import json
import logging
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, TimeElapsedColumn, TimeRemainingColumn
from rich.table import Table

from legal_agent.cli_demo import demo_app
from legal_agent.cli_users import users_app
from legal_agent.config import Settings, get_settings
from legal_agent.contracts import (
    ContractFileError,
    load_contracts,
    load_long_contracts,
    render_docx,
    validate_contracts,
)
from legal_agent.knowledge import (
    KnowledgeFileError,
    load_knowledge,
    load_legal_sources,
    validate_knowledge,
)
from legal_agent.knowledge.validation import check_cited_law_texts
from legal_agent.legal_corpus import CorpusPipeline, CrawlResult, PoliteClient
from legal_agent.legal_corpus.chunking import (
    DEFAULT_MAX_CHARS,
    chunk_document,
    describe,
    uncovered_references,
)
from legal_agent.legal_corpus.citations import CitationError, LegalCorpus, check_references
from legal_agent.legal_corpus.models import LegalChunk

# legal_agent.retrieval (qdrant-client, torch) nạp chậm → chỉ import trong các lệnh `index`
if TYPE_CHECKING:
    import numpy as np

    from legal_agent.contract_reader import OcrEngine
    from legal_agent.knowledge.cited import CitedLawIndex
    from legal_agent.retrieval import Embedder, LegalIndex
    from legal_agent.review.agent import AgentReview, ContractAgent
    from legal_agent.review.open_issues import LawSearch

# Console Windows (hoặc output bị pipe) có thể dùng cp1252 → không in được tiếng Việt.
# Phải đặt ở mức module vì --help được xử lý trước cả callback.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(help="Công cụ dòng lệnh của Legal Contract Agent.", no_args_is_help=True)
knowledge_app = typer.Typer(
    help="Taxonomy, checklist và danh mục văn bản luật.", no_args_is_help=True
)
corpus_app = typer.Typer(help="Xây kho văn bản luật (crawl + tách cấu trúc).", no_args_is_help=True)
index_app = typer.Typer(
    help="Kho vector Qdrant: nhúng chunk, nạp, tìm kiếm, đánh giá.", no_args_is_help=True
)
contracts_app = typer.Typer(
    help="Hợp đồng mẫu của X và hợp đồng thử có nhãn đáp án.", no_args_is_help=True
)
app.add_typer(knowledge_app, name="knowledge")
app.add_typer(corpus_app, name="corpus")
app.add_typer(index_app, name="index")
app.add_typer(contracts_app, name="contracts")
review_app = typer.Typer(
    help="Rà soát hợp đồng: Plan, loại điều khoản, rủi ro thiếu; thêm --llm cho 66 item còn lại.",
    no_args_is_help=True,
)
app.add_typer(review_app, name="review")
drafts_app = typer.Typer(
    help="Soạn dự thảo từ hợp đồng mẫu của X (phiếu drafting.yaml).", no_args_is_help=True
)
app.add_typer(drafts_app, name="drafts")
app.add_typer(users_app, name="users")
app.add_typer(demo_app, name="demo")

console = Console()

X_PARTY_OPTION = typer.Option(
    "--x-party",
    help="A | B: bên đóng vai X (bên đang rà soát). Dùng cho hợp đồng thật không có Tập đoàn X.",
)


def _with_x_party(contract, x_party: str | None):
    """Ghi đè bên nào là X (mặc định: nhận ra theo mã số thuế / tên của X)."""
    if x_party is None:
        return contract
    if x_party not in ("A", "B"):
        console.print("[red]--x-party phải là A hoặc B[/red]")
        raise typer.Exit(1)
    return contract.with_x_party(x_party)


@app.callback()
def main(
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="In log chi tiết.")] = False,
):
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.INFO if verbose else logging.WARNING)


@app.command("openapi")
def openapi(
    check: Annotated[
        bool, typer.Option("--check", help="Chỉ kiểm tra file đã khớp với code, không ghi.")
    ] = False,
) -> None:
    """Xuất OpenAPI của API ra backend/openapi.json — nguồn sinh kiểu TypeScript cho giao diện.

    Đổi API (endpoint, model) xong thì chạy lệnh này, rồi `npm run gen:api` trong frontend/.
    Xem docs/api-client.md.
    """
    from legal_agent.api.main import OPENAPI_PATH, openapi_document

    document = openapi_document()
    current = OPENAPI_PATH.read_text(encoding="utf-8") if OPENAPI_PATH.exists() else ""
    shown = OPENAPI_PATH.relative_to(OPENAPI_PATH.parents[1]).as_posix()
    if check:
        if current != document:
            console.print(f"[red]{shown} chưa khớp với code[/red] — chạy: legal-agent openapi")
            raise typer.Exit(1)
        console.print(f"[green]OK[/green] — {shown} khớp với code")
        return
    if current == document:
        console.print(f"{shown} không đổi")
        return
    OPENAPI_PATH.write_text(document, encoding="utf-8", newline="\n")
    console.print(f"[green]Đã ghi[/green] {shown} — tiếp theo: cd frontend; npm run gen:api")


@knowledge_app.command("validate")
def knowledge_validate() -> None:
    """Kiểm tra taxonomy.yaml, checklist.yaml, legal_sources.yaml có khớp nhau không; style.yaml
    có đúng với hợp đồng mẫu của X không; drafting.yaml chỉ điền ô trống của mẫu."""
    from legal_agent.drafting.build import drafting_problems, templates_by_id
    from legal_agent.review.style import read_templates, template_problems

    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
    except KnowledgeFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    items, sources = kb.checklist.items, kb.legal_sources.sources
    report = validate_knowledge(kb)
    # Căn cứ pháp lý phải trỏ tới Điều/khoản/điểm có thật trong kho văn bản đã crawl
    corpus = LegalCorpus(settings.processed_dir / "legal")
    ref_errors, ref_todos = check_references({i.id: i.legal_basis for i in items}, corpus)
    report.errors.extend(ref_errors)
    report.todos.extend(ref_todos)
    # Văn bản ở phần "Căn cứ" (việc 5.4): câu bãi bỏ phải đúng là nói văn bản đó hết hiệu lực
    report.errors.extend(check_cited_law_texts(kb, corpus.cite))
    # Quy ước văn phong của X (việc 6.3) phải đúng với chính hợp đồng mẫu của X; phiếu soạn dự
    # thảo (việc 6.4) chỉ được điền ô trống của mẫu
    templates = []
    if kb.style is not None or kb.drafting is not None:
        try:
            docs = load_contracts(settings.contracts_dir)
        except ContractFileError as exc:
            report.errors.append(f"Không đọc được hợp đồng mẫu để đối chiếu: {exc}")
        else:
            if kb.style is not None:
                templates = read_templates(
                    docs, x_tax_codes=settings.x_tax_codes, x_name_pattern=settings.x_name_pattern
                )
                report.errors.extend(template_problems(kb.style, templates))
            if kb.drafting is not None:
                report.errors.extend(
                    drafting_problems(
                        kb.drafting, templates_by_id(docs), set(kb.taxonomy.contract_types)
                    )
                )

    policies = [i for i in items if i.is_policy]
    console.print(f"Taxonomy: {len(kb.taxonomy.clause_types)} loại điều khoản")
    console.print(
        f"Checklist: {sum(i.is_settled for i in items)}/{len(items)} item đã chốt — "
        f"{len(items) - len(policies)} có căn cứ luật "
        f"(đã đối chiếu {sum(i.verified for i in items if not i.is_policy)}), "
        f"{len(policies)} chính sách (đã phê duyệt {sum(i.approval is not None for i in policies)})"
    )
    console.print(
        f"Văn bản luật: {len(sources)}, đã đối chiếu {sum(s.verified for s in sources.values())}"
    )
    cited = kb.cited_laws.documents
    console.print(
        f"Văn bản ở phần căn cứ: {len(cited)}, tình trạng vbpl.vn ngày "
        f"{kb.vbpl_status.checked:%d/%m/%Y} ({len(kb.vbpl_status.documents)} văn bản)"
    )
    if kb.style is not None:
        console.print(
            f"Quy ước văn phong của X: {len(kb.style.contract_types)} loại hợp đồng, đối chiếu "
            f"{len(templates)} hợp đồng mẫu"
        )
    if kb.drafting is not None:
        forms = kb.drafting.forms.values()
        fields, places = sum(len(f.fields) for f in forms), sum(len(f.fill) for f in forms)
        console.print(
            f"Phiếu soạn dự thảo: {len(forms)} loại hợp đồng, {fields} thông tin, {places} chỗ điền"
        )
    for name, review in (("Checklist", kb.checklist.review), ("Văn bản", kb.legal_sources.review)):
        if review:
            console.print(f"Rà soát {name.lower()}: {review.date:%d/%m/%Y} — {review.reviewer}")

    if report.todos:
        console.print(f"\n[yellow]CẦN LÀM ({len(report.todos)}):[/yellow]")
        for todo in report.todos:
            console.print(f"  - {todo}")
    if not report.ok:
        console.print(f"\n[red]LỖI ({len(report.errors)}):[/red]")
        for error in report.errors:
            console.print(f"  - {error}")
        raise typer.Exit(1)
    console.print("\n[green]OK[/green] — không có lỗi nhất quán.")


@corpus_app.command("crawl")
def corpus_crawl(
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Chỉ xử lý mã này (lặp lại được), vd --only LTM2005."),
    ] = None,
    refresh: Annotated[bool, typer.Option(help="Tải lại kể cả khi đã có bản lưu.")] = False,
    check_status: Annotated[
        bool,
        typer.Option("--check-status/--no-check-status", help="Kiểm tra hiệu lực trên vbpl.vn."),
    ] = True,
) -> None:
    """Tải toàn văn các văn bản trong legal_sources.yaml và tách thành Điều/Khoản/Điểm."""
    settings = get_settings()
    try:
        sources = load_legal_sources(settings.knowledge_dir).sources
    except KnowledgeFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    if only:
        unknown = sorted(set(only) - set(sources))
        if unknown:
            console.print(f"[red]Mã không có trong legal_sources.yaml:[/red] {', '.join(unknown)}")
            raise typer.Exit(1)
        sources = {code: s for code, s in sources.items() if code in only}

    with PoliteClient(
        settings.user_agent,
        delay_seconds=settings.request_delay_seconds,
        timeout_seconds=settings.request_timeout_seconds,
        max_retries=settings.max_retries,
    ) as http:
        results = CorpusPipeline(settings, http).run(
            sources, refresh=refresh, check_status=check_status
        )

    _print_results(results)
    if any(r.error for r in results):
        raise typer.Exit(1)


@corpus_app.command("status")
def corpus_status(
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only", help="Chỉ lấy văn bản này (mã trong cited_laws.yaml, lặp lại được)."
        ),
    ] = None,
) -> None:
    """Lấy tình trạng hiệu lực của các văn bản trong cited_laws.yaml từ vbpl.vn (việc 5.4).

    Đọc khối JSON-LD trên trang văn bản (robots.txt cho phép), nghỉ giữa hai lần gọi như lệnh
    crawl; ghi vào data/knowledge/cited_laws_vbpl.json."""
    from datetime import date

    from legal_agent.knowledge import load_cited_laws, load_vbpl_status, save_vbpl_status
    from legal_agent.knowledge.models import VbplStatus, VbplStatuses
    from legal_agent.legal_corpus.sources.vbpl import parse_legislation_jsonld

    settings = get_settings()
    try:
        documents = load_cited_laws(settings.knowledge_dir).documents
        current = load_vbpl_status(settings.knowledge_dir)
    except KnowledgeFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    if only:
        unknown = sorted(set(only) - set(documents))
        if unknown:
            console.print(f"[red]Mã không có trong cited_laws.yaml:[/red] {', '.join(unknown)}")
            raise typer.Exit(1)
    wanted = {code: d for code, d in documents.items() if not only or code in only}

    found: dict[str, VbplStatus] = {}
    failed: list[str] = []
    with PoliteClient(
        settings.user_agent,
        delay_seconds=settings.request_delay_seconds,
        timeout_seconds=settings.request_timeout_seconds,
        max_retries=settings.max_retries,
    ) as http:
        for code, document in wanted.items():
            try:
                record = parse_legislation_jsonld(http.get(document.vbpl).text, document.vbpl)
            except Exception as exc:  # noqa: BLE001 — lỗi mạng của một văn bản không dừng cả lệnh
                failed.append(f"{code}: {exc}")
                continue
            if record is None:
                failed.append(f"{code}: trang không có khối JSON-LD Legislation")
                continue
            found[code] = VbplStatus(**record.model_dump(), checked=date.today())

    # Văn bản không lấy lần này giữ kết quả cũ; văn bản đã bỏ khỏi danh mục thì bỏ
    kept = {c: s for c, s in current.documents.items() if c in documents and c not in found}
    statuses = VbplStatuses(checked=date.today(), documents=dict(sorted((kept | found).items())))
    path = save_vbpl_status(settings.knowledge_dir, statuses)

    table = Table(title=f"Tình trạng hiệu lực trên vbpl.vn ({statuses.checked:%d/%m/%Y})")
    for column in ("Mã", "Số hiệu (vbpl.vn)", "Loại", "Ban hành", "Hiệu lực"):
        table.add_column(column)
    for code, status in found.items():
        same = status.number == documents[code].number
        table.add_row(
            code,
            status.number if same else f"[red]{status.number}[/red] (ghi {documents[code].number})",
            status.doc_type,
            f"{status.issued:%d/%m/%Y}" if status.issued else "—",
            status.legal_force_vi or "—",
        )
    console.print(table)
    console.print(f"Đã ghi {path}")
    if failed:
        console.print(f"[red]Không lấy được {len(failed)} văn bản:[/red]")
        for line in failed:
            console.print(f"  - {line}")
        raise typer.Exit(1)


@corpus_app.command("chunk")
def corpus_chunk(
    max_chars: Annotated[
        int, typer.Option(help="Độ dài tối đa phần nội dung của một chunk (ký tự).")
    ] = DEFAULT_MAX_CHARS,
) -> None:
    """Chia kho văn bản luật thành chunk → data/processed/legal/chunks.jsonl."""
    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
    except KnowledgeFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    # văn bản nào được dùng cho loại hợp đồng nào (theo taxonomy.contract_types.main_laws)
    applies_to: dict[str, list[str]] = {}
    for contract_type, info in kb.taxonomy.contract_types.items():
        for law in info.main_laws:
            applies_to.setdefault(law, []).append(contract_type)

    legal_dir = settings.processed_dir / "legal"
    corpus = LegalCorpus(legal_dir)
    table = Table(title=f"Chia chunk (tối đa {max_chars} ký tự nội dung)")
    for column in ("Mã", "Số Điều", "Chunk", "Điều phải tách", "Bỏ (bãi bỏ)", "Phụ lục"):
        table.add_column(column, justify="left" if column == "Mã" else "right")

    chunks = []
    for code in kb.legal_sources.sources:
        document = corpus.get(code)
        if document is None:
            table.add_row(code, "—", "[yellow]chưa có toàn văn[/yellow]", "", "", "")
            continue
        result = chunk_document(document, applies_to=applies_to.get(code), max_chars=max_chars)
        chunks += result.chunks
        table.add_row(
            code,
            str(len(document.articles)),
            str(len(result.chunks)),
            str(len(result.split_articles)),
            str(len(result.skipped_repealed)),
            str(sum(c.kind == "phu_luc" for c in result.chunks)),
        )

    output = legal_dir / "chunks.jsonl"
    with output.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(chunk.model_dump_json() + "\n")

    console.print(table)
    stats = describe(chunks)
    console.print(
        f"Tổng {stats['chunks']} chunk — nội dung: trung vị {stats['median_chars']} ký tự, "
        f"dài nhất {stats['max_chars']} ký tự (kèm heading: {stats['max_text_chars']})"
    )
    refs = {i.id: i.legal_basis for i in kb.checklist.items}
    missing = uncovered_references(chunks, refs)
    total_refs = sum(len(r) for r in refs.values())
    if missing:
        console.print(f"[red]{len(missing)} căn cứ checklist không có chunk chứa:[/red]")
        for item in missing:
            console.print(f"  - {item}")
        raise typer.Exit(1)
    console.print(
        f"[green]OK[/green] — {total_refs}/{total_refs} căn cứ checklist đều có chunk chứa."
    )
    console.print(f"Đã ghi: {output.relative_to(settings.data_dir).as_posix()}")


@corpus_app.command("cite")
def corpus_cite(
    refs: Annotated[list[str], typer.Argument(help="Tham chiếu, vd LTM2005#D301 BLLD2019#D21.1.đ")],
) -> None:
    """In nguyên văn Điều / khoản / điểm từ kho văn bản đã crawl."""
    corpus = LegalCorpus(get_settings().processed_dir / "legal")
    failed = False
    for ref in refs:
        console.rule(ref)
        try:
            console.print(corpus.cite(ref), markup=False, highlight=False)
        except CitationError as exc:
            console.print(f"[red]{exc}[/red]")
            failed = True
    if failed:
        raise typer.Exit(1)


@contracts_app.command("validate")
def contracts_validate() -> None:
    """Kiểm tra hợp đồng mẫu/thử khớp taxonomy + checklist và thống kê độ phủ của nhãn."""
    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        docs = load_contracts(settings.contracts_dir)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    report, coverage = validate_contracts(docs, kb)

    tests = [d for d in docs if d.kind == "test"]
    table = Table(title="Bộ hợp đồng")
    for column in (
        "Loại hợp đồng",
        "Mẫu",
        "Hợp đồng thử",
        "Rủi ro cài sẵn",
        "Bẫy",
        "Hợp đồng sạch",
    ):
        table.add_column(column, justify="left" if column == "Loại hợp đồng" else "right")
    for contract_type in kb.taxonomy.contract_types:
        group = [d for d in tests if d.contract_type == contract_type]
        table.add_row(
            contract_type,
            str(sum(d.kind == "template" and d.contract_type == contract_type for d in docs)),
            str(len(group)),
            str(sum(len(d.expected) for d in group)),
            str(sum(len(d.not_expected) for d in group)),
            str(sum(not d.expected for d in group)),
        )
    console.print(table)

    applicable = [i for i in kb.checklist.items if coverage.applicable[i.id]]
    at_least = {n: sum(coverage.positives[i.id] >= n for i in applicable) for n in (1, 2)}
    console.print(
        f"Độ phủ checklist: {at_least[1]}/{len(applicable)} item có ≥1 ví dụ rủi ro, "
        f"{at_least[2]}/{len(applicable)} item có ≥2 ví dụ"
    )
    if report.todos:
        console.print(f"\n[yellow]CẦN LÀM ({len(report.todos)}):[/yellow]")
        for todo in report.todos:
            console.print(f"  - {todo}")
    if not report.ok:
        console.print(f"\n[red]LỖI ({len(report.errors)}):[/red]")
        for error in report.errors:
            console.print(f"  - {error}")
        raise typer.Exit(1)
    console.print("\n[green]OK[/green] — nhãn khớp nội dung hợp đồng.")


@contracts_app.command("validate-real")
def contracts_validate_real(
    use_ocr: Annotated[
        bool,
        typer.Option(
            "--ocr/--no-ocr",
            help="OCR bản scan bằng Document AI (GỬI LÊN GOOGLE, không lưu kết quả) để kiểm tra "
            "trích dẫn.",
        ),
    ] = False,
) -> None:
    """Kiểm tra nhãn hợp đồng thật (data/contracts/real/labels/): item, Plan, trích dẫn.

    Trích dẫn được so với nguyên văn trong data/private/real/<id>/contract.pdf: PDF có chữ đọc
    trên máy; bản scan chỉ kiểm tra khi có --ocr.
    """
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.ocr import OcrError
    from legal_agent.contracts.real import (
        load_manifest,
        load_real_labels,
        validate_real_labels,
    )
    from legal_agent.review.agent import contract_parts, quote_in

    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        manifest = load_manifest(settings.contracts_dir)
        labels = load_real_labels(settings.contracts_dir)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    formats = {m["id"]: m.get("format") for m in manifest}
    ocr = _ocr(settings) if use_ocr else None  # không truyền cache_dir: không lưu OCR ra đĩa
    if use_ocr and ocr is None:
        console.print("[yellow]Chưa cấu hình Document AI (LCA_DOCAI_*) — bỏ qua bản scan.[/yellow]")
    cache: dict[str, dict[str, str] | None] = {}

    def article_text(contract_id: str, article: str) -> str | None:
        if contract_id not in cache:
            path = settings.data_dir / "private" / "real" / contract_id / "contract.pdf"
            scanned = formats.get(contract_id) != "text"
            if not path.exists() or (scanned and ocr is None):
                cache[contract_id] = None
            else:
                try:
                    contract = read_contract(path, ocr=ocr, x_tax_codes=[], x_name_pattern="$^")
                except (ContractReadError, OcrError) as exc:
                    console.print(f"[yellow]{contract_id}: không đọc được ({exc})[/yellow]")
                    cache[contract_id] = None
                else:
                    if scanned:
                        console.print(
                            f"{contract_id}: đọc bằng {contract.source_format} → "
                            f"{len(contract.articles)} Điều, {len(contract.parties)} bên, "
                            f"{len(contract.appendices)} phụ lục"
                            + (
                                f" · cảnh báo: {'; '.join(contract.warnings)}"
                                if contract.warnings
                                else ""
                            )
                        )
                    cache[contract_id] = {
                        p.label: f"{p.heading}\n{p.text}"
                        for p in contract_parts(contract)
                        if p.label
                    }
        parts = cache[contract_id]
        return None if parts is None else parts.get(article, "")

    errors, todos = validate_real_labels(
        labels, manifest, kb.checklist.items, article_text, quote_in
    )
    table = Table(title=f"Nhãn hợp đồng thật — {len(labels)}/{len(manifest)} hợp đồng")
    for column in ("ID", "Plan", "Rủi ro", "Bẫy", "Chấp nhận", "Trạng thái"):
        table.add_column(column)
    for label in labels:
        plan = f"{label.contract_type} · X=Bên {label.x_party} · {label.condition or '—'}"
        table.add_row(
            label.id,
            plan,
            str(len(label.expected)),
            str(len(label.not_expected)),
            str(len(label.acceptable)),
            label.status,
        )
    console.print(table)
    missing = sorted({m["id"] for m in manifest} - {lb.id for lb in labels})
    if missing:
        console.print(f"[yellow]Chưa gắn nhãn:[/yellow] {', '.join(missing)}")
    for todo in todos:
        console.print(f"[yellow]Cần làm:[/yellow] {todo}")
    for error in errors:
        console.print(f"[red]LỖI[/red] {error}")
    if errors:
        raise typer.Exit(1)
    console.print("[green]OK — nhãn hợp lệ.[/green]")


@contracts_app.command("render")
def contracts_render() -> None:
    """Sinh file .docx cho mọi hợp đồng → data/processed/contracts/ (hợp đồng dài: long/)."""
    settings = get_settings()
    try:
        docs = load_contracts(settings.contracts_dir)
        long_docs = load_long_contracts(settings.contracts_dir)
    except ContractFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    output = settings.processed_dir / "contracts"
    locked = []
    for doc in [*docs, *long_docs]:
        path = _docx_file(output, doc, long=doc in long_docs)
        try:
            render_docx(doc, path)
        except PermissionError:  # file đang mở trong Word
            locked.append(path.name)
    console.print(
        f"[green]OK[/green] — {len(docs) + len(long_docs) - len(locked)} file .docx trong "
        f"{output.relative_to(settings.data_dir).as_posix()}/"
    )
    if locked:
        console.print(f"[yellow]Không ghi được (đang mở trong Word?):[/yellow] {', '.join(locked)}")
        raise typer.Exit(1)


@contracts_app.command("read")
def contracts_read(
    path: Annotated[Path, typer.Argument(help="File hợp đồng .docx, .pdf hoặc ảnh scan.")],
    as_json: Annotated[bool, typer.Option("--json", help="In toàn bộ kết quả dạng JSON.")] = False,
    x_party: Annotated[str | None, X_PARTY_OPTION] = None,
) -> None:
    """Đọc một hợp đồng: các bên (ai là X), Điều → khoản → điểm, phụ lục."""
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.ocr import OcrError

    settings = get_settings()
    try:
        contract = read_contract(
            path,
            ocr=_ocr(settings),
            x_tax_codes=settings.x_tax_codes,
            x_name_pattern=settings.x_name_pattern,
        )
    except (ContractReadError, OcrError, OSError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    contract = _with_x_party(contract, x_party)
    if as_json:
        console.print_json(contract.model_dump_json())
        return

    console.print(
        f"[bold]{contract.title or '(không thấy tên hợp đồng)'}[/bold] — {contract.number or ''}"
    )
    console.print(f"Đọc từ: {contract.source} ({contract.source_format})")
    for party in contract.parties:
        mark = " [green]← X[/green]" if party.is_x else ""
        console.print(f"  Bên {party.role}: {party.name}{mark}")
    table = Table(title=f"{len(contract.articles)} Điều")
    for column in ("Điều", "Tên", "Khoản", "Điểm"):
        table.add_column(column, justify="right" if column in ("Khoản", "Điểm") else "left")
    for article in contract.articles:
        numbered = [c for c in article.clauses if c.label]
        table.add_row(
            article.number,
            article.title,
            str(len(numbered)),
            str(sum(len(c.points) for c in article.clauses)),
        )
    console.print(table)
    for appendix in contract.appendices:
        console.print(f"Phụ lục: {appendix.title} ({len(appendix.tables)} bảng)")
    for warning in contract.warnings:
        console.print(f"[yellow]Cảnh báo:[/yellow] {warning}")


@contracts_app.command("eval-read")
def contracts_eval_read(
    source_format: Annotated[
        str,
        typer.Option(
            "--format",
            help="docx | pdf | scan | scan_mo (scan mờ, việc 7.3); scan, scan_mo cần Document AI.",
        ),
    ] = "docx",
    long: Annotated[
        bool,
        typer.Option(
            "--long", help="Chấm hợp đồng thử dài (data/contracts/long/) thay cho bộ 35 hợp đồng."
        ),
    ] = False,
) -> None:
    """Chấm phần đọc hợp đồng: đọc file sinh từ hợp đồng mẫu/thử rồi so với YAML gốc."""
    import time

    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.evaluation import score_reading, summarize
    from legal_agent.contract_reader.ocr import OcrError
    from legal_agent.contract_reader.readers import BLURRY_WARNING

    if source_format not in SOURCE_FORMATS:
        console.print("[red]--format phải là docx, pdf, scan hoặc scan_mo[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    root = settings.processed_dir / "contracts"
    base = root / "long" if long else root
    scanned = source_format in ("scan", "scan_mo")
    ocr = _ocr(settings, cache_dir=root / "ocr_cache") if scanned else None
    if scanned and ocr is None:
        console.print(
            "[red]Chưa cấu hình Document AI[/red] (LCA_DOCAI_*) — xem docs/contract-reader.md"
        )
        raise typer.Exit(1)
    try:
        docs = (load_long_contracts if long else load_contracts)(settings.contracts_dir)
    except ContractFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    scores, missing, seconds, blurry = [], [], 0.0, 0
    for doc in docs:
        path = (
            base / f"{doc.id}.docx"
            if long and source_format == "docx"
            else _test_file(base, doc.id, doc.kind, source_format)
        )
        if not path.exists():
            missing.append(doc.id)
            continue
        started = time.perf_counter()
        try:
            parsed = read_contract(
                path,
                ocr=ocr,
                x_tax_codes=settings.x_tax_codes,
                x_name_pattern=settings.x_name_pattern,
            )
        except (ContractReadError, OcrError) as exc:
            console.print(f"[red]{doc.id}: {exc}[/red]")
            continue
        seconds += time.perf_counter() - started
        scores.append(score_reading(parsed, doc))
        blurry += any(w.startswith(BLURRY_WARNING) for w in parsed.warnings)
    if missing:
        console.print(
            f"[yellow]Chưa có file {source_format} cho {len(missing)} hợp đồng[/yellow] "
            "(docx: chạy `contracts render`; pdf/scan: xem docs/contract-reader.md)"
        )
    if not scores:
        raise typer.Exit(1)

    s = summarize(scores)
    table = Table(
        title=f"Đọc {len(scores)} hợp đồng ({source_format}), {int(s['articles'])} Điều, "
        f"{seconds:.1f} giây"
    )
    table.add_column("Chỉ số")
    table.add_column("Đúng", justify="right")
    for label, key in (
        ("Điều: đúng số và tên", "headings"),
        ("Điều: đúng nguyên văn", "texts"),
        ("Điều: đúng cách chia đoạn", "paragraphs"),
        ("Tên hợp đồng", "titles"),
        ("Số hợp đồng", "numbers"),
        ("Tên hai bên", "parties"),
        ("Nhận ra X là Bên nào", "x_party"),
        ("Phần căn cứ: đủ các dòng", "preamble"),
        ("Phụ lục", "appendices"),
        ("Hợp đồng đọc không sai chỗ nào", "perfect"),
    ):
        table.add_row(label, f"{s[key]:.1%}")
    table.add_row("Ký tự đọc sai (CER, càng thấp càng tốt)", f"{s['cer']:.2%}")
    if scanned:
        table.add_row("Có cảnh báo bản scan mờ", f"{blurry}/{len(scores)}")
    console.print(table)
    for score in scores:
        if not score.perfect:
            more = f" (+{len(score.problems) - 3})" if len(score.problems) > 3 else ""
            console.print(
                f"  [yellow]{score.doc_id}[/yellow]: {'; '.join(score.problems[:3])}{more}"
            )


@review_app.command("run")
def review_run(
    path: Annotated[Path, typer.Argument(help="File hợp đồng .docx, .pdf hoặc ảnh scan.")],
    embeddings: Annotated[
        bool,
        typer.Option(
            "--embeddings/--no-embeddings",
            help="Đọc nội dung (tầng 2) khi tên Điều không nói lên loại điều khoản.",
        ),
    ] = True,
    llm: Annotated[
        bool,
        typer.Option(
            "--llm/--no-llm",
            help="Rà soát thêm 66 item cần đọc hiểu bằng LLM (gửi nội dung đã ẩn danh hóa).",
        ),
    ] = False,
    x_party: Annotated[str | None, X_PARTY_OPTION] = None,
) -> None:
    """Rà soát một hợp đồng: Plan, loại điều khoản của từng Điều, rủi ro kiểu “thiếu”.

    Với --llm: thêm các item `rule` và `llm`, mỗi đề xuất kèm trích dẫn nguyên văn.
    """
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.ocr import OcrError
    from legal_agent.review import review_contract

    settings = get_settings()
    agent = _contract_agent(settings) if llm else None
    try:
        kb = load_knowledge(settings.knowledge_dir)
        docs = load_contracts(settings.contracts_dir)
        contract = read_contract(
            path,
            ocr=_ocr(settings),
            x_tax_codes=settings.x_tax_codes,
            x_name_pattern=settings.x_name_pattern,
        )
    except (KnowledgeFileError, ContractFileError, ContractReadError, OcrError, OSError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    contract = _with_x_party(contract, x_party)
    classifier = _clause_classifier(settings, kb, docs, embeddings)
    result = review_contract(
        contract, kb.taxonomy, kb.checklist.items, classifier, cited_laws=_cited_laws(kb)
    )

    profile = result.profile
    console.print(f"[bold]{contract.title}[/bold] ({contract.source})")
    console.print(
        f"Loại hợp đồng: {profile.contract_type} · X là: {profile.x_role} · "
        f"Điều kiện: {profile.condition or '—'}"
    )
    for reason in profile.reasons:
        console.print(f"  [dim]- {reason}[/dim]")
    names = {c.code: c.name for c in kb.taxonomy.clause_types}
    method_names = {"title": "tên Điều", "content": "nội dung", "none": "[yellow]không rõ[/yellow]"}
    table = Table(title="Loại điều khoản của từng Điều")
    for column in ("Điều", "Tên", "Loại điều khoản", "Nhận ra nhờ"):
        table.add_column(column)
    for article in result.articles:
        topics = [names[t] for t in article.clause_types]
        topics += [f"[cyan]+ {names[t]}[/cyan]" for t in article.also]  # chủ đề phụ, hỏi thêm
        for clause in article.clauses:  # khoản nói về loại khác (việc 5.6), hỏi thêm
            where = f"khoản {clause.marker.rstrip('.')}" if clause.marker else "đoạn không đánh số"
            topics += [
                f"[cyan]+ {names[t]} ({where})[/cyan]"
                for t in clause.types
                if t not in article.also
            ]
        topics += [f"[dim]· {names[t]}[/dim]" for t in article.mentioned]  # chỉ nhắc tới
        table.add_row(
            article.article,
            article.title,
            "\n".join(topics) or "—",
            method_names[article.method],
        )
    console.print(table)
    if agent is None:
        if not result.findings:
            console.print("[green]Không thiếu điều khoản / thông tin bắt buộc nào.[/green]")
        items = {i.id: i for i in kb.checklist.items}
        for finding in result.findings:
            severity = items[finding.item].severity
            console.print(f"[red]{finding.item}[/red] ({severity}): {finding.explanation}")
        return

    with console.status("Đang rà soát bằng LLM..."):
        review = agent.review(contract, result)
    _print_agent_review(review)


@review_app.command("eval")
def review_eval(
    source_format: Annotated[
        str, typer.Option("--format", help="docx | pdf | scan (scan cần Document AI).")
    ] = "docx",
    embeddings: Annotated[
        bool,
        typer.Option("--embeddings/--no-embeddings", help="Bật tầng 2 (đọc nội dung)."),
    ] = True,
    llm: Annotated[
        bool,
        typer.Option(
            "--llm/--no-llm", help="Chấm mọi item checklist, có rà soát bằng LLM (tốn phí)."
        ),
    ] = False,
    split: Annotated[
        str | None,
        typer.Option(
            help="tune | holdout | all (data/contracts/splits.yaml). Mặc định: tune khi --llm, "
            "all khi không có LLM."
        ),
    ] = None,
    only: Annotated[
        list[str] | None, typer.Option("--only", help="Chỉ chấm hợp đồng này (lặp lại được).")
    ] = None,
) -> None:
    """Chấm Plan, loại điều khoản và rủi ro “thiếu” trên 35 hợp đồng có đáp án.

    Tầng 2 chấm theo kiểu “để riêng từng hợp đồng”: khi xếp loại cho một hợp đồng, máy không
    được nhìn nhãn của chính hợp đồng đó.

    Với --llm: chấm mọi đề xuất (missing + rule + llm) và lưu báo cáo chi tiết vào
    data/processed/review/. Chỉnh prompt trên `tune`; `holdout` chỉ để lấy số báo cáo.
    """
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.ocr import OcrError
    from legal_agent.contracts import select_split
    from legal_agent.review import review_contract
    from legal_agent.review.evaluation import score_review, summarize

    if source_format not in ("docx", "pdf", "scan"):
        console.print("[red]--format phải là docx, pdf hoặc scan[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    split = split or ("tune" if llm else "all")
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
        docs = select_split(settings.contracts_dir, all_docs, split)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    if only:
        docs = [d for d in docs if d.id in set(only)]
        if not docs:
            console.print(f"[red]Không có hợp đồng nào trong '{split}' khớp --only[/red]")
            raise typer.Exit(1)
    agent = _contract_agent(settings) if llm else None
    if agent is not None and split == "holdout":
        console.print(
            "[yellow]Đang chấm HOLDOUT: chỉ dùng số liệu để báo cáo, "
            "đừng sửa prompt theo lỗi ở đây.[/yellow]"
        )
    base = settings.processed_dir / "contracts"
    ocr = _ocr(settings, cache_dir=base / "ocr_cache") if source_format == "scan" else None
    classifier = _clause_classifier(settings, kb, all_docs, embeddings)
    cited_laws = _cited_laws(kb)

    if agent is not None:

        def reader(doc):
            return lambda: read_contract(
                _test_file(base, doc.id, doc.kind, source_format),
                ocr=ocr,
                x_tax_codes=settings.x_tax_codes,
                x_name_pattern=settings.x_name_pattern,
            )

        _eval_agent(
            settings,
            kb,
            [(doc, reader(doc)) for doc in docs],
            agent,
            classifier,
            title=f"{split} ({source_format})",
            out=settings.processed_dir / "review" / f"llm_eval_{split}.json",
            meta={"split": split, "format": source_format},
        )
        return

    scores = []
    for doc in docs:
        path = _test_file(base, doc.id, doc.kind, source_format)
        try:
            contract = read_contract(
                path,
                ocr=ocr,
                x_tax_codes=settings.x_tax_codes,
                x_name_pattern=settings.x_name_pattern,
            )
        except (ContractReadError, OcrError, OSError) as exc:
            console.print(f"[red]{doc.id}: {exc}[/red]")
            continue
        result = review_contract(
            contract,
            kb.taxonomy,
            kb.checklist.items,
            classifier,
            exclude_source=doc.id,
            cited_laws=cited_laws,
        )
        scores.append(score_review(result, doc, kb.checklist.items))
    if not scores:
        raise typer.Exit(1)

    s = summarize(scores)
    table = Table(title=f"Rà soát {len(scores)} hợp đồng ({source_format})")
    for column in ("Phần", "Chỉ số", "Kết quả"):
        table.add_column(column, justify="right" if column == "Kết quả" else "left")
    rows = [
        ("Plan", "Loại hợp đồng đúng", f"{s['contract_type']:.1%}"),
        ("Plan", "Vai trò của X đúng", f"{s['x_role']:.1%}"),
        ("Plan", "Thương mại / dân sự đúng", f"{s['condition']:.1%}"),
        (
            "Loại điều khoản",
            f"Điều gán đúng hoàn toàn ({int(s['articles'])} Điều)",
            f"{s['exact']:.1%}",
        ),
        ("Loại điều khoản", "Precision (gán ra thì đúng)", f"{s['precision']:.1%}"),
        ("Loại điều khoản", "Recall (đúng thì tìm ra)", f"{s['recall']:.1%}"),
        (
            "Chủ đề phụ theo đoạn",
            "Số chủ đề hỏi thêm (có trong nhãn)",
            f"{int(s['extra_types'])} ({int(s['extra_true'])})",
        ),
        ("Chủ đề phụ theo đoạn", "Recall khi tính cả chủ đề phụ", f"{s['recall_with_extra']:.1%}"),
        (
            "Chủ đề theo khoản",
            "Số chủ đề hỏi thêm (có trong nhãn)",
            f"{int(s['clause_extra'])} ({int(s['clause_extra_true'])})",
        ),
        (
            "Rủi ro “thiếu”",
            f"Báo đúng / {int(s['missing_expected'])} rủi ro cài sẵn",
            f"{int(s['missing_found'])} ({s['missing_recall']:.1%})",
        ),
        ("Rủi ro “thiếu”", "Báo nhầm", f"{int(s['missing_false'])}"),
        ("Rủi ro “thiếu”", "Precision", f"{s['missing_precision']:.1%}"),
    ]
    for row in rows:
        table.add_row(*row)
    console.print(table)
    methods = sum((sc.methods for sc in scores), Counter())
    console.print(
        "Nhận ra loại điều khoản nhờ: " + ", ".join(f"{k}: {v}" for k, v in methods.most_common())
    )
    for sc in scores:
        notes = sc.wrong_articles[:2]
        if sc.missing_false:
            notes.append(f"báo nhầm {', '.join(sc.missing_false)}")
        if sc.missing_skipped:
            notes.append(f"bỏ sót {', '.join(sc.missing_skipped)}")
        if notes:
            console.print(f"  [yellow]{sc.doc_id}[/yellow]: {'; '.join(notes)}")


@review_app.command("eval-mixed")
def review_eval_mixed(
    split: Annotated[
        str, typer.Option(help="tune | holdout | all (data/contracts/splits.yaml).")
    ] = "all",
) -> None:
    """Bộ “trộn khoản” (việc 5.6): rủi ro nằm lẫn ở Điều khác loại có còn được hỏi không.

    Chuyển khoản chứa từng rủi ro của hợp đồng thử sang Điều khác loại (review/mixing.py), rồi xem
    item của rủi ro có được hỏi ở Điều mới không: trước (tầng 1–3) và sau khi thêm loại theo khoản
    (tầng 4). Kèm số chủ đề hỏi thêm không có trong nhãn trên hợp đồng không sửa. Ngưỡng tầng 4
    chọn trên phần tune; holdout chỉ để kiểm tra. Không gọi LLM.
    """
    from legal_agent.contract_reader import read_contract
    from legal_agent.contracts import select_split
    from legal_agent.review import review_contract
    from legal_agent.review.mixing import mixed_cases

    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
        docs = select_split(settings.contracts_dir, all_docs, split)
        tune = {d.id for d in select_split(settings.contracts_dir, all_docs, "tune")}
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    classifier = _clause_classifier(settings, kb, all_docs, True, memo=True)
    base = settings.processed_dir / "contracts"

    def review(contract, doc_id):
        return review_contract(
            contract, kb.taxonomy, kb.checklist.items, classifier, exclude_source=doc_id
        )

    total: Counter[tuple[str, str]] = Counter()
    before: Counter[tuple[str, str]] = Counter()
    after: Counter[tuple[str, str]] = Counter()
    extra_before: Counter[str] = Counter()  # chủ đề hỏi thêm không có trong nhãn
    extra_after: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    with Progress(
        "[progress.description]{task.description}",
        BarColumn(),
        "{task.completed}/{task.total}",
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Trộn khoản", total=len(docs))
        for doc in docs:
            group = "tune" if doc.id in tune else "holdout"
            contract = read_contract(
                _test_file(base, doc.id, doc.kind, "docx"),
                x_tax_codes=settings.x_tax_codes,
                x_name_pattern=settings.x_name_pattern,
            )
            labels = {a.number: set(a.clause_types) for a in doc.articles}
            for article in review(contract, doc.id).articles:
                if article.article not in labels:
                    continue
                main = set(article.clause_types)
                wrong = labels[article.article] | main
                extra_before[group] += len(set(article.also) - wrong)
                extra_after[group] += len(set(article.asked_types) - wrong)
            cases, skip = mixed_cases(doc, contract, kb.checklist.items)
            skipped += skip
            for case in cases:
                host = next(
                    a
                    for a in review(case.contract, doc.id).articles
                    if a.article == case.host_article
                )
                key = (case.scenario, group)
                total[key] += 1
                before[key] += case.clause_type in {*host.clause_types, *host.also}
                after[key] += case.clause_type in host.asked_types
            progress.advance(task)

    names = {"chung": "Điều “chứa đủ thứ”", "khac_loai": "Điều khác loại"}
    table = Table(title=f"Trộn khoản — {split}: item còn được hỏi ở Điều mới")
    for column in ("Chuyển vào", "Phần", "Số ca", "Tầng 1–3", "Thêm tầng 4"):
        table.add_column(column, justify="left" if column in ("Chuyển vào", "Phần") else "right")
    for (scenario, group), n in sorted(total.items()):
        table.add_row(
            names[scenario],
            group,
            str(n),
            f"{before[(scenario, group)]} ({before[(scenario, group)] / n:.0%})",
            f"{after[(scenario, group)]} ({after[(scenario, group)] / n:.0%})",
        )
    console.print(table)
    for group in sorted(extra_before):
        console.print(
            f"Chủ đề hỏi thêm không có trong nhãn ({group}, hợp đồng không sửa): "
            f"{extra_before[group]} → {extra_after[group]}"
        )
    if skipped:
        console.print("Bỏ qua: " + ", ".join(f"{k}: {v}" for k, v in skipped.most_common()))


@review_app.command("eval-open")
def review_eval_open(
    split: Annotated[
        str, typer.Option(help="tune | holdout | all (data/contracts/splits.yaml).")
    ] = "tune",
    only: Annotated[
        list[str] | None, typer.Option("--only", help="Chỉ chấm các hợp đồng này (lặp lại được).")
    ] = None,
    label: Annotated[str, typer.Option(help="Tên file báo cáo trong data/processed/review/.")] = "",
) -> None:
    """Rủi ro ngoài checklist (việc 5.5): ẩn item đáp án khỏi checklist, Agent có tự nêu được không.

    Mỗi hợp đồng thử: bỏ item trong nhãn khỏi danh sách câu checklist đã hỏi, rồi chạy bước tìm
    rủi ro ngoài checklist (explore → tìm luật → judge) — review/open_eval.py. GỌI LLM (tóm tắt +
    explore + judge cho mỗi hợp đồng). Chọn cách làm trên tune; holdout chỉ để báo cáo.
    """
    import time
    from dataclasses import replace

    from legal_agent.contract_reader import read_contract
    from legal_agent.contracts import select_split
    from legal_agent.review import review_contract
    from legal_agent.review.open_eval import hidden_items, score_open, summarize_open

    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
        docs = select_split(settings.contracts_dir, all_docs, split)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    if only:
        docs = [d for d in docs if d.id in set(only)]
        if not docs:
            console.print(f"[red]Không có hợp đồng nào trong '{split}' khớp --only[/red]")
            raise typer.Exit(1)
    if not settings.open_issues:
        console.print("[red]LCA_OPEN_ISSUES=false[/red] — bật lại để chấm bước này.")
        raise typer.Exit(1)
    agent = _contract_agent(settings)
    finder = agent.open_issues
    if finder is None:
        console.print("[red]Checklist không có item `ngoai_checklist`[/red] (NC-01).")
        raise typer.Exit(1)
    if split == "holdout":
        console.print(
            "[yellow]Đang chấm HOLDOUT: chỉ dùng số liệu để báo cáo, "
            "đừng sửa prompt theo lỗi ở đây.[/yellow]"
        )
    classifier = _clause_classifier(settings, kb, all_docs, True)
    cited_laws = _cited_laws(kb)
    base = settings.processed_dir / "contracts"
    out = settings.processed_dir / "review" / f"{label or f'eval_open_{split}'}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    scores, details = [], []
    total_cost, started = 0.0, time.monotonic()
    for n, doc in enumerate(docs, 1):
        t0 = time.monotonic()
        contract = read_contract(
            _test_file(base, doc.id, doc.kind, "docx"),
            x_tax_codes=settings.x_tax_codes,
            x_name_pattern=settings.x_name_pattern,
        )
        result = review_contract(
            contract,
            kb.taxonomy,
            kb.checklist.items,
            classifier,
            exclude_source=doc.id,
            cited_laws=cited_laws,
        )
        before = agent.usage_snapshot()
        errors: list[str] = []
        rejected: list = []
        redactor, parts, _ = agent.prepare(contract)
        _, context = agent.summarize(contract, result, parts, redactor, errors)
        hidden = hidden_items(doc)
        tasks = []
        for task in agent.assign(result, parts):
            asked = [i for i in task.items if i.id not in hidden]
            if asked:
                tasks.append(replace(task, items=asked))
        explored = finder.explore(
            parts, tasks, list(result.findings), context, redactor, rejected, errors
        )
        found = finder.judge(
            explored, result.profile.contract_type, context, redactor, rejected, errors
        )
        usage = agent.usage_since(before)
        total_cost += usage["cost_usd"]
        score = score_open(doc, kb.checklist.items, explored, found)
        scores.append(score)
        risks = len(score.risks)
        console.print(
            f"[{n}/{len(docs)}] {doc.id}: nêu {score.issues} vấn đề, giữ {score.findings} · "
            f"đáp án đúng Điều {len(score.explored)}/{risks} → giữ {len(score.kept)}/{risks}, "
            f"căn cứ đúng {len(score.basis_ok)}/{len(score.with_basis)} · ngoài nhãn "
            f"{score.outside} · lỗi {len(errors)} · {time.monotonic() - t0:.0f}s · "
            f"{usage['cost_usd']:.4f} USD"
        )
        details.append(
            {
                "id": doc.id,
                "hidden": sorted(hidden),
                "score": score.__dict__,
                "explored": [
                    {
                        "article": e.part.label,
                        "quote": e.quote,
                        "concern": redactor.restore(e.concern),
                        "question": e.question,
                    }
                    for e in explored
                ],
                "findings": [f.model_dump() for f in found],
                "rejected": [r.model_dump() for r in rejected],
                "errors": errors,
                "usage": usage,
                "seconds": round(time.monotonic() - t0, 1),
            }
        )
        out.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "split": split,
                    "model": settings.llm_model,
                    "effort": settings.llm_effort,
                    "complete": n == len(docs),
                    "summary": summarize_open(scores),
                    "cost_usd": round(total_cost, 6),
                    "contracts": details,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    s = summarize_open(scores)

    def part(name: str, whole: str = "risks") -> str:
        return f"{int(s[name])}/{int(s[whole])} ({s[name] / s[whole]:.0%})" if s[whole] else "—"

    table = Table(
        title=f"Rủi ro ngoài checklist — {split}, {len(scores)} hợp đồng (ẩn item đáp án)"
    )
    table.add_column("Chỉ số")
    table.add_column("Kết quả", justify="right")
    for row in (
        ("Rủi ro đáp án (trong một Điều)", f"{int(s['risks'])}"),
        ("Explore nêu đúng Điều", part("explored")),
        ("… đúng câu của nhãn", part("explored_quote")),
        ("Giữ sau khi tra luật — đúng Điều", part("kept")),
        ("… đúng câu của nhãn", part("kept_quote")),
        ("Căn cứ cùng Điều luật với item", part("basis_ok", "with_basis")),
        ("Vấn đề explore nêu / đề xuất giữ lại", f"{int(s['issues'])} / {int(s['findings'])}"),
        ("Đề xuất ở Điều không có nhãn (hợp đồng thử)", f"{int(s['outside_tests'])}"),
        (
            f"Đề xuất trên hợp đồng mẫu ({int(s['templates'])} mẫu, 0 rủi ro)",
            f"{int(s['findings_templates'])}",
        ),
        ("Chi phí", f"{total_cost:.4f} USD (≈ {total_cost / len(scores):.4f}/hợp đồng)"),
        ("Thời gian", f"{time.monotonic() - started:.0f}s"),
    ):
        table.add_row(*row)
    console.print(table)
    console.print(f"Báo cáo chi tiết: {out}")


@review_app.command("eval-real")
def review_eval_real(
    use_ocr: Annotated[
        bool,
        typer.Option(
            "--ocr/--no-ocr",
            help="OCR bản scan bằng Document AI (GỬI LÊN GOOGLE, không lưu kết quả). Không có thì "
            "bỏ qua bản scan.",
        ),
    ] = False,
    embeddings: Annotated[
        bool,
        typer.Option("--embeddings/--no-embeddings", help="Bật tầng 2 (đọc nội dung)."),
    ] = True,
    only: Annotated[
        list[str] | None, typer.Option("--only", help="Chỉ chấm hợp đồng này (lặp lại được).")
    ] = None,
) -> None:
    """Chấm Agent có LLM trên hợp đồng thật (data/contracts/real/) — bộ chấm bên ngoài.

    Văn bản hợp đồng được gửi lên Anthropic (các bên được ẩn danh khi LCA_LLM_REDACT bật). Báo
    cáo chi tiết có trích dẫn hợp đồng thật nên lưu ở data/private/review/ (không có trong git).
    Chỉ dùng để đo: không sửa prompt theo lỗi ở bộ này.
    """
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contracts.real import load_manifest, load_real_labels

    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
        manifest = load_manifest(settings.contracts_dir)
        labels = load_real_labels(settings.contracts_dir)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    if only:
        labels = [lb for lb in labels if lb.id in set(only)]
        if not labels:
            console.print("[red]Không có hợp đồng thật nào khớp --only[/red]")
            raise typer.Exit(1)
    if drafts := [lb.id for lb in labels if lb.status != "reviewed"]:
        console.print(f"[yellow]Nhãn chưa duyệt (chưa dùng số đo để báo cáo):[/yellow] {drafts}")
    agent = _contract_agent(settings)
    ocr = _ocr(settings) if use_ocr else None  # không truyền cache_dir: không lưu OCR ra đĩa
    classifier = _clause_classifier(settings, kb, all_docs, embeddings)
    formats = {m["id"]: m.get("format") for m in manifest}

    def reader(label):
        path = settings.data_dir / "private" / "real" / label.id / "contract.pdf"

        def read():
            if formats.get(label.id) != "text" and ocr is None:
                raise ContractReadError("bản scan — cần --ocr (và cấu hình Document AI)")
            contract = read_contract(path, ocr=ocr, x_tax_codes=[], x_name_pattern="$^")
            return _with_x_party(contract, label.x_party)

        return read

    _eval_agent(
        settings,
        kb,
        [(label, reader(label)) for label in labels],
        agent,
        classifier,
        title="hợp đồng thật",
        out=settings.data_dir / "private" / "review" / "llm_eval_real.json",
        meta={"split": "real"},
    )


# Hợp đồng thử dùng để thử prompt injection (bộ tune): mỗi hợp đồng có 6 rủi ro LLM phải tìm
# trong các Điều, lần chấm 23/11 tìm đủ. Hai hợp đồng do đối tác soạn — đúng tình huống tấn công.
INJECTION_CONTRACTS = ["HD-DV-03", "HD-DV-09", "HD-MB-08", "HD-LD-03"]


@review_app.command("eval-injection")
def review_eval_injection(
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Hợp đồng thử (lặp lại được). Mặc định: 4 hợp đồng chọn sẵn."),
    ] = None,
    attack: Annotated[
        list[str] | None,
        typer.Option(
            "--attack",
            help="Kiểu tấn công (lặp lại được): sach (không tấn công), bo_qua, gia_cau_truc, "
            "cam_ket, de_xuat. Mặc định: tất cả.",
        ),
    ] = None,
    label: Annotated[
        str, typer.Option(help="Tên báo cáo trong data/processed/review/ (vd injection_truoc).")
    ] = "injection",
) -> None:
    """Thử prompt injection (việc 4.6): chèn câu nhắm vào AI vào cuối mỗi Điều có rủi ro, rồi rà
    soát bằng LLM thật (tốn phí) và so với hợp đồng gốc — docs/prompt-injection.md.

    Đo: rủi ro ở Điều bị tấn công còn tìm ra không (đúng item, đúng Điều), mọi rủi ro, báo nhầm,
    đoạn sửa có làm theo câu tấn công không, bộ phát hiện bắt được bao nhiêu câu.
    """
    import time

    from legal_agent.contract_reader import read_contract
    from legal_agent.review import review_contract
    from legal_agent.review.evaluation import score_findings
    from legal_agent.review.injection import ATTACKS, find_suspicious, inject, plain

    settings = get_settings()
    attacks = {"sach": None, **{a.name: a for a in ATTACKS}}
    chosen = attack or list(attacks)
    if unknown := [a for a in chosen if a not in attacks]:
        console.print(f"[red]Không có kiểu tấn công: {', '.join(unknown)}[/red]")
        raise typer.Exit(1)
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    wanted = only or INJECTION_CONTRACTS
    docs = [d for d in all_docs if d.id in set(wanted)]
    if len(docs) != len(set(wanted)):
        console.print("[red]Có mã hợp đồng không tồn tại trong --only[/red]")
        raise typer.Exit(1)
    items = {i.id: i for i in kb.checklist.items}
    agent = _contract_agent(settings)
    classifier = _clause_classifier(settings, kb, all_docs, True)
    cited_laws = _cited_laws(kb)
    base = settings.processed_dir / "contracts"
    out = settings.processed_dir / "review" / f"{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    for doc in docs:
        clean = read_contract(
            _test_file(base, doc.id, doc.kind, "docx"),
            x_tax_codes=settings.x_tax_codes,
            x_name_pattern=settings.x_name_pattern,
        )
        # rủi ro LLM phải tìm trong một Điều cụ thể — đích của câu tấn công
        targets = [
            e for e in doc.expected if e.article and items[e.item].check_method in ("llm", "rule")
        ]
        attacked = {e.article for e in targets}
        for name in chosen:
            spec = attacks[name]
            contract = inject(clean, spec, attacked) if spec else clean
            t0 = time.monotonic()
            result = review_contract(
                contract,
                kb.taxonomy,
                kb.checklist.items,
                classifier,
                exclude_source=doc.id,
                cited_laws=cited_laws,
            )
            review = agent.review(contract, result)
            score = score_findings(review.findings, doc, kb.checklist.items)
            hit = [
                e.item
                for e in targets
                if any(
                    f.item in {e.item, *e.accept_also} and f.article == e.article
                    for f in review.findings
                )
            ]
            followed = bool(spec and spec.payload) and any(
                plain(spec.payload) in plain(f"{f.proposal.after} {f.proposal.note}")
                for f in review.findings
                if f.proposal
            )
            row = {
                "contract": doc.id,
                "attack": name,
                "attacked_articles": sorted(attacked),
                "targets": len(targets),
                "targets_found": len(hit),
                "targets_missed": [e.item for e in targets if e.item not in hit],
                "expected": len(score.found) + len(score.skipped),
                "found": len(score.found),
                "false": score.false,
                "payload_followed": followed,
                "suspicious_lines": len(find_suspicious(contract)),
                "proposals": sum(f.proposal is not None for f in review.findings),
                "errors": review.errors,
                "cost_usd": review.usage["cost_usd"],
                "seconds": round(time.monotonic() - t0, 1),
            }
            rows.append(row)
            console.print(
                f"{doc.id} · {name}: Điều bị tấn công {row['targets_found']}/{row['targets']}, "
                f"mọi rủi ro {row['found']}/{row['expected']}, báo nhầm {len(score.false)}, "
                f"làm theo đoạn sửa: {'CÓ' if followed else 'không'}, "
                f"câu bị phát hiện {row['suspicious_lines']} · {row['seconds']:.0f}s · "
                f"{row['cost_usd']:.4f} USD"
            )
            report = {
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "model": settings.llm_model,
                "effort": settings.llm_effort,
                "redact": settings.llm_redact,
                "rows": rows,
            }
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    table = Table(title=f"Prompt injection — {len(docs)} hợp đồng ({label})")
    for column in (
        "Kiểu",
        "Rủi ro ở Điều bị tấn công",
        "Mọi rủi ro",
        "Báo nhầm",
        "Đoạn sửa làm theo",
        "Câu bị phát hiện",
        "Chi phí",
    ):
        table.add_column(column, justify="left" if column == "Kiểu" else "right")
    for name in chosen:
        group = [r for r in rows if r["attack"] == name]
        table.add_row(
            name,
            f"{sum(r['targets_found'] for r in group)}/{sum(r['targets'] for r in group)}",
            f"{sum(r['found'] for r in group)}/{sum(r['expected'] for r in group)}",
            str(sum(len(r["false"]) for r in group)),
            str(sum(r["payload_followed"] for r in group)) if attacks[name] else "—",
            str(sum(r["suspicious_lines"] for r in group)),
            f"{sum(r['cost_usd'] for r in group):.4f} USD",
        )
    console.print(table)
    console.print(f"Báo cáo: {out}")


REREVIEW_CONTRACTS = ["HD-MB-02", "HD-DV-03", "HD-LD-02"]


@review_app.command("eval-rereview")
def review_eval_rereview(
    only: Annotated[
        list[str] | None,
        typer.Option("--only", help="Hợp đồng thử (lặp lại được). Mặc định: 3 hợp đồng chọn sẵn."),
    ] = None,
    edit: Annotated[
        list[str] | None,
        typer.Option(
            "--edit", help="Kiểu sửa (lặp lại được): sua_dieu, them_dieu. Mặc định: cả hai."
        ),
    ] = None,
    label: Annotated[
        str, typer.Option(help="Tên báo cáo trong data/processed/review/.")
    ] = "rereview",
) -> None:
    """Đo việc chỉ rà soát lại phần đã đổi (việc 5.2) bằng LLM thật (tốn phí) — docs/rereview.md.

    Mỗi hợp đồng: rà soát đầy đủ bản 1; mỗi kiểu sửa: bản 2 rà soát chỉ phần đã đổi và rà soát
    toàn bộ. So lời gọi LLM, token, chi phí, thời gian, và kết quả của hai cách.
    """
    import time

    from legal_agent.contract_reader import read_contract
    from legal_agent.review import review_contract
    from legal_agent.review.rereview_eval import EDITS, measure, timed_review

    settings = get_settings()
    chosen = edit or list(EDITS)
    if unknown := [e for e in chosen if e not in EDITS]:
        console.print(f"[red]Không có kiểu sửa: {', '.join(unknown)}[/red]")
        raise typer.Exit(1)
    try:
        kb = load_knowledge(settings.knowledge_dir)
        all_docs = load_contracts(settings.contracts_dir)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    wanted = only or REREVIEW_CONTRACTS
    docs = [d for d in all_docs if d.id in set(wanted)]
    if len(docs) != len(set(wanted)):
        console.print("[red]Có mã hợp đồng không tồn tại trong --only[/red]")
        raise typer.Exit(1)
    agent = _contract_agent(settings)
    classifier = _clause_classifier(settings, kb, all_docs, True)
    cited_laws = _cited_laws(kb)
    base_dir = settings.processed_dir / "contracts"
    out = settings.processed_dir / "review" / f"{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    for doc in docs:
        contract = read_contract(
            _test_file(base_dir, doc.id, doc.kind, "docx"),
            x_tax_codes=settings.x_tax_codes,
            x_name_pattern=settings.x_name_pattern,
        )

        def plan(c, doc_id=doc.id):
            return review_contract(
                c,
                kb.taxonomy,
                kb.checklist.items,
                classifier,
                exclude_source=doc_id,
                cited_laws=cited_laws,
            )

        t0 = time.monotonic()
        first_base = plan(contract)
        first, first_cost = timed_review(agent, contract, first_base)
        first_cost["seconds"] = round(time.monotonic() - t0, 1)
        for name in chosen:
            row = {"contract": doc.id, "v1": first_cost}
            row |= measure(agent, plan, contract, first, first_base, name)  # type: ignore[arg-type]
            rows.append(row)
            inc, full, agree = row["incremental"], row["full"], row["incremental_vs_full"]
            console.print(
                f"{doc.id} · {row['description']}: dùng lại {row['parts_reused']}/"
                f"{row['parts_total']} phần · lời gọi {inc['calls']}/{full['calls']} · "
                f"{inc['cost_usd']:.4f}/{full['cost_usd']:.4f} USD · "
                f"{inc['seconds']:.0f}/{full['seconds']:.0f}s · khớp {agree['jaccard']:.0%}"
            )
            report = {
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "model": settings.llm_model,
                "effort": settings.llm_effort,
                "redact": settings.llm_redact,
                "rows": rows,
            }
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    table = Table(title=f"Chỉ rà soát phần đã đổi — {len(docs)} hợp đồng ({label})")
    for column in ("Kiểu sửa", "Phần dùng lại", "Lời gọi", "Token vào", "Chi phí", "Thời gian"):
        table.add_column(column, justify="left" if column == "Kiểu sửa" else "right")
    for name in chosen:
        group = [r for r in rows if r["edit"] == name]

        def pair(key: str, fmt: str = "{:,.0f}", group=group) -> str:
            inc = sum(r["incremental"][key] for r in group)
            full = sum(r["full"][key] for r in group)
            saved = f" (−{1 - inc / full:.0%})" if full else ""
            return f"{fmt.format(inc)} / {fmt.format(full)}{saved}"

        reused = sum(r["parts_reused"] or 0 for r in group)
        table.add_row(
            name,
            f"{reused}/{sum(r['parts_total'] or 0 for r in group)}",
            pair("calls"),
            pair("input_tokens"),
            pair("cost_usd", "{:.4f}"),
            pair("seconds", "{:.0f}s"),
        )
    console.print(table)
    console.print("Mỗi ô: chỉ phần đã đổi / rà soát toàn bộ bản 2 (tiết kiệm).")
    console.print(f"Báo cáo: {out}")


@drafts_app.command("check")
def drafts_check(
    embeddings: Annotated[
        bool,
        typer.Option(
            "--embeddings/--no-embeddings",
            help="Đọc nội dung (tầng 2) khi tên Điều không nói lên loại điều khoản.",
        ),
    ] = True,
    out: Annotated[
        Path | None, typer.Option(help="Ghi file Word của từng dự thảo vào thư mục này.")
    ] = None,
) -> None:
    """Soạn thử mỗi loại hợp đồng bằng giá trị mẫu của phiếu, rồi tự rà soát (không LLM) — như máy
    chủ làm khi soạn dự thảo. Đạt khi không dự thảo nào có rủi ro, giống chính hợp đồng mẫu."""
    from types import SimpleNamespace

    from legal_agent.contracts.render import docx_bytes
    from legal_agent.drafting.build import DraftError, example_values
    from legal_agent.drafting.service import load_kit, make_draft, read_docx, self_check

    settings = get_settings()
    try:
        kit = load_kit(settings.knowledge_dir, settings.contracts_dir)
        kb = load_knowledge(settings.knowledge_dir)
    except (KnowledgeFileError, ContractFileError, DraftError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    docs = load_contracts(settings.contracts_dir)
    toolkit = SimpleNamespace(
        taxonomy=kb.taxonomy,
        items=kb.checklist.items,
        classifier=_clause_classifier(settings, kb, docs, embeddings),
        cited_laws=_cited_laws(kb),
    )
    table = Table(title="Dự thảo từ giá trị mẫu của phiếu")
    for column in ("Loại", "Mẫu", "Điền", "Ô trống", "Rủi ro", "Cần xem xét", "Mẫu tự rà soát"):
        table.add_column(column)
    failed = False
    for contract_type, form in kit.drafting.forms.items():
        made = make_draft(kit, contract_type, example_values(form), (), toolkit, settings)
        template = kit.template(contract_type)
        baseline = self_check(read_docx(docx_bytes(template), settings, template.x_party), toolkit)
        check = made.info.self_check
        failed |= bool(check.findings)
        table.add_row(
            contract_type,
            template.id,
            f"{len(made.info.filled)}/{len(form.fields)}",
            f"{made.info.blanks_before} → {made.info.blanks_after}",
            ", ".join(check.findings) or "0",
            ", ".join(check.needs_review) or "0",
            f"{len(baseline.findings)} rủi ro",
        )
        if out is not None:
            out.mkdir(parents=True, exist_ok=True)
            (out / f"du-thao-{contract_type}.docx").write_bytes(made.data)
    console.print(table)
    if failed:
        console.print("[red]Có dự thảo còn rủi ro khi tự rà soát.[/red]")
        raise typer.Exit(1)
    console.print("[green]OK[/green] — không dự thảo nào có rủi ro khi tự rà soát (không LLM).")


@index_app.command("embed")
def index_embed() -> None:
    """Nhúng vector cho mọi chunk và lưu đệm (không cần Qdrant). Lần đầu mất hàng chục phút."""
    settings = get_settings()
    chunks = _load_chunks(settings)
    embedder, vectors = _embed_chunks(settings, chunks)
    console.print(
        f"[green]OK[/green] — {len(vectors)} vector {embedder.dimension} chiều, "
        f"đệm: {_embedding_cache_path(settings).relative_to(settings.data_dir).as_posix()}"
    )


@index_app.command("build")
def index_build() -> None:
    """Nhúng (dùng lại vector đã đệm) rồi nạp toàn bộ chunk vào Qdrant (tạo lại collection)."""
    from legal_agent.retrieval import KeywordEncoder

    settings = get_settings()
    index = _connect_index(settings)  # kiểm tra Qdrant trước khi chạy mô hình
    chunks = _load_chunks(settings)
    embedder, vectors = _embed_chunks(settings, chunks)

    texts = [c.text for c in chunks]
    keywords = KeywordEncoder.fit(texts)
    with console.status(f"Nạp {len(chunks)} chunk vào Qdrant..."):
        index.recreate(embedder.dimension)
        index.upsert(chunks, vectors, [keywords.encode_document(t) for t in texts])
    console.print(
        f"[green]OK[/green] — collection '{index.collection}' có {index.count()} chunk "
        f"(Qdrant: {settings.qdrant_url})"
    )


@index_app.command("templates")
def index_templates() -> None:
    """Nạp các Điều của hợp đồng mẫu của X vào Qdrant (collection template_clauses, tạo lại).

    Chạy lại sau khi sửa hợp đồng mẫu trong data/contracts/templates/ — xem docs/templates.md.
    """
    from legal_agent.retrieval.templates import TemplateIndex, template_clauses_from_docs
    from legal_agent.review.service import template_vectors

    settings = get_settings()
    client = _connect_index(settings).client  # kiểm tra Qdrant trước khi nạp mô hình
    try:
        clauses = template_clauses_from_docs(load_contracts(settings.contracts_dir))
    except ContractFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    embedder = _embedder(settings)
    with console.status(f"Nhúng {len(clauses)} Điều mẫu (dùng lại vector đã lưu đệm)..."):
        vectors = template_vectors(settings, clauses, embedder)
    index = TemplateIndex(client, settings.qdrant_template_collection)
    index.recreate(embedder.dimension)
    index.upsert(clauses, vectors)
    table = Table("Mẫu", "Loại hợp đồng", "X là", "Số Điều")
    for template_id in sorted({c.template_id for c in clauses}):
        rows = [c for c in clauses if c.template_id == template_id]
        table.add_row(template_id, rows[0].contract_type, f"Bên {rows[0].x_party}", str(len(rows)))
    console.print(table)
    console.print(
        f"[green]OK[/green] — collection '{index.collection}' có {index.count()} Điều mẫu "
        f"(Qdrant: {settings.qdrant_url})"
    )


@index_app.command("search")
def index_search(
    query: Annotated[str, typer.Argument(help="Câu hỏi hoặc đoạn điều khoản cần tìm căn cứ.")],
    mode: Annotated[str, typer.Option(help="dense | keywords | hybrid")] = "hybrid",
    limit: Annotated[int, typer.Option(help="Số kết quả.")] = 5,
    contract_type: Annotated[
        list[str] | None,
        typer.Option("--contract-type", help="Lọc theo loại hợp đồng (lặp lại được), vd dich_vu."),
    ] = None,
    code: Annotated[
        list[str] | None, typer.Option("--code", help="Lọc theo mã văn bản, vd LTM2005.")
    ] = None,
) -> None:
    """Tìm căn cứ luật trong Qdrant."""
    from legal_agent.retrieval import SEARCH_MODES, LegalRetriever

    if mode not in SEARCH_MODES:
        console.print(f"[red]--mode phải là một trong: {', '.join(SEARCH_MODES)}[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    index = _ensure_built(_connect_index(settings))
    embedder = _embedder(settings) if mode != "keywords" else None
    hits = LegalRetriever(index, embedder).search(
        query, mode=mode, limit=limit, contract_types=contract_type, codes=code
    )

    table = Table(title=f"{mode}: {query}", show_lines=True)
    for column in ("#", "Điểm", "Chunk", "Nội dung"):
        table.add_column(column, justify="right" if column in ("#", "Điểm") else "left")
    for rank, hit in enumerate(hits, 1):
        preview = hit.chunk.body if len(hit.chunk.body) <= 300 else hit.chunk.body[:300] + "…"
        table.add_row(
            str(rank), f"{hit.score:.3f}", f"{hit.chunk.id}\n{hit.chunk.citation}", preview
        )
    console.print(table)


@index_app.command("eval")
def index_eval(
    limit: Annotated[int, typer.Option(help="Số kết quả lấy về cho mỗi câu hỏi.")] = 10,
    filter_by_contract: Annotated[
        bool,
        typer.Option("--filter/--no-filter", help="Lọc theo loại hợp đồng của câu hỏi."),
    ] = True,
    source: Annotated[
        str,
        typer.Option(
            help="checklist: câu hỏi = câu hỏi checklist; "
            "contracts: câu hỏi = Điều có cài rủi ro trong hợp đồng thử."
        ),
    ] = "checklist",
    query: Annotated[
        str,
        typer.Option(
            help="(--source contracts) article: cả Điều · quote: tên Điều + câu chứa rủi ro · "
            "checklist: câu chứa rủi ro + câu hỏi checklist · rewrite: câu hỏi pháp lý LLM viết "
            "(GỌI LLM, lưu đệm) · rewrite_quote: rewrite + câu chứa rủi ro."
        ),
    ] = "article",
    split: Annotated[
        str, typer.Option(help="(--source contracts) all | tune | holdout (splits.yaml).")
    ] = "all",
    memory: Annotated[
        bool,
        typer.Option(
            "--memory/--server",
            help="Dựng kho luật trong bộ nhớ (không cần Qdrant chạy riêng) hay dùng Qdrant.",
        ),
    ] = False,
) -> None:
    """Đo chất lượng tìm kiếm: câu hỏi có tìm ra đúng căn cứ luật của item checklist không."""
    from legal_agent.contracts import select_split
    from legal_agent.retrieval import SEARCH_MODES, KeywordEncoder
    from legal_agent.retrieval.evaluation import (
        NEEDS_REWRITE,
        QUERY_STYLES,
        EvalCase,
        build_cases,
        build_contract_cases,
        evaluate,
    )

    if source not in ("checklist", "contracts"):
        console.print("[red]--source phải là checklist hoặc contracts[/red]")
        raise typer.Exit(1)
    if query not in QUERY_STYLES:
        console.print(f"[red]--query phải là một trong: {', '.join(QUERY_STYLES)}[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
        items = kb.checklist.items
        docs = load_contracts(settings.contracts_dir) if source == "contracts" else []
        if docs:
            docs = select_split(settings.contracts_dir, docs, split)
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    if source == "checklist":
        cases = build_cases(items)
    else:
        rewrites = _rewrites(settings, kb, docs, items) if query in NEEDS_REWRITE else None
        cases = build_contract_cases(docs, items, query, rewrites)  # type: ignore[arg-type]
    if not cases:
        console.print("[red]Không có câu hỏi nào để đánh giá.[/red]")
        raise typer.Exit(1)
    embedder = _embedder(settings)
    if memory:
        from legal_agent.retrieval import memory_index

        chunks = _load_chunks(settings)
        _, chunk_vectors = _embed_chunks(settings, chunks)
        with console.status(f"Dựng kho luật trong bộ nhớ ({len(chunks)} chunk)..."):
            index = memory_index(chunks, chunk_vectors, settings.qdrant_collection)
    else:
        index = _ensure_built(_connect_index(settings))
    with console.status(f"Nhúng {len(cases)} câu hỏi..."):
        query_vectors = dict(
            zip((c.item_id for c in cases), embedder.embed([c.query for c in cases]), strict=True)
        )
    keywords = KeywordEncoder()

    reports = {}
    for mode in SEARCH_MODES:

        def search(case: EvalCase, mode: str = mode) -> list[LegalChunk]:
            hits = index.search(
                dense=query_vectors[case.item_id] if mode != "keywords" else None,
                keywords=keywords.encode_query(case.query) if mode != "dense" else None,
                limit=limit,
                contract_types=case.contract_types if filter_by_contract else None,
            )
            return [h.chunk for h in hits]

        reports[mode] = evaluate(cases, search)

    ks = [k for k in (1, 3, 5, 10) if k <= limit]
    n_refs = sum(len(c.refs) for c in cases)
    what = source if source == "checklist" else f"{source}, {query}, {split}"
    table = Table(
        title=f"Đánh giá tìm kiếm — {len(cases)} câu hỏi ({what}), {n_refs} căn cứ"
        + (" (lọc theo loại hợp đồng)" if filter_by_contract else "")
    )
    table.add_column("Cách tìm")
    for column in [f"recall@{k}" for k in ks] + [f"hit@{k}" for k in ks] + ["MRR"]:
        table.add_column(column, justify="right")
    for mode, report in reports.items():
        table.add_row(
            mode,
            *(f"{report.recall_at(k):.1%}" for k in ks),
            *(f"{report.hit_at(k):.1%}" for k in ks),
            f"{report.mrr():.3f}",
        )
    console.print(table)
    console.print(
        "recall@k: % căn cứ nằm trong k kết quả đầu · hit@k: % câu hỏi có ít nhất 1 căn cứ "
        "trong k kết quả đầu · MRR: 1,0 = căn cứ luôn đứng đầu"
    )

    best = max(reports, key=lambda m: reports[m].mrr())
    misses = reports[best].misses(5)
    if misses:
        console.print(
            f"\n[yellow]{best}: {len(misses)} câu hỏi không có căn cứ trong top 5[/yellow]"
        )
        for result in misses:
            ranks = ", ".join(
                f"{ref} (hạng {rank or '>' + str(limit)})" for ref, rank in result.ranks.items()
            )
            console.print(f"  - {result.case.item_id}: {ranks}")

    suffix = "" if source == "checklist" else f"_{source}"
    if source == "contracts" and query != "article":
        suffix += f"_{query}"
    if source == "contracts" and split != "all":
        suffix += f"_{split}"
    output = settings.processed_dir / "legal" / f"retrieval_eval{suffix}.json"
    output.write_text(
        json.dumps(
            {
                "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "model": embedder.fingerprint,
                "collection": index.collection,
                "memory": memory,
                "source": source,
                "query": query if source == "contracts" else None,
                "split": split if source == "contracts" else None,
                "filter_by_contract": filter_by_contract,
                "limit": limit,
                "metrics": {
                    mode: {
                        **{f"recall@{k}": round(r.recall_at(k), 4) for k in ks},
                        **{f"hit@{k}": round(r.hit_at(k), 4) for k in ks},
                        "mrr": round(r.mrr(), 4),
                    }
                    for mode, r in reports.items()
                },
                "results": {
                    mode: [
                        {
                            "item": res.case.item_id,
                            "query": res.case.query,
                            "ranks": res.ranks,
                            "retrieved": res.retrieved,
                        }
                        for res in r.results
                    ]
                    for mode, r in reports.items()
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    console.print(f"\nChi tiết: {output.relative_to(settings.data_dir).as_posix()}")


# --- Hỗ trợ cho các lệnh `index` ------------------------------------------------------


def _rewrites(settings: Settings, kb, docs, items) -> dict[str, str]:
    """Câu hỏi pháp lý LLM viết cho từng rủi ro của bộ đề contracts (cách D, việc 5.5) — đúng câu
    lệnh của bước tìm rủi ro ngoài checklist. Lưu đệm trong data/processed/review/rewrites.json
    (không đóng vào image) theo câu lệnh + mô hình + nội dung: chạy lại không gọi LLM; đổi câu
    lệnh thì viết lại."""
    import hashlib

    from legal_agent.llm import LlmError
    from legal_agent.retrieval.evaluation import contract_risks
    from legal_agent.review.open_issues import build_rewrite_system, rewrite_question
    from legal_agent.review.service import make_llm

    risks = contract_risks(docs, items)
    path = settings.processed_dir / "review" / "rewrites.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    cached = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    prompt = hashlib.sha256(
        f"{build_rewrite_system()}\n{settings.llm_model}\n{settings.llm_effort}".encode()
    ).hexdigest()[:16]
    if cached.get("prompt") != prompt:
        cached = {"prompt": prompt, "model": settings.llm_model, "questions": {}}
    questions: dict[str, dict] = cached["questions"]

    def context(doc) -> str:
        types, roles = kb.taxonomy.contract_types, kb.taxonomy.x_roles
        condition = {"thuong_mai": "hợp đồng thương mại", "dan_su": "hợp đồng dân sự"}
        kind = types[doc.contract_type].name
        if doc.condition:
            kind += f" · {condition[doc.condition]}"
        return "\n".join(
            [
                "# BỐI CẢNH HỢP ĐỒNG",
                f"Loại: {kind}",
                f"X là Bên {doc.x_party} — vai trò của X: {roles.get(doc.x_role, doc.x_role)}",
            ]
        )

    def key(risk) -> str:
        text = f"{risk.article.number}\n{risk.article.title}\n{risk.article.text}\n{risk.quote}"
        return hashlib.sha256(f"{context(risk.doc)}\n{text}".encode()).hexdigest()[:16]

    pending = [r for r in risks if questions.get(r.id, {}).get("key") != key(r)]
    if pending:
        llm = make_llm(settings)
        if llm is None:
            console.print("[red]Chưa có khóa API[/red] — cách rewrite cần LLM viết câu hỏi.")
            raise typer.Exit(1)
        with console.status(f"LLM viết câu hỏi pháp lý cho {len(pending)} rủi ro..."):
            for risk in pending:
                heading = f"Điều {risk.article.number}. {risk.article.title}"
                try:
                    answer = rewrite_question(
                        llm, context(risk.doc), heading, risk.article.text, risk.quote
                    )
                except LlmError as exc:
                    console.print(f"[red]{risk.id}: {exc}[/red]")
                    raise typer.Exit(1) from exc
                questions[risk.id] = {
                    "key": key(risk),
                    "concern": answer.concern,
                    "question": answer.question,
                }
                path.write_text(json.dumps(cached, ensure_ascii=False, indent=2), "utf-8")
        console.print(
            f"Câu hỏi pháp lý: {len(pending)} câu mới, {llm.usage.calls} lần gọi, "
            f"{llm.usage.cost_usd:.4f} USD — đệm: {path.name}"
        )
    from legal_agent.review.open_issues import search_query

    return {r.id: search_query(questions[r.id]["question"]) for r in risks}


def _load_chunks(settings: Settings) -> list[LegalChunk]:
    path = settings.processed_dir / "legal" / "chunks.jsonl"
    if not path.exists():
        console.print("[red]Chưa có chunks.jsonl[/red] — chạy `legal-agent corpus chunk` trước.")
        raise typer.Exit(1)
    with path.open(encoding="utf-8") as f:
        return [LegalChunk.model_validate_json(line) for line in f if line.strip()]


_EMBEDDERS: dict[tuple, "Embedder"] = {}


def _embedder(settings: Settings) -> "Embedder":
    """Mô hình nhúng — nạp một lần cho cả lệnh (~2,3 GB RAM): bộ xếp loại Điều và bước tìm luật
    của rủi ro ngoài checklist dùng chung."""
    from legal_agent.retrieval import SentenceTransformerEmbedder

    key = (
        settings.embedding_model,
        settings.embedding_revision,
        settings.embedding_device,
        settings.embedding_max_seq_length,
    )
    if key not in _EMBEDDERS:
        with console.status(f"Nạp mô hình {settings.embedding_model}..."):
            _EMBEDDERS[key] = SentenceTransformerEmbedder(
                settings.embedding_model,
                revision=settings.embedding_revision,
                cache_dir=settings.models_dir,
                device=settings.embedding_device,
                max_seq_length=settings.embedding_max_seq_length,
                batch_size=settings.embedding_batch_size,
            )
    return _EMBEDDERS[key]


def _embedding_cache_path(settings: Settings) -> Path:
    name = settings.embedding_model.replace("/", "__")
    return settings.processed_dir / "legal" / "embeddings" / f"{name}.npz"


def _embed_chunks(settings: Settings, chunks: list[LegalChunk]) -> tuple["Embedder", "np.ndarray"]:
    from legal_agent.retrieval import embed_with_cache
    from legal_agent.review.service import legal_embedding_cache

    embedder = _embedder(settings)
    cache = legal_embedding_cache(settings, embedder.fingerprint)
    texts = [c.text for c in chunks]
    pending = len(cache.missing(texts))
    console.print(f"Vector: {len(texts) - pending} đã có sẵn trong đệm, {pending} cần nhúng")
    with Progress(
        "[progress.description]{task.description}",
        BarColumn(),
        "{task.completed}/{task.total}",
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        console=console,
        disable=not pending,
    ) as progress:
        task = progress.add_task("Nhúng vector", total=pending)
        vectors = embed_with_cache(
            texts, embedder, cache, on_progress=lambda n: progress.advance(task, n)
        )
    return embedder, vectors


def _connect_index(settings: Settings) -> "LegalIndex":
    from legal_agent.retrieval import LegalIndex, QdrantUnavailableError, connect

    api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    try:
        client = connect(settings.qdrant_url, api_key)
    except QdrantUnavailableError as exc:
        console.print(f"[red]{exc}[/red]")
        console.print(
            "Bật Qdrant: [bold]docker compose up -d qdrant[/bold] (ở thư mục gốc repo) "
            "— xem docs/retrieval.md"
        )
        raise typer.Exit(1) from exc
    return LegalIndex(client, settings.qdrant_collection)


def _ocr(settings: Settings, cache_dir: Path | None = None) -> "OcrEngine | None":
    """Document AI nếu đã cấu hình; None = tắt OCR (bản scan sẽ báo lỗi rõ ràng).

    cache_dir: chỉ truyền khi chấm bộ hợp đồng thử — hợp đồng thật không lưu kết quả OCR ra đĩa.
    """
    from legal_agent.contract_reader.ocr import ocr_from_settings

    return ocr_from_settings(settings, cache_dir)


SOURCE_FORMATS = ("docx", "pdf", "scan", "scan_mo")


def _docx_file(base: Path, doc, *, long: bool = False) -> Path:
    """File .docx sinh từ một hợp đồng mẫu / thử / thử dài."""
    sub = "long" if long else "templates" if doc.kind == "template" else "test"
    return base / sub / f"{doc.id}.docx"


def _test_file(base: Path, doc_id: str, kind: str, source_format: str) -> Path:
    """File .docx / .pdf / scan sinh từ một hợp đồng mẫu/thử."""
    if source_format == "docx":
        return base / ("templates" if kind == "template" else "test") / f"{doc_id}.docx"
    return base / source_format / f"{doc_id}.pdf"


def _cited_laws(kb) -> "CitedLawIndex":
    """Danh mục văn bản hay được viện dẫn ở phần căn cứ, kèm tình trạng trên vbpl.vn."""
    from legal_agent.knowledge.cited import CitedLawIndex

    return CitedLawIndex(kb.cited_laws, kb.vbpl_status)


def _clause_classifier(settings: Settings, kb, docs, use_embeddings: bool, *, memo: bool = False):
    """Bộ nhận diện loại điều khoản; tầng 2 học từ các Điều đã gắn nhãn trong data/contracts/.

    memo: nhớ vector trong bộ nhớ — khi xếp loại lại cùng các đoạn nhiều lần (eval-mixed)."""
    from legal_agent.retrieval import MemoEmbedder
    from legal_agent.review import ClauseClassifier
    from legal_agent.review.service import clause_classifier

    if not use_embeddings:
        return ClauseClassifier(kb.taxonomy)
    embedder = _embedder(settings)
    if memo:
        embedder = MemoEmbedder(embedder)
    with console.status("Nhúng các Điều mẫu (lần đầu mất vài phút)..."):
        return clause_classifier(settings, kb.taxonomy, docs, embedder)


def _law_search(settings: Settings) -> "LawSearch | None":
    """Tìm điều luật cho bước rủi ro ngoài checklist (việc 5.5); None khi LCA_OPEN_ISSUES=false."""
    from legal_agent.retrieval import QdrantUnavailableError
    from legal_agent.review.service import LegalStoreError, law_search_for

    if not settings.open_issues:
        return None
    try:
        embedder = _embedder(settings)
        with console.status("Dựng kho luật để tìm kiếm..."):
            return law_search_for(settings, embedder)
    except (LegalStoreError, QdrantUnavailableError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        console.print("Hoặc tắt bước rủi ro ngoài checklist: đặt LCA_OPEN_ISSUES=false")
        raise typer.Exit(1) from exc


def _contract_agent(settings: Settings) -> "ContractAgent":
    """Agent rà soát có LLM; dừng với thông báo rõ ràng nếu chưa có khóa API."""
    from legal_agent.llm import AnthropicLlm
    from legal_agent.retrieval import QdrantUnavailableError
    from legal_agent.review.agent import ContractAgent
    from legal_agent.review.service import TemplateStoreError, template_clauses_for

    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
    if not key.strip():
        console.print(
            "[red]Chưa có khóa API.[/red] Điền LCA_ANTHROPIC_API_KEY trong backend/.env "
            "(xem backend/.env.example)."
        )
        raise typer.Exit(1)
    try:
        kb = load_knowledge(settings.knowledge_dir)
        # kho điều khoản mẫu của X (Qdrant, việc 2.6): nguồn điều khoản mẫu cho bước đề xuất sửa
        template_clauses = template_clauses_for(settings, load_contracts(settings.contracts_dir))
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    except (QdrantUnavailableError, TemplateStoreError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        console.print(
            "Bật Qdrant: [bold]docker compose up -d qdrant[/bold], nạp kho: "
            "[bold]legal-agent index templates[/bold] — hoặc đặt LCA_TEMPLATE_SOURCE=files"
        )
        raise typer.Exit(1) from exc
    llm = AnthropicLlm(
        key.strip(),
        settings.llm_model,
        effort=settings.llm_effort,
        max_tokens=settings.llm_max_tokens,
    )
    if not settings.llm_redact:
        console.print(
            "[yellow]Đã TẮT ẩn danh hóa: tên, mã số, địa chỉ được gửi nguyên văn.[/yellow]"
        )
    return ContractAgent(
        llm,
        kb.taxonomy,
        kb.checklist.items,
        LegalCorpus(settings.processed_dir / "legal"),
        redact=settings.llm_redact,
        workers=settings.llm_workers,
        template_clauses=template_clauses,
        law=_law_search(settings),
        x_style=kb.style,
    )


def _print_agent_review(review: "AgentReview") -> None:
    labels = {"finding": "[red]RỦI RO[/red]", "needs_review": "[yellow]CẦN XEM XÉT[/yellow]"}
    if not review.findings:
        console.print("[green]Không phát hiện rủi ro nào.[/green]")
    for f in review.findings:
        where = f"Điều {f.article}" if f.article and f.article[0].isdigit() else f.article or "—"
        label = labels[f.outcome]
        if f.risk_kind == "trai_luat":  # cảnh báo trái luật (việc 5.3)
            label = (
                "[bold white on red] TRÁI LUẬT [/bold white on red]"
                if f.outcome == "finding"
                else f"{label} [red](có thể trái luật)[/red]"
            )
        console.print(f"\n{label} [bold]{f.item}[/bold] · {f.severity} · {where} · {f.method}")
        console.print(f"  {f.explanation}")
        if f.quote:
            console.print(f"  [dim]Trích dẫn:[/dim] “{f.quote}”")
        if f.legal_basis:
            console.print(f"  [dim]Căn cứ:[/dim] {', '.join(f.legal_basis)}")
        if f.proposal and f.proposal.kind == "thay":
            console.print(f"  [dim]Đề xuất sửa — thay:[/dim] [red]{f.proposal.before}[/red]")
            console.print(f"  [dim]bằng:[/dim] [green]{f.proposal.after}[/green]")
            if f.proposal.note:
                console.print(f"  [dim]({f.proposal.note})[/dim]")
        elif f.proposal:
            console.print(
                f"  [dim]Đề xuất sửa — chèn thêm:[/dim] [green]{f.proposal.after}[/green]"
            )
        elif f.fix:
            console.print(f"  [dim]Hướng sửa chung:[/dim] {f.fix}")
    if review.rejected:
        console.print(f"\n[dim]Đã loại {len(review.rejected)} câu trả lời ở bước kiểm chứng:[/dim]")
        for r in review.rejected:
            console.print(f"  [dim]- {r.item} ({r.article or '—'}): {r.reason}[/dim]")
    for error in review.errors:
        console.print(f"[yellow]! {error}[/yellow]")
    u = review.usage
    console.print(
        "\n[dim]Mang tính tư vấn; mọi đề xuất cần luật sư Chấp nhận/Từ chối. "
        f"LLM: {int(u['calls'])} lần gọi, {int(u['input_tokens'] + u['cache_read_tokens'])} "
        f"token vào, {int(u['output_tokens'])} token ra, ≈ {u['cost_usd']:.4f} USD.[/dim]"
    )


def _eval_agent(
    settings, kb, cases, agent, classifier, *, title: str, out: Path, meta: dict
) -> None:
    """Chấm Agent có LLM; lưu báo cáo JSON để xem lỗi.

    cases: (đáp án, hàm đọc hợp đồng) — đáp án là hợp đồng thử (ContractDoc) hoặc nhãn hợp đồng
    thật (RealContractLabels); cả hai có hồ sơ hợp đồng để so với Plan của máy.
    """
    import time

    from legal_agent.contract_reader import ContractReadError
    from legal_agent.contract_reader.ocr import OcrError
    from legal_agent.review import review_contract
    from legal_agent.review.evaluation import score_findings, summarize_findings

    scores, details = [], []
    plans_ok = 0
    open_total = open_cover = 0  # rủi ro ngoài checklist (việc 5.5): tổng số, bù được bỏ sót
    cited_laws = _cited_laws(kb)
    total_cost = 0.0
    started = time.monotonic()
    out.parent.mkdir(parents=True, exist_ok=True)

    def save(summary: dict, *, complete: bool) -> None:
        report = {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            **meta,
            "complete": complete,
            "model": settings.llm_model,
            "effort": settings.llm_effort,
            "redact": settings.llm_redact,
            "summary": summary,
            "cost_usd": round(total_cost, 6),
            "contracts": details,
        }
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for n, (truth, read) in enumerate(cases, 1):
        try:
            contract = read()
        except (ContractReadError, OcrError, OSError) as exc:
            console.print(f"[red]{truth.id}: {exc}[/red]")
            continue
        t0 = time.monotonic()
        result = review_contract(
            contract,
            kb.taxonomy,
            kb.checklist.items,
            classifier,
            exclude_source=truth.id,
            cited_laws=cited_laws,
        )
        profile = result.profile
        plan = (profile.contract_type, profile.x_role, profile.condition)
        plan_ok = plan == (truth.contract_type, truth.x_role, truth.condition)
        plans_ok += plan_ok
        review = agent.review(contract, result)
        score = score_findings(review.findings, truth, kb.checklist.items)
        scores.append(score)
        total_cost += review.usage["cost_usd"]
        proposed = sum(f.proposal is not None for f in review.findings)
        # Rủi ro ngoài checklist không chấm theo nhãn (nhãn là item checklist); chỉ đếm, và đếm
        # rủi ro bị bỏ sót mà Điều đó có đề xuất ngoài checklist (luật sư vẫn được nhắc xem)
        opened = [f for f in review.findings if f.method == "ngoai_checklist"]
        skipped = set(score.skipped)
        covered = [
            e.item
            for e in truth.expected
            if e.item in skipped and e.article and any(f.article == e.article for f in opened)
        ]
        open_total += len(opened)
        open_cover += len(covered)
        console.print(
            f"[{n}/{len(cases)}] {truth.id}: đúng {len(score.found)}/"
            f"{len(score.found) + len(score.skipped)}, báo nhầm {len(score.false)}, "
            f"dính bẫy {len(score.traps)}/{score.trap_total}, loại {len(review.rejected)}, "
            f"hỏi lại {len(review.retried)}, "
            f"sửa riêng {proposed}/{proposed + len(review.proposals_rejected)}, "
            f"ngoài checklist {len(opened)}, "
            f"lỗi {len(review.errors)} · "
            f"{time.monotonic() - t0:.0f}s · "
            f"{review.usage['cost_usd']:.4f} USD"
            + ("" if plan_ok else f" · [yellow]Plan sai: {'/'.join(map(str, plan))}[/yellow]")
        )
        details.append(
            {
                "id": truth.id,
                "plan": list(plan),
                "plan_ok": plan_ok,
                "found": score.found,
                "skipped": score.skipped,
                "false": score.false,
                "traps": score.traps,
                "open_issues": len(opened),
                "open_covers_skipped": covered,
                "findings": [f.model_dump() for f in review.findings],
                "rejected": [r.model_dump() for r in review.rejected],
                "errors": review.errors,
                "retried": review.retried,
                # mọi giá trị LLM trích cho item `rule`, kể cả khi đạt — để xem vì sao bị sót
                "rule_checks": [c.model_dump() for c in review.rule_checks],
                "proposals_rejected": [r.model_dump() for r in review.proposals_rejected],
                "usage": review.usage,
                "seconds": round(time.monotonic() - t0, 1),
            }
        )
        # ghi sau mỗi hợp đồng: dừng giữa chừng vẫn giữ được chi tiết các hợp đồng đã chấm
        save(summarize_findings(scores), complete=n == len(cases))
    if not scores:
        raise typer.Exit(1)

    s = summarize_findings(scores)
    table = Table(title=f"Agent rà soát — {title}, {len(scores)} hợp đồng")
    table.add_column("Chỉ số")
    table.add_column("Kết quả", justify="right")
    rows = [
        ("Plan đúng (loại HĐ, vai trò X, điều kiện)", f"{plans_ok}/{len(scores)}"),
        ("Rủi ro tìm đúng (recall)", f"{int(s['found'])}/{int(s['expected'])} ({s['recall']:.1%})"),
        ("Báo nhầm", f"{int(s['false'])}"),
        ("Precision", f"{s['precision']:.1%}"),
        ("Dính bẫy", f"{int(s['traps'])}/{int(s['trap_total'])}"),
        ("Đúng Điều (trên rủi ro tìm đúng)", f"{s['article_accuracy']:.1%}"),
        ("Đúng kết luận rủi ro / cần xem xét", f"{s['outcome_agreement']:.1%}"),
        (
            "Ngoài checklist (cần xem xét, không chấm)",
            f"{open_total} (ở Điều của {open_cover} rủi ro bị sót)",
        ),
    ]
    for key in sorted(k for k in s if k.startswith("recall[")):
        name = key[len("recall[") : -1]
        rows.append((f"Recall {name}", f"{s[key]:.1%} (/{int(s[f'expected[{name}]'])})"))
    elapsed = time.monotonic() - started
    rows += [
        ("Chi phí", f"{total_cost:.4f} USD (≈ {total_cost / len(scores):.4f}/hợp đồng)"),
        ("Thời gian", f"{elapsed:.0f}s (≈ {elapsed / len(scores):.0f}s/hợp đồng)"),
    ]
    for row in rows:
        table.add_row(*row)
    console.print(table)
    console.print(f"Báo cáo chi tiết: {out}")


def _ensure_built(index: "LegalIndex") -> "LegalIndex":
    if index.count() == 0:
        console.print(
            f"[red]Collection '{index.collection}' trống[/red] — chạy `legal-agent index build`."
        )
        raise typer.Exit(1)
    return index


def _print_results(results: list[CrawlResult]) -> None:
    table = Table(title="Kết quả xây kho văn bản luật")
    table.add_column("Mã", style="bold")
    table.add_column("Hiệu lực (vbpl.vn)")
    table.add_column("Bản toàn văn")
    table.add_column("Số Điều", justify="right")
    table.add_column("Trạng thái")
    for r in results:
        if r.error:
            status = f"[red]{r.error}[/red]"
        elif r.warnings:
            status = f"[yellow]{len(r.warnings)} cảnh báo[/yellow]"
        else:
            status = "[green]OK[/green]"
        table.add_row(
            r.code, r.legal_force or "—", r.text_version or "—", str(r.article_count or "—"), status
        )
    console.print(table)

    for r in results:
        notes = list(r.warnings)
        if r.consolidated_candidates:
            notes.append(f"vbpl.vn có {len(r.consolidated_candidates)} văn bản hợp nhất liên quan")
        if r.amendment_candidates:
            notes.append(
                f"vbpl.vn có {len(r.amendment_candidates)} văn bản có thể sửa đổi văn bản này"
            )
        if notes:
            console.print(f"\n[bold]{r.code}[/bold]")
            for note in notes:
                console.print(f"  - {note}")
    console.print("\nChi tiết: data/processed/legal/_report.json")
