import { LibraryBigIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { formatDateTime } from "@/lib/format";
import {
  ALL_STATUSES,
  defaultStatus,
  parseStatus,
  PREFERRED_STATUS_LABELS,
  sortClauses,
  type PreferredClause,
  type PreferredStatus,
  type StatusFilter,
} from "@/lib/library";
import { requireAccess, serverApi } from "@/lib/server/session";
import { cn } from "@/lib/utils";

import { ClauseActions } from "./clause-actions";

export const metadata: Metadata = { title: "Kho điều khoản" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const STATUS_STYLE: Record<PreferredStatus, string> = {
  cho_duyet: "bg-warning/20 text-warning-foreground",
  da_duyet: "bg-diff-insert/15 text-foreground",
  tu_choi: "bg-muted text-muted-foreground",
  ngung_dung: "bg-muted text-muted-foreground",
};

const EMPTY: Record<StatusFilter, string> = {
  cho_duyet: "Không có đề nghị nào đang chờ duyệt.",
  da_duyet: "Kho chưa có điều khoản nào đang dùng.",
  tu_choi: "Không có đề nghị nào bị từ chối.",
  ngung_dung: "Không có điều khoản nào đã ngừng dùng.",
  [ALL_STATUSES]: "Kho chưa có điều khoản nào.",
};

/**
 * Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md. Mọi người xem được; trưởng phòng
 * duyệt / từ chối đề nghị và ngừng dùng điều khoản. Backend lọc theo quyền (chuyên viên chỉ thấy điều
 * khoản đã duyệt và đề nghị của chính mình) và kiểm tra lại mọi thao tác.
 */
export default async function PreferredClausesPage({ searchParams }: Props) {
  const { user } = await requireAccess("/preferred-clauses");
  const head = user.role === "truong_phong";
  const chosen = parseStatus((await searchParams).status) ?? defaultStatus(head);

  const api = await serverApi();
  const list = await api.GET("/preferred-clauses", {
    params: { query: { status: chosen === ALL_STATUSES ? undefined : chosen } },
    cache: "no-store",
  });
  if (!list.data) throw new Error(`GET /preferred-clauses trả mã ${list.response.status}`);
  const clauses = sortClauses(list.data);
  const filters: StatusFilter[] = [...(Object.keys(PREFERRED_STATUS_LABELS) as PreferredStatus[]), ALL_STATUSES];

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Kho điều khoản ưa dùng</h1>
        <p className="max-w-3xl text-sm text-muted-foreground">
          Câu chữ chuyên viên đã sửa trong hợp đồng thật, bỏ thông tin riêng, trưởng phòng duyệt. Khi rà soát, bước
          đề xuất sửa ưu tiên các điều khoản đang dùng, đúng loại hợp đồng và loại điều khoản.
          {head ? "" : " Đề nghị thêm từ nút “Đề nghị đưa vào kho” trên một đề xuất bạn đã sửa."}
        </p>
      </div>

      <nav aria-label="Lọc theo trạng thái" className="flex flex-wrap gap-1.5">
        {filters.map((value) => (
          <Link
            key={value}
            href={`/preferred-clauses?status=${value}`}
            aria-current={value === chosen ? "page" : undefined}
            className={cn(buttonVariants({ variant: value === chosen ? "secondary" : "ghost", size: "sm" }))}
          >
            {value === ALL_STATUSES ? "Tất cả" : PREFERRED_STATUS_LABELS[value]}
          </Link>
        ))}
      </nav>

      {clauses.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <LibraryBigIcon />
            </EmptyMedia>
            <EmptyTitle>{EMPTY[chosen]}</EmptyTitle>
            {chosen === "da_duyet" || chosen === ALL_STATUSES ? (
              <EmptyDescription>
                Chuyên viên sửa một đề xuất (“Sửa”) rồi bấm “Đề nghị đưa vào kho”; trưởng phòng duyệt thì điều khoản
                hiện ở đây.
              </EmptyDescription>
            ) : null}
          </EmptyHeader>
        </Empty>
      ) : (
        <ul className="flex flex-col gap-3" aria-label="Điều khoản trong kho">
          {clauses.map((clause) => (
            <li key={clause.id}>
              <ClauseCard clause={clause} head={head} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ClauseCard({ clause, head }: { clause: PreferredClause; head: boolean }) {
  const titleId = `clause-${clause.id}-title`;
  return (
    <article aria-labelledby={titleId} className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm">
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Badge className={STATUS_STYLE[clause.status]}>{PREFERRED_STATUS_LABELS[clause.status]}</Badge>
        <h2 id={titleId} className="font-semibold">
          {clause.title}
        </h2>
        <span className="text-xs text-muted-foreground">
          #{clause.id} · {clause.contract_type_label} · {clause.clause_type_label}
          {clause.item ? ` · ${clause.item}` : ""} · X là Bên {clause.x_party}
        </span>
      </header>

      <p className="font-serif whitespace-pre-line">{clause.body}</p>

      {clause.note ? <p className="text-muted-foreground">Vì sao nên dùng: {clause.note}</p> : null}

      <dl className="flex flex-col gap-0.5 border-t pt-2 text-xs text-muted-foreground">
        <div>
          <dt className="inline">Đề nghị: </dt>
          <dd className="inline">
            {clause.proposed_by_name}, {formatDateTime(clause.proposed_at)}
            {clause.contract_id !== null ? (
              <>
                {" · từ "}
                <Link href={`/contracts/${clause.contract_id}`} className="text-link hover:underline">
                  {clause.contract_title ?? `hợp đồng #${clause.contract_id}`}
                </Link>
              </>
            ) : null}
          </dd>
        </div>
        {clause.reviewed_at ? (
          <div>
            <dt className="inline">{clause.status === "tu_choi" ? "Từ chối: " : "Duyệt: "}</dt>
            <dd className="inline">
              {clause.reviewed_by_name}, {formatDateTime(clause.reviewed_at)}
              {clause.review_note ? ` — ${clause.review_note}` : ""}
            </dd>
          </div>
        ) : null}
        {clause.retired_at ? (
          <div>
            <dt className="inline">Ngừng dùng: </dt>
            <dd className="inline">
              {clause.retired_by_name}, {formatDateTime(clause.retired_at)}
              {clause.retire_note ? ` — ${clause.retire_note}` : ""}
            </dd>
          </div>
        ) : null}
      </dl>

      {head && (clause.status === "cho_duyet" || clause.status === "da_duyet") ? (
        <ClauseActions clauseId={clause.id} status={clause.status} titleId={titleId} />
      ) : null}
    </article>
  );
}
