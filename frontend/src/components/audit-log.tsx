import { ChevronLeftIcon, ChevronRightIcon, ScrollTextIcon } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import {
  actorLabel,
  auditHref,
  contractLabel,
  subjectLabel,
  type AuditEntry,
  type AuditFilters,
} from "@/lib/audit";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Các dòng nhật ký, mới nhất trước: lúc nào, ai, làm gì (việc 4.4). Chỉ để xem — nhật ký không
 * sửa, không xóa được (docs/audit.md).
 */
export function AuditLog({
  entries,
  showContract,
  empty,
}: {
  entries: AuditEntry[];
  showContract: boolean;
  /** Lời nhắn khi không có dòng nào — vd theo bộ lọc đang chọn; mặc định: nhật ký còn trống. */
  empty?: { title: string; description: string };
}) {
  if (entries.length === 0) {
    return (
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <ScrollTextIcon />
          </EmptyMedia>
          <EmptyTitle>{empty?.title ?? "Chưa có dòng nào"}</EmptyTitle>
          <EmptyDescription>
            {empty?.description ?? "Mỗi việc làm với hợp đồng hoặc tài khoản sẽ được ghi ở đây."}
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  return (
    <ol aria-label="Nhật ký, mới nhất trước" className="divide-y rounded-lg border bg-card">
      {entries.map((entry) => (
        <li
          key={entry.id}
          className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 px-4 py-3 sm:grid-cols-[8.5rem_12rem_minmax(0,1fr)] sm:gap-x-4"
        >
          <time dateTime={entry.occurred_at} className="text-sm text-muted-foreground tabular-nums">
            {formatDateTime(entry.occurred_at)}
          </time>
          <span className="text-sm font-medium break-words">{actorLabel(entry)}</span>
          {/* điện thoại: giờ và người làm chung một dòng, câu mô tả xuống dòng dưới */}
          <div className="col-span-2 flex min-w-0 flex-col gap-0.5 sm:col-span-1">
            <p className="text-sm break-words">{entry.summary}</p>
            <EntryContext entry={entry} showContract={showContract} />
          </div>
        </li>
      ))}
    </ol>
  );
}

function EntryContext({ entry, showContract }: { entry: AuditEntry; showContract: boolean }) {
  const contract = showContract ? contractLabel(entry) : null;
  const subject = subjectLabel(entry);
  if (!contract && !subject) return null;
  return (
    <p className="text-sm text-muted-foreground break-words">
      {contract ? (
        entry.contract_title !== null ? (
          <Link
            href={`/contracts/${entry.contract_id}`}
            className="rounded-sm underline-offset-4 outline-none hover:text-foreground hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {contract}
          </Link>
        ) : (
          contract
        )
      ) : null}
      {contract && subject ? " · " : null}
      {subject ? `Tài khoản: ${subject}` : null}
    </p>
  );
}

/** "Mới nhất" / "Cũ hơn" — phân trang theo mã dòng, giữ bộ lọc đang chọn. */
export function AuditPager({
  path,
  filters,
  nextBefore,
}: {
  path: string;
  filters: AuditFilters;
  nextBefore: number | null;
}) {
  if (!filters.before && nextBefore === null) return null;
  return (
    <nav aria-label="Trang nhật ký" className="flex flex-wrap justify-between gap-2">
      {filters.before ? (
        <Link href={auditHref(path, { ...filters, before: undefined })} className={cn(buttonVariants({ variant: "outline" }))}>
          <ChevronLeftIcon data-icon="inline-start" aria-hidden="true" />
          Mới nhất
        </Link>
      ) : (
        <span />
      )}
      {nextBefore !== null ? (
        <Link
          href={auditHref(path, { ...filters, before: nextBefore })}
          className={cn(buttonVariants({ variant: "outline" }))}
        >
          Cũ hơn
          <ChevronRightIcon data-icon="inline-end" aria-hidden="true" />
        </Link>
      ) : null}
    </nav>
  );
}
