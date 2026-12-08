import { Badge } from "@/components/ui/badge";
import { CONTRACT_STATUS_LABELS } from "@/lib/api/labels";
import type { ContractStatus } from "@/lib/approvals";

const VARIANTS: Record<ContractStatus, "secondary" | "outline" | "default" | "destructive"> = {
  dang_ra_soat: "secondary",
  da_trinh: "outline",
  da_duyet: "default",
  tra_lai: "destructive",
};

/** Trạng thái trình duyệt của hợp đồng: Chưa trình / Đã trình / Đã duyệt / Trả lại. */
export function ContractStatusBadge({ status }: { status: ContractStatus }) {
  return <Badge variant={VARIANTS[status]}>{CONTRACT_STATUS_LABELS[status]}</Badge>;
}
