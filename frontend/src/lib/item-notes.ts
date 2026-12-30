/**
 * Ghi chú áp dụng của checklist (việc 6.2) — docs/item-notes.md. Tách khỏi component để test bằng
 * `node --test`; backend kiểm tra lại mọi điều kiện (review/item_notes.py).
 */
import type { Schemas } from "./api/client.ts";

export type ItemFeedback = Schemas["ItemFeedbackOut"];
export type ItemNote = Schemas["ItemNoteOut"];
type Rate = Schemas["RateOut"];

export const FILTER_LABELS = {
  tu_choi: "Có từ chối",
  co_ghi_chu: "Có ghi chú",
  tat_ca: "Tất cả item",
} as const;
export type Filter = keyof typeof FILTER_LABELS;

/** Chưa chọn: các item luật sư đã từ chối đề xuất — chỗ cần đọc lý do. */
export const DEFAULT_FILTER: Filter = "tu_choi";

/** Bộ lọc từ địa chỉ trang (`?filter=co_ghi_chu`); giá trị lạ thì như chưa chọn. */
export function parseFilter(value: string | string[] | undefined): Filter {
  const text = Array.isArray(value) ? value[0] : value;
  return text !== undefined && Object.hasOwn(FILTER_LABELS, text) ? (text as Filter) : DEFAULT_FILTER;
}

type Shown = Pick<ItemFeedback, "tu_choi" | "findings" | "note">;

export function matchesFilter(item: Shown, filter: Filter): boolean {
  switch (filter) {
    case "tu_choi":
      return item.tu_choi > 0;
    case "co_ghi_chu":
      return item.note !== null;
    case "tat_ca":
      return true;
  }
}

/** Bị từ chối nhiều lên đầu, rồi nhiều đề xuất; bằng nhau thì giữ thứ tự checklist của API. */
export function sortFeedback<T extends Shown>(items: readonly T[]): T[] {
  return items.toSorted((a, b) => b.tu_choi - a.tu_choi || b.findings - a.findings);
}

/** "40% (2/5)"; chưa có quyết định nào thì null. */
export function formatRate(rate: Rate): string | null {
  if (rate.rate === null || rate.decided === 0) return null;
  const percent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 0 }).format(rate.rate);
  return `${percent} (${rate.accepted}/${rate.decided})`;
}

type Counted = Pick<ItemFeedback, "findings" | "chap_nhan" | "sua_chap_nhan" | "tu_choi" | "undecided">;

/** "5 đề xuất · 2 chấp nhận · 1 sửa rồi chấp nhận · 2 từ chối" — bỏ phần bằng 0 (trừ số đề xuất). */
export function countsLine(item: Counted): string {
  const parts = [`${item.findings} đề xuất`];
  if (item.chap_nhan) parts.push(`${item.chap_nhan} chấp nhận`);
  if (item.sua_chap_nhan) parts.push(`${item.sua_chap_nhan} sửa rồi chấp nhận`);
  if (item.tu_choi) parts.push(`${item.tu_choi} từ chối`);
  if (item.undecided) parts.push(`${item.undecided} chưa quyết định`);
  return parts.join(" · ");
}

/** Các bản đã thôi dùng của từng item, mới trước (API trả mới trước). */
export function pastNotes(notes: readonly ItemNote[]): Map<string, ItemNote[]> {
  const byItem = new Map<string, ItemNote[]>();
  for (const note of notes) {
    if (note.active) continue;
    const list = byItem.get(note.item) ?? [];
    list.push(note);
    byItem.set(note.item, list);
  }
  return byItem;
}
