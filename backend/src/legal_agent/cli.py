"""Dòng lệnh: `legal-agent --help`."""

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, TimeElapsedColumn, TimeRemainingColumn
from rich.table import Table

from legal_agent.config import Settings, get_settings
from legal_agent.contracts import (
    ContractFileError,
    load_contracts,
    render_docx,
    validate_contracts,
)
from legal_agent.knowledge import (
    KnowledgeFileError,
    load_knowledge,
    load_legal_sources,
    validate_knowledge,
)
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
    from legal_agent.retrieval import Embedder, LegalIndex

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

console = Console()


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


@knowledge_app.command("validate")
def knowledge_validate() -> None:
    """Kiểm tra taxonomy.yaml, checklist.yaml, legal_sources.yaml có khớp nhau không."""
    settings = get_settings()
    try:
        kb = load_knowledge(settings.knowledge_dir)
    except KnowledgeFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    items, sources = kb.checklist.items, kb.legal_sources.sources
    report = validate_knowledge(kb)
    # Căn cứ pháp lý phải trỏ tới Điều/khoản/điểm có thật trong kho văn bản đã crawl
    ref_errors, ref_todos = check_references(
        {i.id: i.legal_basis for i in items}, LegalCorpus(settings.processed_dir / "legal")
    )
    report.errors.extend(ref_errors)
    report.todos.extend(ref_todos)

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


@contracts_app.command("render")
def contracts_render() -> None:
    """Sinh file .docx cho mọi hợp đồng → data/processed/contracts/."""
    settings = get_settings()
    try:
        docs = load_contracts(settings.contracts_dir)
    except ContractFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    output = settings.processed_dir / "contracts"
    locked = []
    for doc in docs:
        path = output / ("templates" if doc.kind == "template" else "test") / f"{doc.id}.docx"
        try:
            render_docx(doc, path)
        except PermissionError:  # file đang mở trong Word
            locked.append(path.name)
    console.print(
        f"[green]OK[/green] — {len(docs) - len(locked)} file .docx trong "
        f"{output.relative_to(settings.data_dir).as_posix()}/"
    )
    if locked:
        console.print(f"[yellow]Không ghi được (đang mở trong Word?):[/yellow] {', '.join(locked)}")
        raise typer.Exit(1)


@contracts_app.command("read")
def contracts_read(
    path: Annotated[Path, typer.Argument(help="File hợp đồng .docx, .pdf hoặc ảnh scan.")],
    as_json: Annotated[bool, typer.Option("--json", help="In toàn bộ kết quả dạng JSON.")] = False,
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
        str, typer.Option("--format", help="docx | pdf | scan (scan cần Document AI).")
    ] = "docx",
) -> None:
    """Chấm phần đọc hợp đồng: đọc file sinh từ hợp đồng mẫu/thử rồi so với YAML gốc."""
    from legal_agent.contract_reader import ContractReadError, read_contract
    from legal_agent.contract_reader.evaluation import score_reading, summarize
    from legal_agent.contract_reader.ocr import OcrError

    if source_format not in ("docx", "pdf", "scan"):
        console.print("[red]--format phải là docx, pdf hoặc scan[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    base = settings.processed_dir / "contracts"
    ocr = _ocr(settings, cache_dir=base / "ocr_cache") if source_format == "scan" else None
    if source_format == "scan" and ocr is None:
        console.print(
            "[red]Chưa cấu hình Document AI[/red] (LCA_DOCAI_*) — xem docs/contract-reader.md"
        )
        raise typer.Exit(1)
    try:
        docs = load_contracts(settings.contracts_dir)
    except ContractFileError as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc

    scores, missing = [], []
    for doc in docs:
        if source_format == "docx":
            path = base / ("templates" if doc.kind == "template" else "test") / f"{doc.id}.docx"
        else:
            path = base / source_format / f"{doc.id}.pdf"
        if not path.exists():
            missing.append(doc.id)
            continue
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
        scores.append(score_reading(parsed, doc))
    if missing:
        console.print(
            f"[yellow]Chưa có file {source_format} cho {len(missing)} hợp đồng[/yellow] "
            "(docx: chạy `contracts render`; pdf/scan: xem docs/contract-reader.md)"
        )
    if not scores:
        raise typer.Exit(1)

    s = summarize(scores)
    table = Table(title=f"Đọc {len(scores)} hợp đồng ({source_format}), {int(s['articles'])} Điều")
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
        ("Phụ lục", "appendices"),
        ("Hợp đồng đọc không sai chỗ nào", "perfect"),
    ):
        table.add_row(label, f"{s[key]:.1%}")
    console.print(table)
    for score in scores:
        if not score.perfect:
            more = f" (+{len(score.problems) - 3})" if len(score.problems) > 3 else ""
            console.print(
                f"  [yellow]{score.doc_id}[/yellow]: {'; '.join(score.problems[:3])}{more}"
            )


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
) -> None:
    """Đo chất lượng tìm kiếm: câu hỏi có tìm ra đúng căn cứ luật của item checklist không."""
    from legal_agent.retrieval import SEARCH_MODES, KeywordEncoder
    from legal_agent.retrieval.evaluation import (
        EvalCase,
        build_cases,
        build_contract_cases,
        evaluate,
    )

    if source not in ("checklist", "contracts"):
        console.print("[red]--source phải là checklist hoặc contracts[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    try:
        items = load_knowledge(settings.knowledge_dir).checklist.items
        docs = load_contracts(settings.contracts_dir) if source == "contracts" else []
    except (KnowledgeFileError, ContractFileError) as exc:
        console.print(f"[red]LỖI[/red] {exc}")
        raise typer.Exit(1) from exc
    cases = build_cases(items) if source == "checklist" else build_contract_cases(docs, items)
    if not cases:
        console.print("[red]Không có câu hỏi nào để đánh giá.[/red]")
        raise typer.Exit(1)
    index = _ensure_built(_connect_index(settings))
    embedder = _embedder(settings)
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
    table = Table(
        title=f"Đánh giá tìm kiếm — {len(cases)} câu hỏi ({source}), {n_refs} căn cứ"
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
    output = settings.processed_dir / "legal" / f"retrieval_eval{suffix}.json"
    output.write_text(
        json.dumps(
            {
                "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "model": embedder.fingerprint,
                "collection": index.collection,
                "source": source,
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


def _load_chunks(settings: Settings) -> list[LegalChunk]:
    path = settings.processed_dir / "legal" / "chunks.jsonl"
    if not path.exists():
        console.print("[red]Chưa có chunks.jsonl[/red] — chạy `legal-agent corpus chunk` trước.")
        raise typer.Exit(1)
    with path.open(encoding="utf-8") as f:
        return [LegalChunk.model_validate_json(line) for line in f if line.strip()]


def _embedder(settings: Settings) -> "Embedder":
    from legal_agent.retrieval import SentenceTransformerEmbedder

    with console.status(f"Nạp mô hình {settings.embedding_model}..."):
        return SentenceTransformerEmbedder(
            settings.embedding_model,
            revision=settings.embedding_revision,
            cache_dir=settings.models_dir,
            device=settings.embedding_device,
            max_seq_length=settings.embedding_max_seq_length,
            batch_size=settings.embedding_batch_size,
        )


def _embedding_cache_path(settings: Settings) -> Path:
    name = settings.embedding_model.replace("/", "__")
    return settings.processed_dir / "legal" / "embeddings" / f"{name}.npz"


def _embed_chunks(settings: Settings, chunks: list[LegalChunk]) -> tuple["Embedder", "np.ndarray"]:
    from legal_agent.retrieval import EmbeddingCache, embed_with_cache

    embedder = _embedder(settings)
    cache = EmbeddingCache(_embedding_cache_path(settings), embedder.fingerprint)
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
    if not (settings.docai_project_id and settings.docai_processor_id):
        return None
    from legal_agent.contract_reader.ocr import DocumentAiOcr

    return DocumentAiOcr(
        settings.docai_project_id,
        settings.docai_location,
        settings.docai_processor_id,
        credentials_file=settings.docai_credentials_file,
        cache_dir=cache_dir,
    )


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
