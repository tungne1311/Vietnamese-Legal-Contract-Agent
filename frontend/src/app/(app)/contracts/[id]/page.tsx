import { AlertCircleIcon, ArrowLeftIcon, ScaleIcon, ScrollTextIcon, TriangleAlertIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AutoRefresh } from "@/components/auto-refresh";
import { ContractStatusBadge } from "@/components/contract-status-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import type { Schemas } from "@/lib/api/client";
import { READ_STATUS_LABELS } from "@/lib/api/labels";
import { decisionSummary, isEditable, splitVersions, submitBlocker } from "@/lib/approvals";
import { countsLabel, illegalRejectedText } from "@/lib/contracts";
import { continuableDraft } from "@/lib/drafts";
import { formatDateTime } from "@/lib/format";
import { reuseSummary } from "@/lib/rereview";
import { articleLabel, insertAfter, isInsertion, rejectedIllegal, reviewDuration } from "@/lib/review";
import { requireAccess, serverApi } from "@/lib/server/session";
import { decidedText } from "@/lib/track-changes";
import { canUploadVersion } from "@/lib/versions";

import { OcrConsent } from "../ocr-consent";
import { ApprovalAction } from "./approval-action";
import { ApprovalStatus } from "./approval-status";
import { ApprovedVersion } from "./approved-version";
import { DraftVersion } from "./draft-version";
import { ContractDocument, type Insertion } from "./contract-document";
import { DeleteContract } from "./delete-contract";
import { NewVersion } from "./new-version";
import { ReviewWorkspace } from "./review-workspace";
import { RunReview } from "./run-review";
import { VersionsPanel } from "./versions-panel";

export const metadata: Metadata = { title: "Rà soát hợp đồng" };

type Params = { params: Promise<{ id: string }> };

const USD = new Intl.NumberFormat("vi-VN", { style: "currency", currency: "USD", maximumFractionDigits: 3 });

export default async function ContractReviewPage({ params }: Params) {
  const { id } = await params;
  const contractId = Number(id);
  if (!Number.isSafeInteger(contractId) || contractId <= 0) notFound();
  const { user } = await requireAccess(`/contracts/${contractId}`);
  const api = await serverApi();

  const { data: contract, response } = await api.GET("/contracts/{contract_id}", {
    params: { path: { contract_id: contractId } },
    cache: "no-store",
  });
  if (response.status === 404) notFound(); // không có, hoặc hợp đồng của chuyên viên khác
  if (!contract) throw new Error(`GET /contracts/${contractId} trả mã ${response.status}`);

  // Bản được rà soát (bản tải lên / dự thảo mới nhất); bản đã duyệt sinh từ nó khi trưởng phòng duyệt
  // (việc 4.3)
  const { reviewed: version, approved } = splitVersions(contract.versions);
  if (!version) notFound();
  const isOwner = contract.created_by === user.id;
  const path = { contract_id: contractId, version_no: version.version_no };

  // Xóa theo yêu cầu (việc 4.5): chỉ trưởng phòng — backend kiểm tra lại
  const meta = (
    <div className="flex flex-col gap-2">
      <ContractMeta contract={contract} version={version} canDelete={user.role === "truong_phong"} />
      {/* Các phiên bản, so với bản trước (việc 5.1) */}
      <VersionsPanel contractId={contractId} versions={contract.versions} reviewedNo={version.version_no} />
    </div>
  );

  if (version.read_status !== "da_doc") {
    return (
      <div className="flex flex-col gap-6">
        {meta}
        <Alert variant={version.read_status === "loi_doc" ? "destructive" : "default"}>
          <AlertCircleIcon />
          <AlertTitle>{READ_STATUS_LABELS[version.read_status]}</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <span>{version.read_error ?? "Hợp đồng chưa đọc xong nên chưa rà soát được."}</span>
            {version.read_status === "can_dong_y_ocr" || version.read_status === "loi_doc" ? (
              <OcrConsent
                contractId={contractId}
                versionNo={version.version_no}
                notice={version.ocr_notice}
                retry={version.read_status === "loi_doc"}
              />
            ) : null}
          </AlertDescription>
        </Alert>
        {/* Bản scan không muốn gửi OCR: tải bản .docx / PDF có chữ thành phiên bản mới */}
        {isOwner && version.read_status !== "dang_doc" && canUploadVersion(contract.status, false) ? (
          <NewVersion contractId={contractId} reopens={contract.status === "da_duyet"} />
        ) : null}
        <AutoRefresh active={version.read_status === "dang_doc"} />
      </div>
    );
  }

  // Toàn văn, các lần rà soát và lịch sử trình duyệt không phụ thuộc nhau → gọi song song
  const [content, runs, approvals] = await Promise.all([
    api.GET("/contracts/{contract_id}/versions/{version_no}/content", { params: { path }, cache: "no-store" }),
    api.GET("/contracts/{contract_id}/versions/{version_no}/reviews", { params: { path }, cache: "no-store" }),
    api.GET("/contracts/{contract_id}/approvals", { params: { path: { contract_id: contractId } }, cache: "no-store" }),
  ]);
  if (!content.data) throw new Error(`GET content trả mã ${content.response.status}`);
  if (!runs.data) throw new Error(`GET reviews trả mã ${runs.response.status}`);
  if (!approvals.data) throw new Error(`GET approvals trả mã ${approvals.response.status}`);

  const latest = runs.data[0] ?? null;
  const shown = runs.data.find((run) => run.status === "xong") ?? null;
  let detail: Schemas["ReviewDetail"] | null = null;
  if (shown) {
    const result = await api.GET("/reviews/{run_id}", {
      params: { path: { run_id: shown.id } },
      cache: "no-store",
    });
    if (!result.data) throw new Error(`GET /reviews/${shown.id} trả mã ${result.response.status}`);
    detail = result.data;
  }

  const running = latest?.status === "dang_chay";
  // Quyết định chỉ trên lần rà soát mới nhất, hợp đồng chưa trình / bị trả lại (backend kiểm tra lại)
  const editable = isEditable(contract.status);
  const canDecide = isOwner && editable && detail !== null && shown?.id === latest?.id;
  const blocker = submitBlocker({ running, findings: detail?.findings ?? null });
  // Duyệt / trả lại: trưởng phòng, khi hợp đồng đang chờ (backend kiểm tra lại)
  const canApprove = user.role === "truong_phong" && contract.status === "da_trinh";
  const header = (
    <div className="flex flex-col gap-4">
      {meta}
      <ApprovalStatus
        status={contract.status}
        history={approvals.data}
        isOwner={isOwner}
        canApprove={canApprove}
      />
      {approved ? <ApprovedVersion contractId={contractId} version={approved} findings={detail?.findings ?? []} /> : null}
      {/* Dự thảo soạn từ mẫu (việc 6.4): đã điền gì, còn ô trống nào, tự rà soát */}
      <DraftVersion
        contractId={contractId}
        version={version}
        canContinue={
          isOwner &&
          canUploadVersion(contract.status, running) &&
          continuableDraft(contract.versions)?.version_no === version.version_no
        }
      />
      <ReviewStatus latest={latest} shown={shown} detail={detail} />
      {canApprove ? (
        <div className="flex flex-wrap gap-2">
          <ApprovalAction contractId={contractId} action="duyet" />
          <ApprovalAction contractId={contractId} action="tra_lai" />
        </div>
      ) : null}
      {running ? (
        <p className="flex items-center gap-2 text-sm">
          <Spinner />
          Đang rà soát{latest?.current_step_label ? `: ${latest.current_step_label}` : ""}… Trang tự cập nhật.
        </p>
      ) : isOwner && editable ? (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-start gap-2">
            {detail ? (
              <ApprovalAction
                contractId={contractId}
                action="trinh"
                disabled={blocker !== null}
                describedBy={blocker ? "submit-blocker" : undefined}
                resubmit={contract.status === "tra_lai"}
              />
            ) : null}
            <RunReview
              contractId={contractId}
              versionNo={version.version_no}
              xParty={version.x_party}
              rerun={shown !== null}
              baseVersionNo={version.review_base_version_no}
              duration={reviewDuration(content.data.articles.length, content.data.appendices.length)}
            />
          </div>
          {detail && blocker ? (
            <p id="submit-blocker" className="text-sm text-muted-foreground">
              {blocker} Quyết định hết rồi mới trình được.
            </p>
          ) : null}
        </div>
      ) : !isOwner && !shown ? (
        <p className="text-sm text-muted-foreground">Chuyên viên phụ trách chưa rà soát hợp đồng này.</p>
      ) : null}
      {/* Bản sửa của hợp đồng (việc 5.1): cả khi đã duyệt — backend mở lại vòng rà soát */}
      {isOwner && canUploadVersion(contract.status, running) ? (
        <NewVersion contractId={contractId} reopens={contract.status === "da_duyet"} />
      ) : null}
      <AutoRefresh active={running} />
    </div>
  );

  return (
    <ReviewWorkspace
      header={header}
      findings={detail?.findings ?? []}
      suspicious={detail?.suspicious ?? []}
      legalBases={detail?.legal_bases ?? []}
      reviewed={detail !== null}
      canDecide={canDecide}
      proposerId={isOwner ? user.id : null}
      document={<ContractDocument parsed={content.data} insertions={insertions(detail, content.data.articles)} />}
    />
  );
}

function ContractMeta({
  contract,
  version,
  canDelete,
}: {
  contract: Schemas["ContractDetail"];
  version: Schemas["VersionDetail"];
  canDelete: boolean;
}) {
  const linkClass =
    "inline-flex w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50";
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <Link href="/contracts" className={linkClass}>
          <ArrowLeftIcon className="size-4" aria-hidden="true" />
          Danh sách hợp đồng
        </Link>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {/* Ai làm gì, lúc nào với hợp đồng này (việc 4.4) */}
          <Link href={`/contracts/${contract.id}/audit`} className={linkClass}>
            <ScrollTextIcon className="size-4" aria-hidden="true" />
            Nhật ký hợp đồng
          </Link>
          {canDelete ? <DeleteContract contractId={contract.id} title={contract.title} /> : null}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h1 className="text-2xl font-semibold text-balance">{contract.title}</h1>
        <ContractStatusBadge status={contract.status} />
      </div>
      {/* Bản scan mờ, thiếu thông tin các bên… (việc 7.3): người dùng phải đối chiếu bản gốc, nên không để chìm */}
      {version.warnings.length > 0 ? (
        <Alert className="max-w-3xl">
          <TriangleAlertIcon />
          <AlertTitle>Lưu ý khi đọc file</AlertTitle>
          <AlertDescription>
            {version.warnings.length === 1 ? (
              <p>{version.warnings[0]}.</p>
            ) : (
              <ul className="list-disc pl-4">
                {version.warnings.map((warning) => (
                  <li key={warning}>{warning}.</li>
                ))}
              </ul>
            )}
          </AlertDescription>
        </Alert>
      ) : null}
    </div>
  );
}

function ReviewStatus({
  latest,
  shown,
  detail,
}: {
  latest: Schemas["ReviewSummary"] | null;
  shown: Schemas["ReviewSummary"] | null;
  detail: Schemas["ReviewDetail"] | null;
}) {
  if (!latest) return null;
  return (
    <div className="flex flex-col gap-2">
      {latest.status === "loi" ? (
        <Alert variant="destructive">
          <AlertCircleIcon />
          <AlertTitle>Lần rà soát lúc {formatDateTime(latest.started_at)} bị lỗi</AlertTitle>
          <AlertDescription>
            {latest.errors[0] ?? "Không rõ nguyên nhân."} Thử rà soát lại
            {shown ? "; bên dưới là kết quả của lần rà soát trước." : "."}
          </AlertDescription>
        </Alert>
      ) : null}
      {shown ? (
        <p className="text-sm">
          Rà soát lúc {formatDateTime(shown.finished_at ?? shown.started_at)}:{" "}
          <span className="font-medium">{countsLabel(shown)}</span>
          <span className="text-muted-foreground">
            {shown.cost_usd !== null ? ` · chi phí ${USD.format(shown.cost_usd)}` : ""}
          </span>
        </p>
      ) : null}
      {/* Bản sửa của bản đã rà soát (việc 5.2): dùng lại gì, hay vì sao rà soát toàn bộ */}
      {shown?.reuse ? <p className="text-sm text-muted-foreground">{reuseSummary(shown.reuse)}</p> : null}
      {detail && detail.findings.length > 0 ? <DecisionProgress detail={detail} /> : null}
      {detail ? <RejectedIllegal findings={detail.findings} /> : null}
    </div>
  );
}

/**
 * Cảnh báo trái luật mà chuyên viên đã từ chối (việc 5.3): hiện cho cả chuyên viên và trưởng phòng —
 * điều khoản trái luật vẫn giữ trong hợp đồng là việc phải xem kỹ trước khi trình / duyệt.
 */
function RejectedIllegal({ findings }: { findings: readonly Schemas["FindingOut"][] }) {
  const rejected = rejectedIllegal(findings);
  const title = illegalRejectedText(rejected.length);
  if (!title) return null;
  return (
    <Alert variant="destructive">
      <ScaleIcon />
      <AlertTitle>{title}</AlertTitle>
      {/* Tiêu đề đỏ; đoạn giải thích và danh sách màu chữ thường cho dễ đọc */}
      <AlertDescription className="flex flex-col gap-1 text-foreground!">
        <span>
          Điều khoản trái quy định bắt buộc có thể vô hiệu hoặc bị xử phạt dù hai bên đã ký. Đọc lý do từ chối ở
          từng đề xuất (lọc “Từ chối”) trước khi trình / duyệt.
        </span>
        <ul className="list-disc pl-5">
          {rejected.map((finding) => (
            <li key={finding.id}>
              {finding.clause_type_label ?? finding.item} ({finding.item}) · {articleLabel(finding.article)}
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}

/** "Đã quyết định 3/8: chấp nhận 2, từ chối 1" — chuyên viên biết còn bao nhiêu việc. */
function DecisionProgress({ detail }: { detail: Schemas["ReviewDetail"] }) {
  const counts = detail.decision_counts;
  const total = detail.findings.length;
  const decided = total - (counts.chua_quyet_dinh ?? 0);
  const summary = decisionSummary(counts);
  return (
    <p className="text-sm">
      Đã quyết định{" "}
      <span className="font-medium tabular-nums">
        {decided}/{total}
      </span>
      {summary ? <span className="text-muted-foreground">: {summary}</span> : null}
    </p>
  );
}

/**
 * Rủi ro "thiếu điều khoản" (việc 3.5) thành khối "đề xuất chèn" trong toàn văn, đặt theo số Điều mà
 * đoạn chèn tự đánh ("Điều 15. …" → sau Điều 14), xếp theo thứ tự đó.
 */
function insertions(
  detail: Schemas["ReviewDetail"] | null,
  articles: readonly { number: string }[],
): Insertion[] {
  const numbers = articles.map((article) => article.number);
  const order = (text: string | null) => Number(/^\s*Điều\s+(\d+)/i.exec(text ?? "")?.[1] ?? Number.MAX_SAFE_INTEGER);
  return (detail?.findings ?? [])
    .filter(isInsertion)
    .map((finding) => {
      const text = decidedText(finding) ?? finding.proposal?.after ?? null;
      return {
        findingId: finding.id,
        afterArticle: insertAfter(text, numbers),
        title: finding.clause_type_label ?? finding.item,
        text,
        guidance: finding.fix,
        decision: finding.decision?.action ?? null,
      };
    })
    .toSorted((a, b) => order(a.text) - order(b.text));
}
