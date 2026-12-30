import { LibraryBigIcon, SearchIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { MemoryNav } from "@/components/memory-nav";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { TrackChanges } from "@/components/track-changes";
import { Input } from "@/components/ui/input";
import type { Schemas } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import {
  ALL_STATUSES,
  clauseAnchor,
  defaultStatus,
  kindOptions,
  libraryHref,
  lineage,
  MAX_QUERY_CHARS,
  parseQuery,
  parseStatus,
  PREFERRED_STATUS_LABELS,
  similarityLabel,
  sortClauses,
  type PreferredClause,
  type PreferredStatus,
  type StatusFilter,
} from "@/lib/library";
import { requireAccess, serverApi } from "@/lib/server/session";
import { cn } from "@/lib/utils";

import { ClauseActions } from "./clause-actions";
import { MergeActions } from "./merge-actions";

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
 * Kho điều khoản ưa dùng (việc 6.1, quản lý ở việc 6.5) — docs/preferred-clauses.md. Mọi người xem và
 * tìm được; trưởng phòng duyệt / từ chối đề nghị, sửa và ngừng dùng điều khoản, gộp điều khoản gần
 * giống. Backend lọc theo quyền (chuyên viên chỉ thấy điều khoản đã duyệt và đề nghị của chính mình)
 * và kiểm tra lại mọi thao tác.
 */
export default async function PreferredClausesPage({ searchParams }: Props) {
  const { user } = await requireAccess("/preferred-clauses");
  const head = user.role === "truong_phong";
  const params = await searchParams;
  const chosen = parseStatus(params.status) ?? defaultStatus(head);
  const query = parseQuery(params.q);
  // Gợi ý gộp: chỉ trưởng phòng, khi xem điều khoản đang dùng và không tìm gì
  const showSimilar = head && query === undefined && (chosen === "da_duyet" || chosen === ALL_STATUSES);

  const api = await serverApi();
  const [list, kinds, similar] = await Promise.all([
    api.GET("/preferred-clauses", {
      params: { query: { status: chosen === ALL_STATUSES ? undefined : chosen, q: query } },
      cache: "no-store",
    }),
    head ? api.GET("/clause-types", { cache: "no-store" }) : null,
    showSimilar ? api.GET("/preferred-clauses/similar", { cache: "no-store" }) : null,
  ]);
  if (!list.data) throw new Error(`GET /preferred-clauses trả mã ${list.response.status}`);
  if (kinds && !kinds.data) throw new Error(`GET /clause-types trả mã ${kinds.response.status}`);
  if (similar && !similar.data) throw new Error(`GET /preferred-clauses/similar trả mã ${similar.response.status}`);
  const clauses = sortClauses(list.data);
  const filters: StatusFilter[] = [...(Object.keys(PREFERRED_STATUS_LABELS) as PreferredStatus[]), ALL_STATUSES];
  const pairs = similar?.data ?? [];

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
      <MemoryNav role={user.role} />

      <div className="flex flex-col gap-3">
        {/* GET form: chữ đang tìm nằm trên địa chỉ trang, gửi lại / đánh dấu trang được */}
        <form
          method="get"
          action="/preferred-clauses"
          role="search"
          aria-label="Tìm trong kho điều khoản"
          className="flex max-w-xl gap-2"
        >
          <input type="hidden" name="status" value={chosen} />
          <Input
            type="search"
            name="q"
            defaultValue={query}
            maxLength={MAX_QUERY_CHARS}
            aria-label="Tìm điều khoản"
            placeholder="Tìm theo tên, câu chữ, loại điều khoản, mã #… — gõ không dấu được"
          />
          <Button type="submit" variant="outline">
            <SearchIcon data-icon="inline-start" />
            Tìm
          </Button>
        </form>

        <nav aria-label="Lọc theo trạng thái" className="flex flex-wrap gap-1.5">
          {filters.map((value) => (
            <Link
              key={value}
              href={libraryHref(value, query)}
              aria-current={value === chosen ? "page" : undefined}
              className={cn(buttonVariants({ variant: value === chosen ? "secondary" : "ghost", size: "sm" }))}
            >
              {value === ALL_STATUSES ? "Tất cả" : PREFERRED_STATUS_LABELS[value]}
            </Link>
          ))}
        </nav>
      </div>

      {pairs.length > 0 ? <SimilarPairs pairs={pairs} /> : null}

      {query !== undefined ? (
        <p className="text-sm text-muted-foreground" role="status">
          {clauses.length} điều khoản khớp “{query}”.{" "}
          <Link href={libraryHref(chosen)} className="text-link hover:underline">
            Bỏ tìm
          </Link>
        </p>
      ) : null}

      {clauses.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <LibraryBigIcon />
            </EmptyMedia>
            <EmptyTitle>{query !== undefined ? "Không có điều khoản nào khớp." : EMPTY[chosen]}</EmptyTitle>
            {query !== undefined ? (
              <EmptyDescription>
                Thử ít từ hơn, hoặc{" "}
                <Link href={libraryHref(ALL_STATUSES, query)} className="text-link hover:underline">
                  tìm trong mọi trạng thái
                </Link>
                .
              </EmptyDescription>
            ) : chosen === "da_duyet" || chosen === ALL_STATUSES ? (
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
              <ClauseCard
                clause={clause}
                head={head}
                kinds={kinds?.data ? kindOptions(kinds.data, clause.contract_type) : []}
              />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** Các cặp điều khoản đang dùng gần giống nhau: câu chữ đặt cạnh nhau, chỗ khác tô màu, nút gộp. */
function SimilarPairs({ pairs }: { pairs: Schemas["SimilarPairOut"][] }) {
  return (
    <section id="gan-giong" aria-labelledby="gan-giong-title" className="flex scroll-mt-20 flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id="gan-giong-title" className="text-lg font-semibold">
          Điều khoản gần giống nhau ({pairs.length})
        </h2>
        <p className="max-w-3xl text-sm text-muted-foreground">
          Cùng loại hợp đồng và loại điều khoản, câu chữ giống từ 80% trở lên. Gộp để bước đề xuất sửa không đưa hai
          bản gần như nhau cho cùng một chỗ.
        </p>
      </div>
      <ul className="flex flex-col gap-3">
        {pairs.map(({ first, second, similarity }) => {
          const labelId = `gan-giong-${first.id}-${second.id}`;
          return (
            <li key={labelId} className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm">
              <p id={labelId} className="font-medium">
                <Link href={`#${clauseAnchor(first.id)}`} className="text-link hover:underline">
                  #{first.id} {first.title}
                </Link>
                {" và "}
                <Link href={`#${clauseAnchor(second.id)}`} className="text-link hover:underline">
                  #{second.id} {second.title}
                </Link>
                <span className="font-normal text-muted-foreground">
                  {" "}
                  · {first.contract_type_label} · {first.clause_type_label} · {similarityLabel(similarity)}
                </span>
              </p>
              <div className="flex flex-col gap-1">
                <p className="text-xs text-muted-foreground">
                  Chữ gạch ngang chỉ có ở #{first.id}, chữ tô xanh chỉ có ở #{second.id}.
                </p>
                <TrackChanges before={first.body} after={second.body} />
              </div>
              <MergeActions first={first.id} second={second.id} labelId={labelId} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function ClauseCard({
  clause,
  head,
  kinds,
}: {
  clause: PreferredClause;
  head: boolean;
  kinds: Schemas["ClauseTypeOut"][];
}) {
  const titleId = `clause-${clause.id}-title`;
  const links = lineage(clause);
  return (
    <article
      id={clauseAnchor(clause.id)}
      aria-labelledby={titleId}
      className="flex scroll-mt-20 flex-col gap-3 rounded-xl border bg-card p-4 text-sm"
    >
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
            <dt className="inline">
              {clause.status === "tu_choi" ? "Từ chối: " : clause.replaces_id !== null ? "Sửa và duyệt: " : "Duyệt: "}
            </dt>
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
        {links.length > 0 ? (
          <div>
            <dt className="inline">Liên quan: </dt>
            <dd className="inline">
              {links.map((link, index) => (
                <span key={link.label}>
                  {index > 0 ? " · " : ""}
                  {link.label}{" "}
                  {link.ids.map((id, at) => (
                    <span key={id}>
                      {at > 0 ? ", " : ""}
                      {/* "Tất cả" có mọi điều khoản người xem thấy, nên liên kết luôn tới được thẻ */}
                      <Link
                        href={`${libraryHref(ALL_STATUSES)}#${clauseAnchor(id)}`}
                        className="text-link hover:underline"
                      >
                        #{id}
                      </Link>
                    </span>
                  ))}
                </span>
              ))}
            </dd>
          </div>
        ) : null}
      </dl>

      {head && (clause.status === "cho_duyet" || clause.status === "da_duyet") ? (
        <ClauseActions clause={{ ...clause, status: clause.status }} kinds={kinds} titleId={titleId} />
      ) : null}
    </article>
  );
}
