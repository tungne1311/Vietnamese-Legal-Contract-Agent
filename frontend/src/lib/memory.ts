/**
 * Trang "Bộ nhớ tổ chức" (việc 6.5) — docs/frontend.md. Tách khỏi component để test bằng `node --test`.
 */
import type { Schemas } from "./api/client.ts";

type Clause = Pick<Schemas["PreferredClauseOut"], "status" | "contract_type" | "contract_type_label">;
type Form = Pick<Schemas["DraftFormOut"], "fields" | "blanks">;

export type LibraryCounts = {
  waiting: number; // chờ trưởng phòng duyệt
  inUse: number; // đang dùng — bước đề xuất sửa lấy ra
  retired: number; // ngừng dùng (kể cả đã được sửa / gộp)
  rejected: number;
  byType: { contractType: string; label: string; count: number }[]; // đang dùng, theo loại hợp đồng
};

/** Đếm kho theo trạng thái; điều khoản đang dùng theo loại hợp đồng, nhiều trước. */
export function libraryCounts(clauses: readonly Clause[]): LibraryCounts {
  const byType = new Map<string, { contractType: string; label: string; count: number }>();
  const counts = { waiting: 0, inUse: 0, retired: 0, rejected: 0 };
  for (const clause of clauses) {
    if (clause.status === "cho_duyet") counts.waiting += 1;
    else if (clause.status === "tu_choi") counts.rejected += 1;
    else if (clause.status === "ngung_dung") counts.retired += 1;
    else {
      counts.inUse += 1;
      const entry = byType.get(clause.contract_type) ?? {
        contractType: clause.contract_type,
        label: clause.contract_type_label,
        count: 0,
      };
      entry.count += 1;
      byType.set(clause.contract_type, entry);
    }
  }
  return { ...counts, byType: [...byType.values()].toSorted((a, b) => b.count - a.count) };
}

/** "17 thông tin (3 bắt buộc) · 39 ô trống [●] trong mẫu" */
export function formSummary(form: Form): string {
  const required = form.fields.filter((field) => field.required).length;
  return `${form.fields.length} thông tin (${required} bắt buộc) · ${form.blanks} ô trống [●] trong mẫu`;
}
