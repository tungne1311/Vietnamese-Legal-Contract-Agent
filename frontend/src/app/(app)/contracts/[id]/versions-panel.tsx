import { ChevronDownIcon, DownloadIcon, FileDiffIcon } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { Schemas } from "@/lib/api/client";
import { READ_STATUS_LABELS } from "@/lib/api/labels";
import { formatBytes, formatDateTime } from "@/lib/format";
import { compareHref } from "@/lib/versions";

type Version = Schemas["VersionDetail"];

const linkClass =
  "inline-flex items-center gap-1 rounded-sm text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50";

/**
 * Các phiên bản của hợp đồng (việc 5.1): bản tải lên, dự thảo soạn từ mẫu (việc 6.4), bản sửa, bản
 * đã duyệt — tải file, so với bản trước. Bản đang rà soát (bản tải lên mới nhất) có thêm dòng "So với phiên bản N" ngay đầu.
 */
export function VersionsPanel({
  contractId,
  versions,
  reviewedNo,
}: {
  contractId: number;
  versions: readonly Version[];
  /** Phiên bản đang hiện trên màn rà soát. */
  reviewedNo: number;
}) {
  const newest = versions.toSorted((a, b) => b.version_no - a.version_no);
  const reviewed = versions.find((version) => version.version_no === reviewedNo);
  const parent = reviewed?.parent_version_no ?? null;
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      {reviewed && parent !== null && reviewed.read_status === "da_doc" ? (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span>
            Phiên bản {reviewed.version_no} là bản sửa tiếp từ phiên bản {parent}.
          </span>
          <Link href={compareHref(contractId, reviewed.version_no)} className={linkClass}>
            <FileDiffIcon className="size-4" aria-hidden="true" />
            Xem khác gì phiên bản {parent}
          </Link>
        </p>
      ) : null}
      {versions.length > 1 ? (
        <Collapsible>
          <CollapsibleTrigger className="group flex w-fit items-center gap-1 rounded-sm text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
            <ChevronDownIcon
              className="size-4 shrink-0 transition-transform group-data-[panel-open]:rotate-180"
              aria-hidden="true"
            />
            Các phiên bản ({versions.length})
          </CollapsibleTrigger>
          <CollapsibleContent>
            <ol className="mt-2 flex flex-col gap-2 border-l pl-3">
              {newest.map((version) => (
                <VersionRow
                  key={version.version_no}
                  contractId={contractId}
                  version={version}
                  current={version.version_no === reviewedNo}
                />
              ))}
            </ol>
          </CollapsibleContent>
        </Collapsible>
      ) : null}
    </div>
  );
}

function VersionRow({ contractId, version, current }: { contractId: number; version: Version; current: boolean }) {
  const origin =
    version.origin === "ap_dung"
      ? `Bản đã duyệt, sinh từ phiên bản ${version.parent_version_no ?? "trước"}`
      : version.origin === "du_thao"
        ? `Dự thảo soạn từ mẫu ${version.draft?.template ?? "của X"}`
        : version.parent_version_no !== null
          ? `Bản sửa tiếp từ phiên bản ${version.parent_version_no}`
          : "Bản tải lên đầu tiên";
  const canCompare = version.version_no > 1 && version.read_status === "da_doc";
  return (
    <li className="flex flex-col gap-0.5">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="font-medium">Phiên bản {version.version_no}</span>
        {current ? <Badge variant="secondary">Đang xem</Badge> : null}
        {version.read_status !== "da_doc" ? <Badge variant="outline">{READ_STATUS_LABELS[version.read_status]}</Badge> : null}
        <span className="text-muted-foreground">
          {origin} · {formatDateTime(version.created_at)}
        </span>
      </p>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 truncate text-muted-foreground">{version.file_name}</span>
        <a
          href={`/api/contracts/${contractId}/versions/${version.version_no}/file`}
          download
          className={linkClass}
        >
          <DownloadIcon className="size-4" aria-hidden="true" />
          Tải file
          <span className="sr-only">
            {" "}
            phiên bản {version.version_no}, {formatBytes(version.size_bytes)}
          </span>
        </a>
        {canCompare ? (
          <Link href={compareHref(contractId, version.version_no)} className={linkClass}>
            <FileDiffIcon className="size-4" aria-hidden="true" />
            So với bản trước
            <span className="sr-only"> (phiên bản {version.version_no})</span>
          </Link>
        ) : null}
      </p>
    </li>
  );
}
