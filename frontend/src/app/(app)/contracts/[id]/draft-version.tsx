import { DownloadIcon, FilePenLineIcon } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import { draftSummary, selfCheckSummary } from "@/lib/drafts";
import { formatBytes } from "@/lib/format";

/**
 * Dự thảo soạn từ mẫu của X (việc 6.4): mẫu nào, đã điền gì, còn bao nhiêu ô [●], kết quả tự rà soát
 * không dùng AI. Tải file Word để điền nốt; rà soát đầy đủ bằng nút "Rà soát" như mọi hợp đồng.
 */
export function DraftVersion({ contractId, version }: { contractId: number; version: Schemas["VersionDetail"] }) {
  const info = version.draft;
  if (!info) return null;
  return (
    <section aria-labelledby="draft-version-title" className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-2">
          <FilePenLineIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id="draft-version-title" className="font-medium">
              Dự thảo soạn từ mẫu {info.template} của X — phiên bản {version.version_no}
            </h2>
            <p className="text-sm text-pretty text-muted-foreground">{draftSummary(info)}</p>
            <p className="text-sm text-pretty text-muted-foreground">{selfCheckSummary(info.self_check)}</p>
          </div>
        </div>
        <a
          href={`/api/contracts/${contractId}/versions/${version.version_no}/file`}
          download
          className={buttonVariants({ size: "sm", variant: "outline" })}
        >
          <DownloadIcon aria-hidden="true" />
          Tải file Word
          <span className="sr-only">
            {" "}
            {version.file_name}, {formatBytes(version.size_bytes)}
          </span>
        </a>
      </div>
      {info.blanks_after > 0 ? (
        <p className="text-sm text-pretty">
          Các ô [●] (số hợp đồng, giấy ủy quyền, chi tiết phụ lục, thông tin chưa có…) cần điền trước khi gửi đối tác:
          sửa trong file Word rồi tải lên thành phiên bản mới, hoặc điền ngay khi rà soát.
        </p>
      ) : null}
    </section>
  );
}
