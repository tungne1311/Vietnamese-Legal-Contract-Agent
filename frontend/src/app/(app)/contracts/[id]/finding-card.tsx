"use client";

import { ChevronDownIcon, LocateFixedIcon, ScaleIcon } from "lucide-react";
import { useState } from "react";

import { TrackChanges } from "@/components/track-changes";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { Schemas } from "@/lib/api/client";
import { DECISION_LABELS, PROPOSAL_KIND_LABELS, SEVERITY_LABELS } from "@/lib/api/labels";
import { formatDateTime } from "@/lib/format";
import { canPropose } from "@/lib/library";
import { carriedLabel } from "@/lib/rereview";
import { articleLabel, isIllegal, isInsertion, locateLabel, maybeIllegal, type Finding } from "@/lib/review";
import { originalText } from "@/lib/track-changes";
import { cn } from "@/lib/utils";

import { DecisionPanel } from "./decision-panel";
import { LibraryStatus, ProposeClause } from "./propose-clause";

const SEVERITY_STYLE: Record<NonNullable<Finding["severity"]>, string> = {
  cao: "bg-destructive/10 text-destructive",
  trung_binh: "bg-warning/20 text-warning-foreground",
  thap: "bg-muted text-muted-foreground",
};

export function FindingCard({
  finding,
  selected,
  canDecide,
  proposerId,
  onLocate,
}: {
  finding: Finding;
  selected: boolean;
  /** Chuyên viên phụ trách, trên lần rà soát mới nhất, hợp đồng chưa trình. */
  canDecide: boolean;
  /** Id chuyên viên phụ trách khi người đang xem là họ — đề nghị đưa câu đã sửa vào kho; null: không. */
  proposerId: number | null;
  onLocate: () => void;
}) {
  const title = finding.clause_type_label ?? finding.item;
  const insertion = isInsertion(finding);
  // Phần không đổi so với bản trước (việc 5.2): đề xuất và quyết định chép từ lần rà soát đó
  const carried = carriedLabel(finding);
  // Item trái luật (việc 5.3): nguyên văn điều luật lên ngay sau đoạn trích; kết luận rồi thì mở sẵn
  // căn cứ đầu tiên — quy định chính của item; các căn cứ sau (ngoại lệ, dẫn chiếu) vẫn thu gọn
  const illegal = isIllegal(finding);
  const lawFirst = illegal || maybeIllegal(finding);
  const citations =
    finding.citations.length > 0 ? (
      <div className="flex flex-col gap-1">
        <p className={cn("text-xs font-medium", illegal ? "text-destructive" : "text-muted-foreground")}>
          {illegal ? "Quy định bị vi phạm" : lawFirst ? "Quy định có thể bị vi phạm" : "Căn cứ pháp lý"}
        </p>
        {finding.citations.map((citation, index) => (
          <Citation key={citation.ref} citation={citation} open={illegal && index === 0} />
        ))}
      </div>
    ) : null;
  return (
    <article
      aria-labelledby={`finding-${finding.id}-title`}
      className={cn(
        "flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm transition-shadow",
        illegal && "border-destructive/50 border-l-4 border-l-destructive",
        selected && "ring-2 ring-ring",
      )}
    >
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {illegal ? (
          <Badge className="bg-destructive text-background">
            <ScaleIcon data-icon="inline-start" aria-hidden="true" />
            Trái luật
          </Badge>
        ) : lawFirst ? (
          <Badge variant="outline" className="border-destructive/50 text-destructive">
            <ScaleIcon data-icon="inline-start" aria-hidden="true" />
            Có thể trái luật
          </Badge>
        ) : null}
        {/* Thẻ trái luật đã có nhãn đỏ: mức độ để màu trung tính, không thành hai nhãn đỏ */}
        {finding.severity ? (
          <Badge
            variant={lawFirst ? "outline" : "default"}
            className={lawFirst ? "text-muted-foreground" : SEVERITY_STYLE[finding.severity]}
          >
            Mức {SEVERITY_LABELS[finding.severity].toLowerCase()}
          </Badge>
        ) : null}
        <h3 id={`finding-${finding.id}-title`} className="font-semibold">
          {title}
        </h3>
        <span className="text-xs text-muted-foreground">{finding.item}</span>
        {carried ? (
          <Badge variant="outline" title="Phần này không đổi so với bản đó: không hỏi lại mô hình ngôn ngữ">
            {carried}
          </Badge>
        ) : null}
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

      {lawFirst ? citations : null}

      <div className="flex flex-wrap items-center gap-2">
        {insertion ? (
          <>
            <Button variant="outline" size="sm" onClick={onLocate}>
              <LocateFixedIcon data-icon="inline-start" />
              Xem vị trí chèn
            </Button>
            {finding.method === "missing" ? (
              <span className="text-xs text-muted-foreground">Hợp đồng thiếu điều khoản này</span>
            ) : null}
          </>
        ) : finding.article ? (
          <Button variant="outline" size="sm" onClick={onLocate}>
            <LocateFixedIcon data-icon="inline-start" />
            {locateLabel(finding.article)}
          </Button>
        ) : (
          <span className="text-xs text-muted-foreground">{articleLabel(null)}</span>
        )}
      </div>

      {finding.proposal ? (
        <Proposal proposal={finding.proposal} />
      ) : finding.method === "missing" ? (
        <MissingClause guidance={finding.fix} canDecide={canDecide} />
      ) : null}

      {finding.decision?.action === "sua_chap_nhan" && finding.decision.edited_text ? (
        <div className="flex flex-col gap-1 rounded-lg border border-dashed p-3">
          <p className="text-xs font-medium text-muted-foreground">Bản chuyên viên đã sửa</p>
          <TrackChanges before={originalText(finding)} after={finding.decision.edited_text} />
        </div>
      ) : null}

      {finding.decision || canDecide ? (
        <div className="flex flex-col gap-2 border-t pt-3">
          {finding.decision ? (
            <DecisionNote decision={finding.decision} carriedFrom={finding.carried_from?.version_no ?? null} />
          ) : null}
          {/* Kho điều khoản ưa dùng (việc 6.1): câu đã sửa dùng lại được cho hợp đồng khác */}
          {finding.decision?.preferred_clause ? (
            <LibraryStatus clause={finding.decision.preferred_clause} />
          ) : finding.decision && canPropose(finding.decision, proposerId) ? (
            <ProposeClause key={finding.decision.id} decisionId={finding.decision.id} />
          ) : null}
          {canDecide ? <DecisionPanel finding={finding} illegal={illegal} /> : null}
        </div>
      ) : null}

      {finding.fix && !(finding.method === "missing" && !finding.proposal) ? (
        <div className="flex flex-col gap-0.5">
          <p className="text-xs font-medium text-muted-foreground">Hướng sửa chung</p>
          <p>{finding.fix}</p>
        </div>
      ) : null}

      {lawFirst ? null : citations}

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
      {hasBlank(proposal.after) ? (
        <p className="text-xs font-medium text-warning-foreground">
          Có chỗ trống “[…]” chưa có số liệu đủ căn cứ: bấm “Sửa” để điền trước khi chấp nhận.
        </p>
      ) : null}
    </div>
  );
}

/** Đoạn sửa có chỗ để trống — hệ thống không điền con số không rõ nguồn (docs/review.md). */
function hasBlank(text: string): boolean {
  return /\[(?:…|\.\.\.)\]/.test(text);
}

/**
 * Rủi ro "thiếu" mà hệ thống chưa soạn được đoạn chèn đạt kiểm tra: vẫn là một đề xuất chèn điều
 * khoản (việc 3.5), nội dung là hướng sửa của checklist; chuyên viên bấm "Sửa" để tự soạn.
 */
function MissingClause({ guidance, canDecide }: { guidance: string | null; canDecide: boolean }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-lg border border-dashed border-diff-insert/50 p-3">
      <p className="text-xs font-medium text-muted-foreground">Đề xuất: chèn điều khoản</p>
      {guidance ? <p>{guidance}</p> : null}
      <p className="text-xs text-muted-foreground">
        Chưa có đoạn chèn soạn sẵn đạt kiểm tra (vd con số không rõ nguồn).
        {canDecide ? " Bấm “Sửa” để tự soạn điều khoản sẽ chèn." : ""}
      </p>
    </div>
  );
}

function DecisionNote({
  decision,
  carriedFrom,
}: {
  decision: NonNullable<Finding["decision"]>;
  /** Phiên bản mà đề xuất được chép từ đó; quyết định chép kèm thì ghi rõ. */
  carriedFrom: number | null;
}) {
  return (
    <div className="flex flex-col gap-0.5 text-xs">
      <p>
        <span className="font-medium">{DECISION_LABELS[decision.action]}</span>
        <span className="text-muted-foreground">
          {" "}
          bởi {decision.decided_by_name}, {formatDateTime(decision.created_at)}
          {decision.carried_from_id !== null && carriedFrom !== null
            ? ` · giữ từ phiên bản ${carriedFrom}`
            : ""}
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

/** Nguyên văn dài hơn ngần này dòng thì mở sẵn chỉ hiện phần đầu, kèm nút xem đủ. */
const CLAMP_LINES = 6;
const CLAMP_CHARS = 360;

/**
 * Một căn cứ: tên điều luật, bấm để xem nguyên văn trong kho luật. `open`: mở sẵn (cảnh báo trái
 * luật) — điều luật dài thì chỉ hiện vài dòng đầu để thẻ không quá dài, bấm "Xem đủ" để đọc hết.
 */
function Citation({ citation, open }: { citation: Schemas["CitationOut"]; open: boolean }) {
  const [full, setFull] = useState(false);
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
    <Collapsible defaultOpen={open}>
      <CollapsibleTrigger className="group flex w-full items-center gap-1 rounded-sm text-left text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
        <ChevronDownIcon className="size-4 shrink-0 transition-transform group-data-[panel-open]:rotate-180" aria-hidden="true" />
        <span>{name}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <LawText text={citation.text} clamp={open && !full} onExpand={() => setFull(true)} />
      </CollapsibleContent>
    </Collapsible>
  );
}

function LawText({ text, clamp, onExpand }: { text: string; clamp: boolean; onExpand: () => void }) {
  const long = text.length > CLAMP_CHARS || text.split("\n").length > CLAMP_LINES;
  const clamped = clamp && long;
  return (
    <div className="mt-1 flex flex-col items-start gap-1 rounded-md border bg-background p-2">
      <p className={cn("font-serif text-[0.85rem] whitespace-pre-line", clamped && "line-clamp-6")}>{text}</p>
      {clamped ? (
        <button
          type="button"
          onClick={onExpand}
          className="rounded-sm text-xs text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Xem đủ điều luật
        </button>
      ) : null}
    </div>
  );
}
