import { CheckCircle2Icon, ChevronDownIcon, SendIcon, Undo2Icon } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { APPROVAL_ACTION_LABELS } from "@/lib/api/labels";
import { currentApproval, type Approval, type ContractStatus } from "@/lib/approvals";
import { formatDateTime } from "@/lib/format";

/**
 * Hợp đồng đang ở bước nào của quy trình trình – duyệt (việc 4.1): ai trình / duyệt / trả lại, lúc
 * nào, kèm nhận xét; bên dưới là toàn bộ lịch sử. Chưa trình lần nào thì không hiện gì.
 */
export function ApprovalStatus({
  status,
  history,
  isOwner,
  canApprove,
}: {
  status: ContractStatus;
  history: readonly Approval[];
  isOwner: boolean;
  /** Trưởng phòng đang xem hợp đồng chờ duyệt: nút Duyệt / Trả lại nằm ngay dưới. */
  canApprove: boolean;
}) {
  const current = currentApproval(status, history);
  if (status === "dang_ra_soat" && history.length === 0) return null;

  return (
    <div className="flex flex-col gap-2">
      {status === "da_trinh" ? (
        <Alert role="status">
          <SendIcon />
          <AlertTitle>{current ? `${current.actor_name} đã trình trưởng phòng lúc ${formatDateTime(current.created_at)}` : "Đã trình trưởng phòng"}</AlertTitle>
          <AlertDescription className="text-pretty [&_p:not(:last-child)]:mb-1">
            <p>
              {canApprove
                ? "Xem các quyết định của chuyên viên bên dưới (lọc riêng phần đã sửa, từ chối) rồi duyệt hoặc trả lại kèm nhận xét."
                : `Đang chờ trưởng phòng duyệt hoặc trả lại${isOwner ? "; quyết định với từng đề xuất tạm khóa" : ""}.`}
            </p>
            <Comment approval={current} label="Ghi chú khi trình" />
          </AlertDescription>
        </Alert>
      ) : status === "tra_lai" ? (
        <Alert role="status" className="border-warning/60 bg-warning/10 *:[svg]:text-warning-foreground">
          <Undo2Icon />
          <AlertTitle>{current ? `${current.actor_name} trả lại lúc ${formatDateTime(current.created_at)}` : "Trưởng phòng đã trả lại"}</AlertTitle>
          <AlertDescription className="text-pretty [&_p:not(:last-child)]:mb-1">
            <Comment approval={current} label="Nhận xét" />
            {isOwner ? <p>Sửa quyết định (hoặc rà soát lại) theo nhận xét rồi trình lại.</p> : null}
          </AlertDescription>
        </Alert>
      ) : status === "da_duyet" ? (
        <Alert role="status">
          <CheckCircle2Icon />
          <AlertTitle>{current ? `${current.actor_name} đã duyệt lúc ${formatDateTime(current.created_at)}` : "Đã duyệt"}</AlertTitle>
          <AlertDescription className="text-pretty [&_p:not(:last-child)]:mb-1">
            <p>Hợp đồng đã chốt; quyết định với từng đề xuất không đổi được nữa.</p>
            <Comment approval={current} label="Nhận xét" />
          </AlertDescription>
        </Alert>
      ) : null}
      {history.length > 0 ? <ApprovalHistory history={history} /> : null}
    </div>
  );
}

function Comment({ approval, label }: { approval: Approval | null; label: string }) {
  if (!approval?.comment) return null;
  return (
    <p className="whitespace-pre-line text-foreground">
      <span className="font-medium">{label}:</span> {approval.comment}
    </p>
  );
}

function ApprovalHistory({ history }: { history: readonly Approval[] }) {
  return (
    <Collapsible>
      <CollapsibleTrigger className="group flex w-fit items-center gap-1 rounded-sm text-sm text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
        <ChevronDownIcon className="size-4 shrink-0 transition-transform group-data-[panel-open]:rotate-180" aria-hidden="true" />
        Lịch sử trình duyệt ({history.length})
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ol className="mt-2 flex flex-col gap-2 border-l pl-3 text-sm">
          {history.map((approval) => (
            <li key={approval.id}>
              <span className="text-muted-foreground tabular-nums">{formatDateTime(approval.created_at)}</span>{" "}
              · {approval.actor_name} {APPROVAL_ACTION_LABELS[approval.action]}
              {approval.version_no > 1 ? <span className="text-muted-foreground"> (phiên bản {approval.version_no})</span> : null}
              {approval.comment ? (
                <p className="mt-0.5 whitespace-pre-line text-muted-foreground">{approval.comment}</p>
              ) : null}
            </li>
          ))}
        </ol>
      </CollapsibleContent>
    </Collapsible>
  );
}
