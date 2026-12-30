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
