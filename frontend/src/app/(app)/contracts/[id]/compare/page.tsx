import { AlertCircleIcon, AlertTriangleIcon, ArrowLeftIcon, FileDiffIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { TrackChanges } from "@/components/track-changes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { OUTCOME_LABELS, SEVERITY_LABELS } from "@/lib/api/labels";
import { requireAccess, serverApi } from "@/lib/server/session";
import { cn } from "@/lib/utils";
import {
  ALL_PARAM,
  BASE_PARAM,
  SECTION_STATUS_LABELS,
  VERSION_PARAM,
  collapseLines,
  comparePair,
  findingLabel,
  groupSections,
  sectionHeading,
  sectionNotes,
  unchangedLabel,
  type Comparison,
  type FindingBrief,
  type LineChange,
  type Section,
} from "@/lib/versions";


export const metadata: Metadata = { title: "So sánh phiên bản" };

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const linkClass =
  "inline-flex w-fit items-center gap-1 rounded-sm text-sm text-link outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50";

/**
 * So sánh hai phiên bản của một hợp đồng (việc 5.1) — docs/versions.md: tóm tắt thay đổi, rủi ro mới /
 * không còn so với lần rà soát trước, rồi từng Điều đã sửa / thêm / bỏ kiểu track-changes. Các phần
 * giữ nguyên gộp lại cho gọn.
 */
export default async function CompareVersionsPage({ params, searchParams }: Props) {
  const { id } = await params;
  const contractId = Number(id);
  if (!Number.isSafeInteger(contractId) || contractId <= 0) notFound();
  await requireAccess(`/contracts/${contractId}/compare`);
  const api = await serverApi();

  const { data: contract, response } = await api.GET("/contracts/{contract_id}", {
    params: { path: { contract_id: contractId } },
    cache: "no-store",
  });
  if (response.status === 404) notFound();
  if (!contract) throw new Error(`GET /contracts/${contractId} trả mã ${response.status}`);
  const { version, base, showAll } = comparePair(await searchParams, contract.versions);

  const header = (
    <div className="flex flex-col gap-2">
      <Link href={`/contracts/${contractId}`} className={cn(linkClass, "text-muted-foreground hover:text-foreground")}>
        <ArrowLeftIcon className="size-4" aria-hidden="true" />
        Màn rà soát
      </Link>
      <h1 className="text-2xl font-semibold text-balance">So sánh phiên bản</h1>
      <p className="text-sm text-muted-foreground">{contract.title}</p>
    </div>
  );

  if (contract.versions.length < 2 || version === null) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileDiffIcon />
            </EmptyMedia>
            <EmptyTitle>Hợp đồng mới có một phiên bản</EmptyTitle>
            <EmptyDescription>
              Tải bản sửa (vd bản đối tác gửi lại) ở màn rà soát, bằng nút “Tải phiên bản mới”, rồi so ở đây.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      </div>
    );
  }

  const result = await api.GET("/contracts/{contract_id}/versions/{version_no}/compare", {
    params: { path: { contract_id: contractId, version_no: version }, query: base ? { base } : {} },
    cache: "no-store",
  });
  const comparison = result.data ?? null;
  if (!comparison && ![404, 409, 422].includes(result.response.status)) {
    throw new Error(`GET compare trả mã ${result.response.status}`);
  }

  return (
    <div className="flex flex-col gap-6">
      {header}
      <VersionPicker
        versions={contract.versions}
        version={comparison?.version_no ?? version}
        base={comparison?.base_version_no ?? base}
        showAll={showAll}
      />
      {comparison ? (
        <ComparisonView contractId={contractId} comparison={comparison} showAll={showAll} />
      ) : (
        <Alert variant="destructive">
          <AlertCircleIcon />
          <AlertTitle>Chưa so được</AlertTitle>
          <AlertDescription>{errorMessage(result.response.status, result.error)}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}

/** Chọn hai phiên bản để so: form GET thường, chạy cả khi chưa nạp JavaScript. */
function VersionPicker({
  versions,
  version,
  base,
  showAll,
}: {
  versions: readonly Schemas["VersionDetail"][];
  version: number;
  base: number | null;
  showAll: boolean;
}) {
  const readable = versions.filter((v) => v.read_status === "da_doc").toSorted((a, b) => b.version_no - a.version_no);
  const selectClass =
    "h-8 rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";
  const option = (v: Schemas["VersionDetail"]) => (
    <option key={v.version_no} value={v.version_no}>
      Phiên bản {v.version_no}
      {v.origin === "ap_dung" ? " (bản đã duyệt)" : v.origin === "du_thao" ? " (dự thảo)" : ""}
    </option>
  );
  return (
    <form method="get" className="flex flex-wrap items-end gap-3" aria-label="Chọn hai phiên bản để so">
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-muted-foreground">Bản cũ</span>
        <select name={BASE_PARAM} defaultValue={base ?? undefined} className={selectClass}>
          {readable.map(option)}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-muted-foreground">Bản mới</span>
        <select name={VERSION_PARAM} defaultValue={version} className={selectClass}>
          {readable.map(option)}
        </select>
      </label>
      {showAll ? <input type="hidden" name={ALL_PARAM} value="1" /> : null}
      <Button type="submit" variant="outline">
        So sánh
      </Button>
    </form>
  );
}

function ComparisonView({
  contractId,
  comparison,
  showAll,
}: {
  contractId: number;
  comparison: Comparison;
  showAll: boolean;
}) {
  const items = groupSections(comparison.sections, showAll);
  const query = (all: boolean) =>
    `?${new URLSearchParams({
      [VERSION_PARAM]: String(comparison.version_no),
      [BASE_PARAM]: String(comparison.base_version_no),
      ...(all ? { [ALL_PARAM]: "1" } : {}),
    })}`;
  return (
    <>
      <section aria-labelledby="summary-title" className="flex flex-col gap-2">
        <h2 id="summary-title" className="font-medium">
          Phiên bản {comparison.version_no} so với phiên bản {comparison.base_version_no}
        </h2>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-pretty">
          {comparison.summary.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        {comparison.warning ? (
          <Alert className="border-warning/60 bg-warning/10 *:[svg]:text-warning-foreground">
            <AlertTriangleIcon />
            <AlertTitle>Hai bản khác nhau nhiều</AlertTitle>
            <AlertDescription>{comparison.warning}</AlertDescription>
          </Alert>
        ) : null}
      </section>

      <RiskChanges contractId={contractId} comparison={comparison} />

      <section aria-labelledby="sections-title" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="sections-title" className="font-medium">
            Từng phần của hợp đồng
          </h2>
          <Link href={query(!showAll)} className={linkClass} scroll={false}>
            {showAll ? "Chỉ hiện phần thay đổi" : "Hiện cả phần giữ nguyên"}
          </Link>
        </div>
        <p className="text-sm text-muted-foreground">
          Chữ bị xóa màu đỏ gạch ngang, chữ thêm màu xanh. Đánh số lại khoản (“2.1.” thành “3.1.”) không tính là sửa.
        </p>
        {items.map((item, index) =>
          item.kind === "unchanged" ? (
            <p key={index} className="rounded-lg border border-dashed px-4 py-2 text-sm text-muted-foreground">
              {unchangedLabel(item.sections)}: giữ nguyên
              {item.sections.some((s) => s.renumbered) ? " nội dung (có Điều chỉ đổi số)" : ""}.
            </p>
          ) : (
            <SectionCard key={index} section={item.section} />
          ),
        )}
      </section>
    </>
  );
}

const STATUS_BADGE: Record<Section["status"], "secondary" | "outline" | "destructive" | "default"> = {
  giu_nguyen: "outline",
  sua: "secondary",
  them: "default",
  bo: "destructive",
};

function SectionCard({ section }: { section: Section }) {
  const notes = sectionNotes(section);
  return (
    <section
      aria-label={`${sectionHeading(section)}: ${SECTION_STATUS_LABELS[section.status]}`}
      className="flex flex-col gap-2 rounded-lg border bg-card p-4"
    >
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h3 className={cn("font-semibold", section.status === "bo" && "text-muted-foreground line-through")}>
          {sectionHeading(section)}
        </h3>
        <Badge variant={STATUS_BADGE[section.status]}>{SECTION_STATUS_LABELS[section.status]}</Badge>
        {notes.length > 0 ? <span className="text-sm text-muted-foreground">({notes.join("; ")})</span> : null}
      </header>
      {section.lines.length > 0 ? (
        <div className="flex flex-col gap-1.5 font-serif text-[0.95rem] leading-relaxed">
          {collapseLines(section.lines).map((item, index) =>
            item.kind === "gap" ? (
              <details key={index} className="font-sans text-sm text-muted-foreground">
                <summary className="w-fit cursor-pointer rounded-sm outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50">
                  … {item.lines.length} đoạn giữ nguyên
                </summary>
                <div className="mt-1.5 flex flex-col gap-1.5 font-serif text-[0.95rem]">
                  {item.lines.map((line, lineIndex) => (
                    <Line key={lineIndex} line={line} />
                  ))}
                </div>
              </details>
            ) : (
              <Line key={index} line={item.line} />
            ),
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Nội dung giữ nguyên.</p>
      )}
    </section>
  );
}

function Line({ line }: { line: LineChange }) {
  if (line.kind === "sua" && line.before !== null && line.after !== null) {
    return <TrackChanges before={line.before} after={line.after} />;
  }
  if (line.kind === "them") {
    return (
      <p>
        <ins className="rounded-sm bg-diff-insert-bg text-diff-insert no-underline">
          <span className="sr-only">thêm: </span>
          {line.after}
        </ins>
      </p>
    );
  }
  if (line.kind === "bo") {
    return (
      <p>
        <del className="rounded-sm bg-diff-delete-bg text-diff-delete line-through decoration-1">
          <span className="sr-only">xóa: </span>
          {line.before}
        </del>
      </p>
    );
  }
  return <p className="text-muted-foreground">{line.after ?? line.before}</p>;
}

/** Rủi ro mới phát sinh / không còn, so giữa lần rà soát của hai bản. */
function RiskChanges({ contractId, comparison }: { contractId: number; comparison: Comparison }) {
  const findings = comparison.findings;
  return (
    <section aria-labelledby="risks-title" className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <h2 id="risks-title" className="font-medium">
        Rủi ro so với lần rà soát trước
      </h2>
      {findings ? (
        <>
          <p className="text-sm text-muted-foreground text-pretty">
            Lần rà soát phiên bản {comparison.version_no} so với lần rà soát phiên bản {findings.base_run_version_no}:{" "}
            {findings.kept} rủi ro vẫn còn, {findings.new.length} mới phát sinh, {findings.resolved.length} không còn.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            <RiskList title="Mới phát sinh" findings={findings.new} empty="Không có rủi ro mới." />
            <RiskList title="Không còn ở bản mới" findings={findings.resolved} empty="Rủi ro của bản cũ vẫn còn cả." />
          </div>
          <Link href={`/contracts/${contractId}`} className={linkClass}>
            Xem và quyết định từng đề xuất ở màn rà soát
          </Link>
        </>
      ) : (
        <p className="text-sm text-muted-foreground text-pretty">
          Chưa so được rủi ro: cần cả hai bản đã rà soát xong. Rà soát phiên bản {comparison.version_no} ở{" "}
          <Link href={`/contracts/${contractId}`} className="text-link underline-offset-4 hover:underline">
            màn rà soát
          </Link>{" "}
          để thấy rủi ro nào mới phát sinh.
        </p>
      )}
    </section>
  );
}

function RiskList({ title, findings, empty }: { title: string; findings: readonly FindingBrief[]; empty: string }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-medium">
        {title} ({findings.length})
      </h3>
      {findings.length > 0 ? (
        <ul className="flex flex-col gap-1.5 text-sm">
          {findings.map((finding) => (
            <li key={finding.id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>{findingLabel(finding)}</span>
              {finding.severity ? <Badge variant="outline">{SEVERITY_LABELS[finding.severity]}</Badge> : null}
              {finding.outcome === "needs_review" ? (
                <Badge variant="secondary">{OUTCOME_LABELS.needs_review}</Badge>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">{empty}</p>
      )}
    </div>
  );
}
