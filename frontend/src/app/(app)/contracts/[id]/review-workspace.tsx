"use client";

import { ScaleIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import {
  anchorFor,
  DECISION_FILTERS,
  filterCounts,
  filterFindings,
  groupFindings,
  insertionAnchor,
  isInsertion,
  locateQuote,
  PREAMBLE,
  sortFindings,
  suspiciousQuote,
  type DecisionFilter,
  type Finding,
  type LegalBasis,
  type SuspiciousLine,
} from "@/lib/review";

import { cn } from "@/lib/utils";

import { FindingCard } from "./finding-card";
import { LegalBases } from "./legal-bases";
import { SuspiciousAlert } from "./suspicious-alert";

const HIGHLIGHT = "finding-quote";

/** Range bao đoạn trích trong một Điều; null nếu không tìm thấy nguyên văn. */
function rangeForQuote(container: HTMLElement, quote: string): Range | null {
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  const nodes: Text[] = [];
  while (walker.nextNode()) nodes.push(walker.currentNode as Text);
  const found = locateQuote(
    nodes.map((node) => node.data),
    quote,
  );
  const start = found ? nodes[found.start.segment] : undefined;
  const end = found ? nodes[found.end.segment] : undefined;
  if (!found || !start || !end) return null;
  const range = document.createRange();
  range.setStart(start, found.start.offset);
  range.setEnd(end, found.end.offset);
  return range;
}

/**
 * Hai cột: trái là toàn văn hợp đồng (render ở server, truyền vào qua `document`), phải là các đề
 * xuất. Bấm "Xem Điều …" thì cuộn tới Điều đó và tô đoạn trích bằng CSS Custom Highlight API — không
 * phải dựng lại toàn văn. Câu nhắm vào công cụ AI (việc 4.6) hiện thành cảnh báo trên đầu cột đề
 * xuất, cũng bấm "Xem" được.
 */
export function ReviewWorkspace({
  document: contractDocument,
  findings,
  suspicious,
  legalBases = [],
  reviewed,
  canDecide,
  proposerId = null,
  header,
}: {
  document: React.ReactNode;
  findings: readonly Finding[];
  /** Câu trong hợp đồng giống lệnh cho công cụ AI, của lần rà soát đang hiện. */
  suspicious: readonly SuspiciousLine[];
  /** Văn bản viện dẫn ở phần căn cứ và tình trạng hiệu lực, của lần rà soát đang hiện. */
  legalBases?: readonly LegalBasis[];
  /** Đã có lần rà soát xong; false: chưa rà soát hoặc đang chạy. */
  reviewed: boolean;
  /** Hiện nút Chấp nhận / Từ chối / Sửa (backend vẫn kiểm tra lại). */
  canDecide: boolean;
  /** Id người đang xem khi là chuyên viên phụ trách: đề nghị đưa câu đã sửa vào kho (việc 6.1). */
  proposerId?: number | null;
  header: React.ReactNode;
}) {
  const documentRef = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [filter, setFilter] = useState<DecisionFilter>("tat_ca");
  const counts = filterCounts(findings);
  // Hết đề xuất thuộc bộ lọc đang chọn (vd vừa quyết định cái cuối cùng) thì quay về "Tất cả"
  const active = counts[filter] > 0 ? filter : "tat_ca";
  const options = DECISION_FILTERS.filter((option) => option.key === "tat_ca" || counts[option.key] > 0);
  // Trái luật thành nhóm riêng trên cùng (việc 5.3), rồi rủi ro khác, rồi cần xem xét
  const { illegal, risks, toCheck } = groupFindings(sortFindings(filterFindings(findings, active)));

  // Rời trang thì bỏ phần tô
  useEffect(
    () => () => {
      CSS.highlights?.delete(HIGHLIGHT);
    },
    [],
  );

  function section(anchor: string | null): HTMLElement | null {
    return anchor ? (documentRef.current?.querySelector<HTMLElement>(`#${CSS.escape(anchor)}`) ?? null) : null;
  }

  /** Cuộn tới `scope` và tô `quote` trong đó. Không thấy nguyên văn thì tô cả `scope` (một Điều). */
  function reveal(scope: HTMLElement | null, quote: string | null) {
    const container = documentRef.current;
    container?.querySelectorAll("[data-active]").forEach((element) => element.removeAttribute("data-active"));
    CSS.highlights?.delete(HIGHLIGHT);
    if (!scope) return;

    const range = quote ? rangeForQuote(scope, quote) : null;
    if (range && typeof Highlight !== "undefined" && CSS.highlights) {
      CSS.highlights.set(HIGHLIGHT, new Highlight(range));
    } else if (scope === container) {
      return; // tìm trong cả toàn văn mà không thấy: không có chỗ nào để tô
    } else {
      scope.setAttribute("data-active", "");
    }
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const target = range?.startContainer.parentElement ?? scope;
    target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
  }

  function locate(finding: Finding) {
    setSelected(finding.id);
    // Rủi ro "thiếu": cuộn tới khối đề xuất chèn trong toàn văn; còn lại: tới Điều có đoạn trích
    if (isInsertion(finding)) reveal(section(insertionAnchor(finding.id)), null);
    else reveal(section(anchorFor(finding.article)), finding.quote);
  }

  function locatePreamble() {
    setSelected(null);
    reveal(section(anchorFor(PREAMBLE)), null);
  }

  function locateSuspicious(line: SuspiciousLine) {
    setSelected(null);
    // Câu ở phần mở đầu, thông tin các bên, chữ ký: không có neo → tìm trong cả toàn văn
    reveal(section(anchorFor(line.article)) ?? documentRef.current, suspiciousQuote(line));
  }

  return (
    <div className="flex flex-col gap-6">
      {header}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        {/* Đề xuất: trên điện thoại hiện trước toàn văn */}
        <section
          aria-label="Đề xuất"
          className="order-1 flex flex-col gap-3 lg:sticky lg:top-20 lg:order-2 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto lg:pr-1"
        >
          <SuspiciousAlert lines={suspicious} onLocate={locateSuspicious} />
          {/* Thu gọn còn hai dòng nên để trên đầu: không phải cuộn hết các thẻ mới thấy */}
          {reviewed ? <LegalBases bases={legalBases} onLocate={locatePreamble} /> : null}
          {!reviewed ? (
            <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
              Kết quả rà soát sẽ hiện ở đây: cảnh báo trái luật lên đầu, rồi rủi ro xếp theo mức độ, đoạn
              trích, căn cứ pháp lý và đề xuất sửa.
            </p>
          ) : findings.length === 0 ? (
            <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">
              Không thấy rủi ro nào theo checklist. Vẫn nên đọc lại các điều khoản quan trọng.
            </p>
          ) : null}
          {/* Chỉ lọc khi có ít nhất hai loại quyết định khác nhau */}
          {options.length > 2 ? (
            <ToggleGroup
              variant="outline"
              size="sm"
              spacing={1}
              className="flex-wrap"
              value={[active]}
              onValueChange={(value) => setFilter((value[0] as DecisionFilter | undefined) ?? "tat_ca")}
              aria-label="Lọc đề xuất theo quyết định"
            >
              {options.map((option) => (
                <ToggleGroupItem key={option.key} value={option.key}>
                  {option.label}{" "}
                  <span className="text-muted-foreground tabular-nums">{counts[option.key]}</span>
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          ) : null}
          <FindingGroup
            title="Trái luật"
            tone="illegal"
            description="Trái quy định bắt buộc của pháp luật: điều khoản có thể vô hiệu hoặc bị xử phạt dù hai bên đã ký. Nguyên văn điều luật ở mỗi đề xuất."
            findings={illegal}
            selected={selected}
            canDecide={canDecide}
            proposerId={proposerId}
            onLocate={locate}
          />
          <FindingGroup
            title={illegal.length > 0 ? "Rủi ro khác" : "Rủi ro"}
            findings={risks}
            selected={selected}
            canDecide={canDecide}
            proposerId={proposerId}
            onLocate={locate}
          />
          <FindingGroup
            title="Cần xem xét"
            description="Agent chưa đủ chắc để kết luận — chuyên viên đọc và tự đánh giá."
            findings={toCheck}
            selected={selected}
            canDecide={canDecide}
            proposerId={proposerId}
            onLocate={locate}
          />
        </section>

        <section
          aria-label="Toàn văn hợp đồng"
          ref={documentRef}
          className="order-2 rounded-xl border bg-card px-5 py-6 lg:sticky lg:top-20 lg:order-1 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto"
        >
          {contractDocument}
        </section>
      </div>
    </div>
  );
}

function FindingGroup({
  title,
  tone,
  description,
  findings,
  selected,
  canDecide,
  proposerId,
  onLocate,
}: {
  title: string;
  tone?: "illegal";
  description?: string;
  findings: Finding[];
  selected: number | null;
  canDecide: boolean;
  proposerId: number | null;
  onLocate: (finding: Finding) => void;
}) {
  if (findings.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-0.5 pt-1">
        <h2 className={cn("flex items-center gap-1.5 font-semibold", tone === "illegal" && "text-destructive")}>
          {tone === "illegal" ? <ScaleIcon className="size-4" aria-hidden="true" /> : null}
          {title} <span className="font-normal text-muted-foreground tabular-nums">({findings.length})</span>
        </h2>
        {description ? <p className="text-xs text-muted-foreground">{description}</p> : null}
      </div>
      {findings.map((finding) => (
        <FindingCard
          key={finding.id}
          finding={finding}
          selected={selected === finding.id}
          canDecide={canDecide}
          proposerId={proposerId}
          onLocate={() => onLocate(finding)}
        />
      ))}
    </div>
  );
}
