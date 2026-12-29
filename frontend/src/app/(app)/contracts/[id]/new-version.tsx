"use client";

import { FilePlusIcon } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

import { UploadContract } from "../upload-contract";

/**
 * Nút "Tải phiên bản mới" (việc 5.1): mở ô tải bản sửa của hợp đồng — vd bản đối tác gửi lại. Tải
 * xong thì sang trang so sánh với bản trước; bản mới thành bản được rà soát.
 */
export function NewVersion({ contractId, reopens }: { contractId: number; reopens: boolean }) {
  return (
    <Collapsible className="flex flex-col gap-3">
      {/* cn(): gộp lớp trùng (border-transparent của nút với border-border của kiểu outline) */}
      <CollapsibleTrigger className={cn(buttonVariants({ variant: "outline" }), "w-fit")}>
        <FilePlusIcon aria-hidden="true" />
        Tải phiên bản mới
      </CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col gap-2">
        {reopens ? (
          <p className="text-sm text-pretty text-muted-foreground">
            Hợp đồng đã được duyệt. Tải bản mới sẽ mở lại vòng rà soát: rà soát bản mới, quyết định rồi trình lại; bản đã
            duyệt vẫn giữ trong danh sách phiên bản.
          </p>
        ) : null}
        <UploadContract contractId={contractId} />
      </CollapsibleContent>
    </Collapsible>
  );
}
