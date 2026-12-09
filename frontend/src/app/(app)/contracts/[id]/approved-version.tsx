import { DownloadIcon, FileCheck2Icon } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import { appliedSummary } from "@/lib/approvals";
import { formatBytes } from "@/lib/format";
import { articleLabel } from "@/lib/review";

type Change = Schemas["ChangeResult"];

/**
 * Bản đã duyệt (việc 4.3): phiên bản sinh khi trưởng phòng duyệt, chỉ gồm các thay đổi đã chấp nhận.
 * Tải về dạng file Word; thay đổi nào không đưa vào văn bản tự động được thì liệt kê để sửa tay.
 */
export function ApprovedVersion({
  contractId,
  version,
  findings,
}: {
  contractId: number;
  version: Schemas["VersionDetail"];
  /** Đề xuất của lần rà soát được trình — để gọi tên các thay đổi chưa áp dụng. */
  findings: readonly Schemas["FindingOut"][];
}) {
  const changes = version.applied_changes ?? [];
  const skipped = changes.filter((change) => !change.applied);
  const byId = new Map(findings.map((finding) => [finding.id, finding]));
  return (
    <section aria-labelledby="approved-version-title" className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-2">
          <FileCheck2Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id="approved-version-title" className="font-medium">
              Bản đã duyệt — phiên bản {version.version_no}
            </h2>
            <p className="text-sm text-pretty text-muted-foreground">{appliedSummary(changes)}</p>
          </div>
        </div>
        <a
          href={`/api/contracts/${contractId}/versions/${version.version_no}/file`}
          download
          className={buttonVariants({ size: "sm" })}
        >
          <DownloadIcon aria-hidden="true" />
          Tải file Word
          <span className="sr-only">
            {" "}
            {version.file_name}, {formatBytes(version.size_bytes)}
          </span>
        </a>
      </div>
      {skipped.length > 0 ? (
        <div className="flex flex-col gap-1 text-sm">
          <p className="font-medium">Chưa đưa vào văn bản ({skipped.length}) — sửa tay trong file Word:</p>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-pretty">
            {skipped.map((change) => (
              <li key={change.finding_id}>
                <span className="font-medium">{changeLabel(change, byId.get(change.finding_id))}</span>
                {change.note ? <span className="text-muted-foreground">: {stripManual(change.note)}</span> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">
        File là bản sạch đã áp dụng thay đổi (không có track-changes của Word); xem từng chỗ sửa ở danh sách đề xuất bên
        dưới.
      </p>
    </section>
  );
}

/** "Phạt vi phạm (MB-06) · Điều 9" */
function changeLabel(change: Change, finding: Schemas["FindingOut"] | undefined): string {
  const name = finding?.clause_type_label ? `${finding.clause_type_label} (${change.item})` : change.item;
  const where =
    change.kind === "chen"
      ? "điều khoản chèn thêm"
      : change.article === null
        ? "thông tin các bên"
        : articleLabel(change.article);
  return `${name} · ${where}`;
}

/** Lý do từ máy chủ kết thúc bằng "— sửa tay trong file Word": đã nói ở dòng tiêu đề. */
function stripManual(note: string): string {
  return note.replace(/\s*—\s*sửa tay trong file Word$/, "");
}
