import { ChevronRightIcon, ScaleIcon } from "lucide-react";
import Link from "next/link";

import { decisionSummary, queueOrder } from "@/lib/approvals";
import { countsLabel, illegalRejectedText, type ContractSummary } from "@/lib/contracts";
import { formatDateTime } from "@/lib/format";

/**
 * Hàng chờ của trưởng phòng (việc 4.2): hợp đồng đã trình, trình sớm nhất lên trước. Mỗi dòng: ai
 * trình, lúc nào, kết quả rà soát, chuyên viên đã quyết định ra sao, ghi chú khi trình.
 */
export function ApprovalQueue({ contracts }: { contracts: readonly ContractSummary[] }) {
  const queue = queueOrder(contracts);
  return (
    <section aria-labelledby="queue-title" className="flex flex-col gap-3">
      <h2 id="queue-title" className="text-lg font-semibold">
        Chờ duyệt <span className="font-normal text-muted-foreground tabular-nums">({queue.length})</span>
      </h2>
      {queue.length === 0 ? (
        <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
          Không có hợp đồng nào chờ duyệt.
        </p>
      ) : (
        <ul className="flex flex-col divide-y overflow-hidden rounded-xl border bg-card">
          {queue.map((contract) => (
            <QueueItem key={contract.id} contract={contract} />
          ))}
        </ul>
      )}
    </section>
  );
}

function QueueItem({ contract }: { contract: ContractSummary }) {
  const submitted = contract.last_approval;
  const review = contract.latest_review;
  const decisions = review ? decisionSummary(review.decision_counts) : "";
  // Cảnh báo trái luật bị từ chối (việc 5.3): trưởng phòng thấy ngay từ hàng chờ
  const warning = review ? illegalRejectedText(review.illegal_rejected) : null;
  return (
    <li className="relative flex items-center gap-3 p-4 has-[a:focus-visible]:bg-muted/50 hover:bg-muted/50">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        {/* Cả dòng bấm được: link phủ lên dòng (after:absolute) */}
        <Link
          href={`/contracts/${contract.id}`}
          className="font-medium text-balance outline-none after:absolute after:inset-0 after:rounded-[inherit] hover:underline focus-visible:underline"
        >
          {contract.title}
        </Link>
        <p className="text-sm text-muted-foreground">
          {submitted ? `${submitted.actor_name} trình lúc ${formatDateTime(submitted.created_at)}` : contract.owner_name}
          {review ? ` · ${countsLabel(review)}` : ""}
        </p>
        {decisions ? <p className="text-sm">Quyết định: {decisions}</p> : null}
        {warning ? (
          <p className="inline-flex items-center gap-1.5 text-sm font-medium text-destructive">
            <ScaleIcon className="size-4 shrink-0" aria-hidden="true" />
            {warning}
          </p>
        ) : null}
        {submitted?.comment ? (
          <p className="line-clamp-2 text-sm whitespace-pre-line text-muted-foreground">
            Ghi chú: {submitted.comment}
          </p>
        ) : null}
      </div>
      <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
    </li>
  );
}
