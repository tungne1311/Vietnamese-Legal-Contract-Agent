import { NotebookPenIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { MemoryNav } from "@/components/memory-nav";
import { NoAccess } from "@/components/no-access";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { formatDateTime } from "@/lib/format";
import {
  countsLine,
  FILTER_LABELS,
  formatRate,
  matchesFilter,
  parseFilter,
  pastNotes,
  sortFeedback,
  type Filter,
  type ItemFeedback,
  type ItemNote,
} from "@/lib/item-notes";
import { requireAccess, serverApi } from "@/lib/server/session";
import { cn } from "@/lib/utils";

import { NoteEditor } from "./note-editor";

export const metadata: Metadata = { title: "Ghi chú checklist" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const EMPTY: Record<Filter, string> = {
  tu_choi: "Chưa có đề xuất nào bị luật sư từ chối.",
  co_ghi_chu: "Chưa item nào có ghi chú áp dụng.",
  tat_ca: "Checklist chưa có item nào.",
};

/** Lý do hiện ngay trên thẻ; phần còn lại nằm trong "Xem thêm". */
const REASONS_OPEN = 3;

/**
 * Ghi chú áp dụng của checklist (việc 6.2) — docs/item-notes.md. Chỉ trưởng phòng: đọc lý do luật sư
 * từ chối đề xuất, gom theo item, rồi viết ghi chú để Agent đọc kèm câu hỏi của item đó từ lần rà
 * soát sau. Backend cũng chặn (403) và kiểm tra lại mọi thao tác.
 */
export default async function ChecklistNotesPage({ searchParams }: Props) {
  const { allowed, user } = await requireAccess("/checklist-notes");
  if (!allowed) return <NoAccess what="ghi chú checklist" />;
  const chosen = parseFilter((await searchParams).filter);

  const api = await serverApi();
  const [feedback, notes] = await Promise.all([
    api.GET("/checklist-feedback", { cache: "no-store" }),
    api.GET("/item-notes", { cache: "no-store" }),
  ]);
  if (!feedback.data) throw new Error(`GET /checklist-feedback trả mã ${feedback.response.status}`);
  if (!notes.data) throw new Error(`GET /item-notes trả mã ${notes.response.status}`);
  const items = sortFeedback(feedback.data.items.filter((item) => matchesFilter(item, chosen)));
  const past = pastNotes(notes.data);
  const { max_note_chars: maxChars, reasons_shown: reasonsShown } = feedback.data;

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Ghi chú áp dụng của checklist</h1>
        <p className="max-w-3xl text-sm text-muted-foreground">
          Lý do luật sư từ chối đề xuất, gom theo item checklist. Đọc các lý do rồi viết một ghi chú áp dụng — từ lần rà
          soát sau, Agent đọc ghi chú kèm câu hỏi của item đó. Lý do từ chối không gửi cho mô hình; chỉ câu ghi chú bạn
          viết mới đi kèm câu hỏi.
        </p>
      </div>
      <MemoryNav role={user.role} />

      <nav aria-label="Lọc item" className="flex flex-wrap gap-1.5">
        {(Object.keys(FILTER_LABELS) as Filter[]).map((value) => (
          <Link
            key={value}
            href={`/checklist-notes?filter=${value}`}
            aria-current={value === chosen ? "page" : undefined}
            className={cn(buttonVariants({ variant: value === chosen ? "secondary" : "ghost", size: "sm" }))}
          >
            {FILTER_LABELS[value]}
          </Link>
        ))}
      </nav>

      {items.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <NotebookPenIcon />
            </EmptyMedia>
            <EmptyTitle>{EMPTY[chosen]}</EmptyTitle>
            {chosen !== "tat_ca" ? (
              <EmptyDescription>
                Xem “Tất cả item” để viết ghi chú trước cho một item, kể cả khi chưa có đề xuất nào bị từ chối.
              </EmptyDescription>
            ) : null}
          </EmptyHeader>
        </Empty>
      ) : (
        <ul className="flex flex-col gap-3" aria-label="Item checklist">
          {items.map((item) => (
            <li key={item.item}>
              <ItemCard item={item} past={past.get(item.item) ?? []} maxChars={maxChars} reasonsShown={reasonsShown} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ItemCard({
  item,
  past,
  maxChars,
  reasonsShown,
}: {
  item: ItemFeedback;
  past: ItemNote[];
  maxChars: number;
  reasonsShown: number;
}) {
  const titleId = `item-${item.item}-title`;
  const without = formatRate(item.without_note);
  const withNote = formatRate(item.with_note);
  const [open, more] = [item.reasons.slice(0, REASONS_OPEN), item.reasons.slice(REASONS_OPEN)];
  return (
    <article aria-labelledby={titleId} className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm">
      <header className="flex flex-col gap-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <h2 id={titleId} className="font-semibold">
            {item.item} · {item.clause_type_label}
          </h2>
          {item.note ? <Badge className="bg-diff-insert/15 text-foreground">Có ghi chú</Badge> : null}
        </div>
        <p className="text-muted-foreground">{item.question}</p>
      </header>

      <dl className="flex flex-col gap-0.5 text-xs text-muted-foreground">
        <div>
          <dt className="sr-only">Quyết định: </dt>
          <dd>{countsLine(item)}</dd>
        </div>
        {without || withNote ? (
          <div>
            <dt className="inline">Tỷ lệ chấp nhận: </dt>
            <dd className="inline">
              {[without ? `chưa có ghi chú ${without}` : null, withNote ? `có ghi chú ${withNote}` : null]
                .filter(Boolean)
                .join(" · ")}
            </dd>
          </div>
        ) : null}
      </dl>

      {item.reasons.length > 0 ? (
        <section aria-label={`Lý do từ chối ${item.item}`} className="flex flex-col gap-1.5">
          <h3 className="text-xs font-medium text-muted-foreground">
            Lý do từ chối
            {item.rejected_total > item.reasons.length
              ? ` (${reasonsShown} lý do mới nhất trong ${item.rejected_total})`
              : ""}
          </h3>
          <ReasonList reasons={open} />
          {more.length > 0 ? (
            <details className="group">
              <summary className="cursor-pointer text-xs text-link hover:underline">
                Xem thêm {more.length} lý do
              </summary>
              <div className="pt-1.5">
                <ReasonList reasons={more} />
              </div>
            </details>
          ) : null}
        </section>
      ) : null}

      {item.note ? (
        <section aria-label={`Ghi chú đang dùng của ${item.item}`} className="flex flex-col gap-1 rounded-lg bg-muted/50 p-3">
          <h3 className="text-xs font-medium text-muted-foreground">Ghi chú đang dùng</h3>
          <p className="whitespace-pre-line">{item.note.body}</p>
          <p className="text-xs text-muted-foreground">
            {item.note.created_by_name}, {formatDateTime(item.note.created_at)}
          </p>
        </section>
      ) : null}

      {past.length > 0 ? (
        <details>
          <summary className="cursor-pointer text-xs text-link hover:underline">Các bản trước ({past.length})</summary>
          <ul className="flex flex-col gap-2 pt-2 text-xs text-muted-foreground">
            {past.map((note) => (
              <li key={note.id}>
                <p className="whitespace-pre-line text-foreground">{note.body}</p>
                <p>
                  {note.created_by_name}, {formatDateTime(note.created_at)}
                  {note.retired_at
                    ? note.retire_note
                      ? ` · bỏ ${formatDateTime(note.retired_at)} — ${note.retire_note}`
                      : ` · thay bằng bản mới ${formatDateTime(note.retired_at)}`
                    : ""}
                </p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {item.note_blocker ? (
        <p className="border-t pt-3 text-xs text-muted-foreground">Không ghi chú được: {item.note_blocker}.</p>
      ) : (
        <NoteEditor item={item.item} note={item.note} maxChars={maxChars} titleId={titleId} />
      )}
    </article>
  );
}

function ReasonList({ reasons }: { reasons: ItemFeedback["reasons"] }) {
  return (
    <ul className="flex flex-col gap-1.5">
      {reasons.map((reason) => (
        <li key={reason.decision_id} className="border-l-2 pl-3">
          <p className="whitespace-pre-line">{reason.reason}</p>
          <p className="text-xs text-muted-foreground">
            {reason.decided_by_name}, {formatDateTime(reason.created_at)}
            {reason.contract_id !== null ? (
              <>
                {" · "}
                <Link href={`/contracts/${reason.contract_id}`} className="text-link hover:underline">
                  {reason.contract_title ?? `hợp đồng #${reason.contract_id}`}
                </Link>
              </>
            ) : null}
            {reason.with_note ? " · sau khi có ghi chú" : ""}
          </p>
        </li>
      ))}
    </ul>
  );
}
