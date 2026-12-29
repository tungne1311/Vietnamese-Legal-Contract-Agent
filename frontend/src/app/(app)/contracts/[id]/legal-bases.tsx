"use client";

import { ChevronDownIcon, LocateFixedIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { BASIS_STATUS_LABELS } from "@/lib/api/labels";
import { countLegalBases, sortLegalBases, type LegalBasis } from "@/lib/review";

const ATTENTION: ReadonlySet<LegalBasis["status"]> = new Set(["het_hieu_luc", "sai_so_hieu"]);

/**
 * Các văn bản pháp luật viện dẫn ở phần "Căn cứ" và tình trạng hiệu lực (việc 5.4) — kể cả khi không
 * có rủi ro, để chuyên viên biết phần này đã được kiểm những gì. Văn bản hết hiệu lực / sai số hiệu đã
 * thành đề xuất CC-01 riêng; đây chỉ là danh sách đầy đủ, thu gọn sẵn ở đầu cột đề xuất.
 */
export function LegalBases({ bases, onLocate }: { bases: readonly LegalBasis[]; onLocate: () => void }) {
  if (bases.length === 0) return null;
  const counts = countLegalBases(bases)
    .map(([status, count]) => `${count} ${BASIS_STATUS_LABELS[status].toLowerCase()}`)
    .join(" · ");
  return (
    <section aria-label="Văn bản ở phần căn cứ" className="rounded-xl border bg-card p-4 text-sm">
      <Collapsible>
        <CollapsibleTrigger className="group flex w-full items-start gap-2 rounded-sm text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
          <ChevronDownIcon
            className="mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform group-data-[panel-open]:rotate-180"
            aria-hidden="true"
          />
          <span className="flex flex-col gap-0.5">
            <span className="font-medium">Phần căn cứ: {bases.length} văn bản pháp luật</span>
            <span className="text-muted-foreground">{counts}</span>
          </span>
        </CollapsibleTrigger>
        <CollapsibleContent>
          <ul className="mt-3 flex flex-col gap-3 border-l pl-3">
            {sortLegalBases(bases).map((basis, index) => (
              <li key={`${basis.text}-${index}`} className="flex flex-col items-start gap-1">
                <Badge variant={ATTENTION.has(basis.status) ? "destructive" : "outline"}>
                  {BASIS_STATUS_LABELS[basis.status]}
                </Badge>
                <span className="font-serif">{basis.text}</span>
                {basis.status === "sai_so_hieu" && basis.label ? (
                  <span className="text-muted-foreground">Số hiệu này là của {basis.label}.</span>
                ) : null}
                {basis.replaced_by ? (
                  <span className="text-muted-foreground">Đang áp dụng: {basis.replaced_by}.</span>
                ) : null}
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-col items-start gap-2">
            <p className="text-xs text-muted-foreground text-pretty">
              Tình trạng hiệu lực tra trên vbpl.vn, đối chiếu với điều khoản hiệu lực thi hành của văn bản thay thế. Văn
              bản “chưa có trong danh mục” thì chưa kiểm được — nên tự tra.
            </p>
            <Button variant="outline" size="sm" onClick={onLocate}>
              <LocateFixedIcon data-icon="inline-start" />
              Xem phần căn cứ
            </Button>
          </div>
        </CollapsibleContent>
      </Collapsible>
    </section>
  );
}
