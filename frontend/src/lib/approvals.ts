/**
 * Trình / duyệt / trả lại (việc 4.1) — docs/approvals.md. Tách khỏi component để test bằng
 * `node --test`; backend kiểm tra lại mọi điều kiện (review/approvals.py).
 */
import type { Schemas } from "./api/client.ts";

export type ContractStatus = Schemas["ContractDetail"]["status"];
export type Approval = Schemas["ApprovalOut"];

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
