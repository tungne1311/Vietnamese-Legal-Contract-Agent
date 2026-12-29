import { Fragment } from "react";

import { Badge } from "@/components/ui/badge";
import type { Schemas } from "@/lib/api/client";
import { DECISION_LABELS } from "@/lib/api/labels";
import { anchorFor, insertionAnchor, PREAMBLE } from "@/lib/review";
import { cn } from "@/lib/utils";

/**
 * Toàn văn như `GET …/content` trả về. `details` của mỗi bên là cặp (tên, giá trị); openapi-fetch
 * suy ra kiểu mảng chuỗi thường, nên nhận cả hai.
 */
type Parsed = Omit<Schemas["ParsedContract"], "parties"> & {
  parties: (Omit<Schemas["ParsedParty"], "details"> & { details: string[][] })[];
};

/**
 * Toàn văn hợp đồng đã đọc, theo đúng từng dòng của bản gốc (`lines`, gồm cả số khoản "1.1."), để
 * đoạn trích của đề xuất khớp nguyên văn. Mỗi Điều / phụ lục có neo `dieu-15`, `phu-luc-1` — màn rà
 * soát cuộn tới và tô đoạn trích ở đây.
 */
/** Một điều khoản đề xuất chèn (rủi ro "thiếu", việc 3.5), hiện ngay trong toàn văn. */
export type Insertion = {
  findingId: number;
  /** Chèn sau Điều số này; null = cuối phần các Điều. */
  afterArticle: string | null;
  title: string;
  /** Câu sẽ chèn: đoạn sửa đề xuất, hoặc câu chuyên viên đã sửa; null = chưa có đoạn soạn sẵn. */
  text: string | null;
  /** Hướng sửa chung của checklist, khi chưa có đoạn soạn sẵn. */
  guidance: string | null;
  decision: Schemas["DecisionOut"]["action"] | null;
};

export function ContractDocument({ parsed, insertions = [] }: { parsed: Parsed; insertions?: Insertion[] }) {
  const lastArticle = parsed.articles.at(-1)?.number ?? null;
  const insertedAfter = (number: string | null) =>
    insertions
      .filter((insertion) => (insertion.afterArticle ?? lastArticle) === number)
      .map((insertion) => <InsertionBlock key={insertion.findingId} insertion={insertion} />);

  return (
    <article className="flex flex-col gap-6 font-serif text-[0.95rem] leading-relaxed">
      <header className="flex flex-col items-center gap-1 text-center">
        {parsed.preamble.length > 0 ? (
          // Neo "can-cu": đề xuất cho văn bản hết hiệu lực ở phần căn cứ (việc 5.4) cuộn tới đây
          <div
            id={anchorFor(PREAMBLE) ?? undefined}
            className="-mx-3 mb-3 flex scroll-mt-4 flex-col gap-0.5 self-stretch rounded-lg px-3 py-2 text-left text-sm text-muted-foreground italic transition-colors data-active:bg-accent/60"
          >
            {parsed.preamble.map((line, index) => (
              <p key={index}>{line}</p>
            ))}
          </div>
        ) : null}
        {parsed.title ? <h2 className="text-lg font-bold">{parsed.title}</h2> : null}
        {parsed.number ? <p className="text-sm">{parsed.number}</p> : null}
      </header>

      {parsed.intro ? <p>{parsed.intro}</p> : null}

      {parsed.parties.length > 0 ? (
        <section aria-label="Các bên" className="flex flex-col gap-4">
          {parsed.parties.map((party) => (
            <div key={party.role} className="flex flex-col gap-1">
              <p className="flex flex-wrap items-center gap-2 font-semibold">
                <span>
                  {/* Nhãn trong file thường đã có dấu hai chấm cuối: "BÊN A (sau đây gọi là “Bên A”):" */}
                  {party.label.replace(/[:\s]+$/, "")}: {party.name}
                </span>
                {party.is_x ? (
                  <Badge variant="secondary" className="font-sans">
                    Tập đoàn X
                  </Badge>
                ) : null}
              </p>
              {/* Cột nhãn vừa chữ nhưng không quá 40%: nhãn dài ("Văn bản ủy quyền (nếu người ký …)")
                  xuống dòng thay vì ép cột giá trị còn một hai chữ mỗi dòng */}
              <dl className="grid grid-cols-[fit-content(40%)_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-sm">
                {party.details.map(([key, value], index) => (
                  <div key={index} className="contents">
                    <dt className="text-muted-foreground">{key}:</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </section>
      ) : null}

      {parsed.lead_in ? <p>{parsed.lead_in}</p> : null}

      {parsed.articles.map((article) => (
        <Fragment key={article.number}>
        <section
          id={anchorFor(article.number) ?? undefined}
          className="-mx-3 flex scroll-mt-4 flex-col gap-1.5 rounded-lg px-3 py-2 transition-colors data-active:bg-accent/60"
        >
          <h3 className="font-bold">
            Điều {article.number}. {article.title}
          </h3>
          {article.lines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
          {article.tables.map((table, index) => (
            <DocumentTable key={index} rows={table} />
          ))}
        </section>
        {insertedAfter(article.number)}
        </Fragment>
      ))}
      {parsed.articles.length === 0 ? insertedAfter(null) : null}

      {parsed.appendices.map((appendix, index) => (
        <section
          key={index}
          id={anchorFor(`PL${index + 1}`) ?? undefined}
          className="-mx-3 flex scroll-mt-4 flex-col gap-1.5 rounded-lg border-t px-3 pt-6 pb-2 transition-colors data-active:bg-accent/60"
        >
          <h3 className="font-bold">{appendix.title}</h3>
          {appendix.lines.map((line, lineIndex) => (
            <p key={lineIndex}>{line}</p>
          ))}
          {appendix.tables.map((table, tableIndex) => (
            <DocumentTable key={tableIndex} rows={table} />
          ))}
        </section>
      ))}

      {parsed.signature.length > 0 ? (
        <footer className="grid grid-cols-2 gap-x-6 gap-y-1 pt-4 text-center text-sm">
          {parsed.signature.map((line, index) => (
            <p key={index} className={index < 2 ? "font-semibold" : "text-muted-foreground"}>
              {line}
            </p>
          ))}
        </footer>
      ) : null}
    </article>
  );
}

function DocumentTable({ rows }: { rows: string[][] }) {
  return (
    <div className="my-1 overflow-x-auto">
      <table className="w-full border-collapse font-sans text-sm">
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="border px-2 py-1 align-top">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Khối "đề xuất chèn" trong toàn văn, kiểu track-changes: chữ xanh, viền đứt. Từ chối thì mờ đi và
 * gạch ngang — hợp đồng giữ nguyên.
 */
function InsertionBlock({ insertion }: { insertion: Insertion }) {
  const rejected = insertion.decision === "tu_choi";
  return (
    <aside
      id={insertionAnchor(insertion.findingId)}
      aria-label={`Đề xuất chèn: ${insertion.title}`}
      className={cn(
        "-mx-3 flex scroll-mt-4 flex-col gap-1.5 rounded-lg border-2 border-dashed border-diff-insert/50 px-3 py-2 transition-colors data-active:bg-accent/60",
        rejected && "opacity-60",
      )}
    >
      <p className="flex flex-wrap items-center gap-2 font-sans text-xs font-medium text-diff-insert">
        Đề xuất chèn điều khoản: {insertion.title}
        {insertion.decision ? (
          <Badge variant="outline" className="font-normal">
            {DECISION_LABELS[insertion.decision]}
          </Badge>
        ) : null}
      </p>
      {insertion.text ? (
        <ins
          className={cn(
            "rounded-sm bg-diff-insert-bg text-diff-insert no-underline whitespace-pre-line",
            rejected && "line-through",
          )}
        >
          <span className="sr-only">thêm: </span>
          {insertion.text}
        </ins>
      ) : (
        <p className="font-sans text-sm text-muted-foreground">
          Hợp đồng thiếu điều khoản này; chưa có đoạn soạn sẵn đạt kiểm tra.
          {insertion.guidance ? ` Hướng sửa: ${insertion.guidance}` : ""}
        </p>
      )}
    </aside>
  );
}
