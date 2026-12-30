import { AlertCircleIcon, ScaleIcon } from "lucide-react";
import Link from "next/link";

import { ContractStatusBadge } from "@/components/contract-status-badge";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { READ_STATUS_LABELS } from "@/lib/api/labels";
import { reviewState, type ContractSummary } from "@/lib/contracts";
import { formatBytes, formatDateTime } from "@/lib/format";

import { OcrConsent } from "./ocr-consent";

/**
 * Bảng hợp đồng. Màn hình hẹp chỉ giữ hai cột chính (hợp đồng, rà soát gần nhất); các cột phụ hiện
 * dần khi đủ chỗ.
 */
export function ContractTable({
  contracts,
  showOwner,
}: {
  contracts: readonly ContractSummary[];
  showOwner: boolean;
}) {
  return (
    <div className="rounded-lg border bg-card">
      <Table>
        <TableCaption className="sr-only">Danh sách hợp đồng, mới cập nhật trước</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>Hợp đồng</TableHead>
            {showOwner ? <TableHead className="hidden lg:table-cell">Người phụ trách</TableHead> : null}
            <TableHead>Rà soát gần nhất</TableHead>
            <TableHead className="hidden sm:table-cell">Quy trình</TableHead>
            <TableHead className="hidden text-right md:table-cell">Cập nhật</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {contracts.map((contract) => (
            <TableRow key={contract.id}>
              <TableCell>
                {/* Giới hạn độ rộng ở khối bên trong: bảng tự giãn ô theo nội dung, bỏ qua max-w của ô */}
                <div className="flex max-w-48 min-w-0 flex-col items-start gap-1 sm:max-w-80">
                  <Link
                    href={`/contracts/${contract.id}`}
                    className="max-w-full truncate rounded-sm font-medium outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                    title={contract.title}
                  >
                    {contract.title}
                  </Link>
                  <span
                    className="max-w-full truncate text-xs text-muted-foreground"
                    title={contract.latest_version.file_name}
                  >
                    {contract.latest_version.file_name} ({formatBytes(contract.latest_version.size_bytes)})
                  </span>
                  {/* Soạn từ mẫu của X (việc 6.4) — đánh dấu ở việc 6.5 */}
                  {contract.draft_template ? (
                    <Badge variant="secondary" title="Phiên bản đầu soạn từ hợp đồng mẫu của X">
                      Dự thảo từ mẫu {contract.draft_template}
                    </Badge>
                  ) : null}
                  <ReadStatus contract={contract} />
                </div>
              </TableCell>
              {showOwner ? (
                <TableCell className="hidden lg:table-cell">{contract.owner_name}</TableCell>
              ) : null}
              {/* Cho xuống dòng ("8 rủi ro, 2 cần xem xét") để bảng không tràn trên điện thoại */}
              <TableCell className="whitespace-normal">
                <LatestReview contract={contract} />
              </TableCell>
              <TableCell className="hidden sm:table-cell">
                <ContractStatusBadge status={contract.status} />
              </TableCell>
              <TableCell className="hidden text-right text-muted-foreground tabular-nums md:table-cell">
                {formatDateTime(contract.updated_at)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

/** Chỉ hiện khi file chưa đọc xong: bản scan chờ đồng ý, đang đọc, đọc lỗi. */
function ReadStatus({ contract }: { contract: ContractSummary }) {
  const version = contract.latest_version;
  switch (version.read_status) {
    case "da_doc":
      return null;
    case "dang_doc":
      return (
        <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
          <Spinner />
          {READ_STATUS_LABELS.dang_doc}
        </span>
      );
    case "can_dong_y_ocr":
      return (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-xs text-muted-foreground">Bản scan, chưa đọc</span>
          <OcrConsent contractId={contract.id} versionNo={version.version_no} notice={version.ocr_notice} />
        </div>
      );
    case "loi_doc":
      return (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="inline-flex items-center gap-1 text-xs text-destructive">
            <AlertCircleIcon className="size-3.5" aria-hidden="true" />
            {version.read_error ?? READ_STATUS_LABELS.loi_doc}
          </span>
          <OcrConsent contractId={contract.id} versionNo={version.version_no} notice={version.ocr_notice} retry />
        </div>
      );
  }
}

function LatestReview({ contract }: { contract: ContractSummary }) {
  const state = reviewState(contract.latest_review);
  if (state.tone === "none") return <span className="text-muted-foreground">{state.label}</span>;
  if (state.tone === "error") return <Badge variant="destructive">{state.label}</Badge>;
  return (
    <div className="flex flex-col gap-0.5">
      <span className="inline-flex items-center gap-1.5 font-medium">
        {state.tone === "running" ? <Spinner /> : null}
        {state.label}
      </span>
      {state.detail ? <span className="text-xs text-muted-foreground">{state.detail}</span> : null}
      {state.warning ? (
        <span className="inline-flex items-center gap-1 text-xs font-medium text-destructive">
          <ScaleIcon className="size-3.5 shrink-0" aria-hidden="true" />
          {state.warning}
        </span>
      ) : null}
    </div>
  );
}
