/**
 * Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md. Tách khỏi component để test bằng
 * `node --test`; backend kiểm tra lại mọi điều kiện (review/library.py).
 */
import type { Schemas } from "./api/client.ts";

export type PreferredClause = Schemas["PreferredClauseOut"];
export type PreferredStatus = PreferredClause["status"];
type Decision = Pick<Schemas["DecisionOut"], "action" | "decided_by" | "preferred_clause">;
type Brief = Schemas["PreferredClauseBrief"];

export const PREFERRED_STATUS_LABELS: Record<PreferredStatus, string> = {
  cho_duyet: "Chờ trưởng phòng duyệt",
  da_duyet: "Đang dùng",
  tu_choi: "Bị từ chối",
  ngung_dung: "Ngừng dùng",
};

/** Trên thẻ đề xuất: câu đã sửa đang ở đâu trong kho. */
export function libraryNote(clause: Brief): string {
  switch (clause.status) {
    case "cho_duyet":
      return "Đã đề nghị đưa vào kho, chờ trưởng phòng duyệt";
    case "da_duyet":
      return "Đã vào kho điều khoản ưa dùng";
    case "tu_choi":
      return `Trưởng phòng không đưa vào kho${clause.review_note ? `: ${clause.review_note}` : ""}`;
    case "ngung_dung":
      return `Đã vào kho, nay ngừng dùng${clause.retire_note ? `: ${clause.retire_note}` : ""}`;
  }
}

/**
 * Hiện nút "Đề nghị đưa vào kho": chính chuyên viên đã sửa câu (quyết định "Sửa rồi chấp nhận" hiện
 * hành), chưa đề nghị lần nào. `userId`: người đang xem, khi là chuyên viên phụ trách; null: không phải.
 */
export function canPropose(decision: Decision | null | undefined, userId: number | null): boolean {
  return (
    userId !== null &&
    decision?.action === "sua_chap_nhan" &&
    decision.decided_by === userId &&
    !decision.preferred_clause
  );
}

/** Giá trị bộ lọc "Tất cả" trên trang kho. */
export const ALL_STATUSES = "tat_ca";
export type StatusFilter = PreferredStatus | typeof ALL_STATUSES;

/** Bộ lọc trạng thái từ địa chỉ trang (`?status=cho_duyet`); giá trị lạ thì như chưa chọn. */
export function parseStatus(value: string | string[] | undefined): StatusFilter | undefined {
  const text = Array.isArray(value) ? value[0] : value;
  if (text === ALL_STATUSES) return ALL_STATUSES;
  return text !== undefined && Object.hasOwn(PREFERRED_STATUS_LABELS, text) ? (text as PreferredStatus) : undefined;
}

/**
 * Chưa chọn: trưởng phòng xem đề nghị đang chờ trước (việc phải làm), chuyên viên xem điều khoản
 * đang dùng — cái bước đề xuất sửa lấy ra.
 */
export function defaultStatus(isHead: boolean): PreferredStatus {
  return isHead ? "cho_duyet" : "da_duyet";
}

const ORDER: Record<PreferredStatus, number> = { cho_duyet: 0, da_duyet: 1, tu_choi: 2, ngung_dung: 3 };

/** "Tất cả": chờ duyệt lên đầu, rồi đang dùng, rồi phần còn lại; cùng trạng thái giữ thứ tự của API. */
export function sortClauses<T extends Pick<PreferredClause, "status">>(clauses: readonly T[]): T[] {
  return clauses.toSorted((a, b) => ORDER[a.status] - ORDER[b.status]);
}

// --- Quản lý kho (việc 6.5) --------------------------------------------------------------------

/** Độ dài tối đa của ô tìm, như backend (`q` ≤ 200 ký tự). */
export const MAX_QUERY_CHARS = 200;

/** Ô tìm từ địa chỉ trang (`?q=phạt`): bỏ khoảng trắng hai đầu; rỗng thì như không tìm. */
export function parseQuery(value: string | string[] | undefined): string | undefined {
  const text = (Array.isArray(value) ? value[0] : value)?.trim().slice(0, MAX_QUERY_CHARS);
  return text ? text : undefined;
}

/** Địa chỉ trang kho với bộ lọc trạng thái và chữ đang tìm. */
export function libraryHref(status: StatusFilter, query?: string): string {
  const params = new URLSearchParams({ status });
  if (query) params.set("q", query);
  return `/preferred-clauses?${params}`;
}

export type ClauseLink = { label: string; ids: number[] };

/**
 * Điều khoản này nối với điều khoản nào: bản sửa của, đã thay bằng bản sửa, đã gộp vào, những điều
 * khoản đã gộp vào đây. Câu chữ không bao giờ sửa tại chỗ nên lịch sử đi theo những liên kết này.
 */
export function lineage(
  clause: Pick<PreferredClause, "replaces_id" | "replaced_by_id" | "merged_into_id" | "merged_ids">,
): ClauseLink[] {
  const links: ClauseLink[] = [];
  if (clause.replaces_id !== null) links.push({ label: "Bản sửa của", ids: [clause.replaces_id] });
  if (clause.replaced_by_id !== null) links.push({ label: "Đã thay bằng bản sửa", ids: [clause.replaced_by_id] });
  if (clause.merged_into_id !== null) links.push({ label: "Đã gộp vào", ids: [clause.merged_into_id] });
  if (clause.merged_ids.length > 0) links.push({ label: "Gộp từ", ids: clause.merged_ids.toSorted((a, b) => a - b) });
  return links;
}

/** Thẻ điều khoản trên trang kho — để liên kết "#12" nhảy tới. */
export function clauseAnchor(id: number): string {
  return `clause-${id}`;
}

/** "giống 92%" — độ giống nhau theo từ của một cặp gợi ý gộp. */
export function similarityLabel(score: number): string {
  return `giống ${Math.round(score * 100)}%`;
}

type ClauseKind = Schemas["ClauseTypeOut"];

/** Loại điều khoản chọn được khi sửa: những loại checklist có cho loại hợp đồng của điều khoản. */
export function kindOptions(kinds: readonly ClauseKind[], contractType: PreferredClause["contract_type"]): ClauseKind[] {
  return kinds.filter((kind) => kind.contract_types.includes(contractType));
}

const norm = (text: string) => text.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase("vi-VN");

/** Bản sửa có đổi gì không — như backend: tên, câu chữ (bỏ khác biệt khoảng trắng, hoa thường) hay loại. */
export function revisionChanged(
  clause: Pick<PreferredClause, "title" | "body" | "clause_type">,
  draft: { title: string; body: string; clauseType: string },
): boolean {
  return (
    norm(draft.title) !== norm(clause.title) ||
    norm(draft.body) !== norm(clause.body) ||
    draft.clauseType !== clause.clause_type
  );
}
