"use client";

import { ChevronDownIcon, LocateFixedIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { Schemas } from "@/lib/api/client";
import { DECISION_LABELS, PROPOSAL_KIND_LABELS, SEVERITY_LABELS } from "@/lib/api/labels";
import { articleLabel, type Finding } from "@/lib/review";
import { cn } from "@/lib/utils";

const SEVERITY_STYLE: Record<NonNullable<Finding["severity"]>, string> = {
  cao: "bg-destructive/10 text-destructive",
  trung_binh: "bg-warning/20 text-warning-foreground",
  thap: "bg-muted text-muted-foreground",
};

export function FindingCard({
  finding,
  selected,
  onLocate,
}: {
  finding: Finding;
  selected: boolean;
  onLocate: () => void;
}) {
  const title = finding.clause_type_label ?? finding.item;
  return (
    <article
      aria-labelledby={`finding-${finding.id}-title`}
      className={cn(
        "flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm transition-shadow",
        selected && "ring-2 ring-ring",
      )}
    >
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {finding.severity ? (
          <Badge className={SEVERITY_STYLE[finding.severity]}>Mức {SEVERITY_LABELS[finding.severity].toLowerCase()}</Badge>
        ) : null}
        <h3 id={`finding-${finding.id}-title`} className="font-semibold">
          {title}
        </h3>
        <span className="text-xs text-muted-foreground">{finding.item}</span>
        {finding.decision ? (
          <Badge variant="outline" className="ml-auto">
            {DECISION_LABELS[finding.decision.action]}
          </Badge>
        ) : null}
      </header>

      <p>{finding.explanation}</p>

      {finding.quote ? (
        <blockquote className="border-l-2 pl-3 font-serif text-muted-foreground">“{finding.quote}”</blockquote>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        {finding.article ? (
          <Button variant="outline" size="sm" onClick={onLocate}>
            <LocateFixedIcon data-icon="inline-start" />
            Xem {articleLabel(finding.article)}
          </Button>
        ) : (
          <span className="text-xs text-muted-foreground">
            {finding.method === "missing" ? "Hợp đồng thiếu điều khoản này" : articleLabel(null)}
          </span>
        )}
      </div>

      {finding.proposal ? <Proposal proposal={finding.proposal} /> : null}

      {finding.fix ? (
        <div className="flex flex-col gap-0.5">
          <p className="text-xs font-medium text-muted-foreground">Hướng sửa chung</p>
          <p>{finding.fix}</p>
        </div>
      ) : null}

      {finding.citations.length > 0 ? (
        <div className="flex flex-col gap-1">
          <p className="text-xs font-medium text-muted-foreground">Căn cứ pháp lý</p>
          {finding.citations.map((citation) => (
            <Citation key={citation.ref} citation={citation} />
          ))}
        </div>
      ) : null}

      {finding.question ? (
        <p className="text-xs text-muted-foreground">Câu hỏi kiểm tra: {finding.question}</p>
      ) : null}

      <p className="border-t pt-2 text-xs text-muted-foreground">Tư vấn, không phải ý kiến pháp lý.</p>
    </article>
  );
}

/** Đoạn sửa đề xuất — việc 3.4 thay bằng hiển thị track-changes và nút Chấp nhận / Từ chối / Sửa. */
function Proposal({ proposal }: { proposal: Schemas["ProposalOut"] }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg bg-muted/60 p-3">
      <p className="text-xs font-medium text-muted-foreground">
        Đề xuất: {PROPOSAL_KIND_LABELS[proposal.kind].toLowerCase()}
      </p>
      <p className="font-serif whitespace-pre-line">{proposal.after}</p>
      {proposal.note ? <p className="text-xs text-muted-foreground">{proposal.note}</p> : null}
    </div>
  );
}

function Citation({ citation }: { citation: Schemas["CitationOut"] }) {
  const name = [
    citation.label,
    citation.document ? `${citation.document}${citation.document_number ? ` (${citation.document_number})` : ""}` : null,
  ]
    .filter(Boolean)
    .join(", ");
  if (!citation.text) {
    return (
      <p className="text-muted-foreground">
        {name}
        <span className="text-xs"> — chưa có nguyên văn trong kho luật</span>
      </p>
    );
  }
  return (
    <Collapsible>
      <CollapsibleTrigger className="group flex w-full items-center gap-1 rounded-sm text-left text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
        <ChevronDownIcon className="size-4 shrink-0 transition-transform group-data-[panel-open]:rotate-180" aria-hidden="true" />
        <span>{name}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <p className="mt-1 rounded-md border bg-background p-2 font-serif text-[0.85rem] whitespace-pre-line">
          {citation.text}
        </p>
      </CollapsibleContent>
    </Collapsible>
  );
}
