/**
 * Trình / duyệt / trả lại (việc 4.1) — docs/approvals.md. Tách khỏi component để test bằng
 * `node --test`; backend kiểm tra lại mọi điều kiện (review/approvals.py).
 */
import type { Schemas } from "./api/client.ts";

export type ContractStatus = Schemas["ContractDetail"]["status"];
export type Approval = Schemas["ApprovalOut"];
type Version = Pick<Schemas["VersionDetail"], "version_no" | "origin" | "parent_version_no">;
type AppliedChange = Schemas["ChangeResult"];

/** Còn quyết định / rà soát lại được: chưa trình, hoặc trưởng phòng đã trả lại. */
export function isEditable(status: ContractStatus): boolean {
  return status === "dang_ra_soat" || status === "tra_lai";
}

/** Vì sao chưa trình được; null = trình được. */
export function submitBlocker({
  running,
  findings,
}: {
  running: boolean;
  /** Đề xuất của lần rà soát xong gần nhất; null = chưa rà soát xong lần nào. */
  findings: readonly Pick<Schemas["FindingOut"], "decision">[] | null;
}): string | null {
  if (running) return "Đang rà soát — chờ xong rồi trình.";
  if (findings === null) return "Chưa rà soát hợp đồng.";
  const undecided = findings.filter((finding) => !finding.decision).length;
  return undecided > 0 ? `Còn ${undecided} đề xuất chưa quyết định.` : null;
}

const ACTION_FOR: Partial<Record<ContractStatus, Approval["action"]>> = {
  da_trinh: "trinh",
  da_duyet: "duyet",
  tra_lai: "tra_lai",
};

/** Lần trình / duyệt / trả lại đã đưa hợp đồng về trạng thái hiện tại (ai, lúc nào, nhận xét). */
export function currentApproval(status: ContractStatus, history: readonly Approval[]): Approval | null {
  const last = history.at(-1);
  return last && last.action === ACTION_FOR[status] ? last : null;
}

/** Hàng chờ của trưởng phòng: trình sớm nhất lên trước (chờ lâu nhất được xem trước). */
export function queueOrder<T extends Pick<Schemas["ContractSummary"], "id" | "last_approval">>(
  contracts: readonly T[],
): T[] {
  const submittedAt = (contract: T) =>
    contract.last_approval ? Date.parse(contract.last_approval.created_at) : Number.MAX_SAFE_INTEGER;
  return contracts.toSorted((a, b) => submittedAt(a) - submittedAt(b) || a.id - b.id);
}

const DECISION_PARTS = [
  ["chap_nhan", "chấp nhận"],
  ["sua_chap_nhan", "sửa rồi chấp nhận"],
  ["tu_choi", "từ chối"],
] as const;

/** "chấp nhận 5, sửa rồi chấp nhận 1, từ chối 2" — bỏ loại không có đề xuất nào; "" nếu chưa có. */
export function decisionSummary(counts: Readonly<Record<string, number | undefined>>): string {
  return DECISION_PARTS.filter(([key]) => (counts[key] ?? 0) > 0)
    .map(([key, label]) => `${label} ${counts[key]}`)
    .join(", ");
}

/**
 * Bản được rà soát (bản mới nhất không phải bản đã duyệt: bản tải lên, hoặc dự thảo soạn từ mẫu —
 * việc 6.4) và bản đã duyệt sinh từ nó khi trưởng phòng duyệt (việc 4.3). Bản đã duyệt không rà
 * soát: màn rà soát vẫn hiện bản được trình cùng các quyết định.
 */
export function splitVersions<T extends Version>(versions: readonly T[]): { reviewed: T | null; approved: T | null } {
  const newest = versions.toSorted((a, b) => b.version_no - a.version_no);
  const reviewed = newest.find((version) => version.origin !== "ap_dung") ?? newest[0] ?? null;
  const approved =
    reviewed === null
      ? null
      : (newest.find((version) => version.origin === "ap_dung" && version.parent_version_no === reviewed.version_no) ??
        null);
  return { reviewed, approved };
}

/** "Gồm 3 thay đổi đã chấp nhận: sửa 2 chỗ, chèn 1 điều khoản (Điều 7)." */
export function appliedSummary(changes: readonly AppliedChange[]): string {
  const applied = changes.filter((change) => change.applied);
  if (applied.length === 0) return "Không có thay đổi nào đưa vào văn bản — nội dung giữ nguyên bản đã trình.";
  const replaced = applied.filter((change) => change.kind === "thay").length;
  const inserted = applied.filter((change) => change.kind === "chen");
  const parts = [
    replaced > 0 ? `sửa ${replaced} chỗ` : null,
    inserted.length > 0
      ? `chèn ${inserted.length} điều khoản (${inserted.map((change) => `Điều ${change.article}`).join(", ")})`
      : null,
  ].filter(Boolean);
  return `Gồm ${applied.length} thay đổi đã chấp nhận: ${parts.join(", ")}.`;
}
