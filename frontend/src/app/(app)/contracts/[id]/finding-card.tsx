"use client";

import { ChevronDownIcon, LocateFixedIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { Schemas } from "@/lib/api/client";
import { DECISION_LABELS, PROPOSAL_KIND_LABELS, SEVERITY_LABELS } from "@/lib/api/labels";
import { formatDateTime } from "@/lib/format";
import { articleLabel, type Finding } from "@/lib/review";
import { originalText } from "@/lib/track-changes";
import { cn } from "@/lib/utils";

import { DecisionPanel } from "./decision-panel";
import { TrackChanges } from "./track-changes";

const SEVERITY_STYLE: Record<NonNullable<Finding["severity"]>, string> = {
  cao: "bg-destructive/10 text-destructive",
  trung_binh: "bg-warning/20 text-warning-foreground",
  thap: "bg-muted text-muted-foreground",
};

export function FindingCard({
  finding,
  selected,
  canDecide,
  onLocate,
}: {
  finding: Finding;
  selected: boolean;
  /** Chuyên viên phụ trách, trên lần rà soát mới nhất, hợp đồng chưa trình. */
  canDecide: boolean;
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
          <Badge variant={finding.decision.action === "tu_choi" ? "outline" : "secondary"} className="ml-auto">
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

      {finding.decision?.action === "sua_chap_nhan" && finding.decision.edited_text ? (
        <div className="flex flex-col gap-1 rounded-lg border border-dashed p-3">
          <p className="text-xs font-medium text-muted-foreground">Bản chuyên viên đã sửa</p>
          <TrackChanges before={originalText(finding)} after={finding.decision.edited_text} />
        </div>
      ) : null}

      {finding.decision || canDecide ? (
        <div className="flex flex-col gap-2 border-t pt-3">
          {finding.decision ? <DecisionNote decision={finding.decision} /> : null}
          {canDecide ? <DecisionPanel finding={finding} /> : null}
        </div>
      ) : null}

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

/** Đoạn sửa đề xuất kiểu track-changes: "thay" so với câu gốc; "chèn" là điều khoản mới hoàn toàn. */
function Proposal({ proposal }: { proposal: Schemas["ProposalOut"] }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-lg bg-muted/60 p-3">
      <p className="text-xs font-medium text-muted-foreground">
        Đề xuất: {PROPOSAL_KIND_LABELS[proposal.kind].toLowerCase()}
      </p>
      <TrackChanges before={proposal.kind === "thay" ? proposal.before : null} after={proposal.after} />
      {proposal.note ? <p className="text-xs text-muted-foreground">{proposal.note}</p> : null}
    </div>
  );
}

function DecisionNote({ decision }: { decision: NonNullable<Finding["decision"]> }) {
  return (
    <div className="flex flex-col gap-0.5 text-xs">
      <p>
        <span className="font-medium">{DECISION_LABELS[decision.action]}</span>
        <span className="text-muted-foreground">
          {" "}
          bởi {decision.decided_by_name}, {formatDateTime(decision.created_at)}
        </span>
      </p>
      {decision.reason ? (
        <p className="text-muted-foreground">
          {decision.action === "tu_choi" ? "Lý do" : "Ghi chú"}: {decision.reason}
        </p>
      ) : null}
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
