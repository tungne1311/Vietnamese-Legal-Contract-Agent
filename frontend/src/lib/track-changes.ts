/**
 * Track-changes cho đoạn sửa (việc 3.4): so câu cũ với câu mới theo từng từ (thư viện `diff`).
 * Tách khỏi component để test bằng `node --test`.
 */
import { diffWordsWithSpace } from "diff";

import type { Schemas } from "./api/client.ts";

export type Change = { kind: "same" | "insert" | "delete"; text: string };

type Finding = Schemas["FindingOut"];

/**
 * Các đoạn giữ nguyên / xóa / thêm khi đổi `before` thành `after`. Không có câu cũ (chèn điều khoản
 * mới) thì cả câu mới là phần thêm.
 */
export function trackChanges(before: string | null, after: string): Change[] {
  if (!before?.trim()) return after ? [{ kind: "insert", text: after }] : [];
  const parts: Change[] = diffWordsWithSpace(before, after).map((part) => ({
    kind: part.added ? "insert" : part.removed ? "delete" : "same",
    text: part.value,
  }));
  const grouped = groupChanges(parts);
  // Gần như viết lại cả câu: xóa cả câu cũ, thêm cả câu mới dễ đọc hơn chữ xen kẽ
  const kept = grouped.filter((c) => c.kind === "same").reduce((sum, c) => sum + c.text.trim().length, 0);
  if (kept < 0.25 * Math.max(before.trim().length, after.trim().length)) {
    return [
      { kind: "delete", text: before },
      { kind: "insert", text: after },
    ];
  }
  return grouped;
}

/** Đoạn giữ nguyên quá ngắn để đáng tách riêng: chỉ khoảng trắng / dấu câu, hoặc 1–2 từ ngắn. */
function isMinor(text: string): boolean {
  const words = text.trim().split(/\s+/).filter(Boolean);
  return words.length <= 2 && text.length <= 15;
}

/**
 * So theo từng từ cho ra xóa / thêm xen kẽ từng chữ khi câu bị viết lại nhiều ("~~cam~~ chỉ ~~kết~~
 * xử…"). Gộp lại: đoạn giữ nguyên ngắn kẹp giữa hai chỗ sửa thành một phần của chỗ sửa; mỗi cụm sửa
 * hiện toàn bộ phần xóa rồi toàn bộ phần thêm ("~~cam kết sử dụng~~ chỉ xử lý").
 */
function groupChanges(parts: readonly Change[]): Change[] {
  const ops: { kind: Change["kind"] | "both"; text: string }[] = parts.map((part) => ({ ...part }));
  for (let i = 1; i < ops.length - 1; i++) {
    const op = ops[i];
    const prev = ops[i - 1];
    const next = ops[i + 1];
    if (op && prev && next && op.kind === "same" && prev.kind !== "same" && next.kind !== "same" && isMinor(op.text)) {
      op.kind = "both";
    }
  }
  const out: Change[] = [];
  let removed = "";
  let added = "";
  const flush = () => {
    if (removed) out.push({ kind: "delete", text: removed });
    if (added) out.push({ kind: "insert", text: added });
    removed = "";
    added = "";
  };
  for (const op of ops) {
    if (op.kind === "same") {
      flush();
      out.push({ kind: "same", text: op.text });
      continue;
    }
    if (op.kind !== "insert") removed += op.text;
    if (op.kind !== "delete") added += op.text;
  }
  flush();
  return out;
}

/** Câu gốc trong hợp đồng mà đoạn sửa thay thế; null nếu là chèn mới. */
export function originalText(finding: Finding): string | null {
  if (finding.proposal) return finding.proposal.kind === "thay" ? finding.proposal.before : null;
  return finding.quote;
}

/**
 * Câu sẽ vào hợp đồng theo quyết định hiện hành: sửa → câu luật sư sửa; chấp nhận → đoạn sửa đề xuất;
 * từ chối / chưa quyết định → null (giữ nguyên hợp đồng).
 */
export function decidedText(finding: Finding): string | null {
  const decision = finding.decision;
  if (!decision) return null;
  if (decision.action === "sua_chap_nhan") return decision.edited_text;
  if (decision.action === "chap_nhan") return finding.proposal?.after ?? null;
  return null;
}

/** Nội dung có sẵn khi bấm "Sửa": câu đã sửa trước đó → đoạn sửa đề xuất → câu gốc. */
export function draftText(finding: Finding): string {
  return (
    (finding.decision?.action === "sua_chap_nhan" ? finding.decision.edited_text : null) ??
    finding.proposal?.after ??
    finding.quote ??
    ""
  );
}
