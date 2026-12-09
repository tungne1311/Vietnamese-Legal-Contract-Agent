/**
 * Logic của màn danh sách hợp đồng (việc 3.2), tách khỏi component để test bằng `node --test`.
 */
import type { Schemas } from "./api/client.ts";
import { MAX_UPLOAD_MB } from "./api/forwarding.ts";

export type ContractSummary = Schemas["ContractSummary"];
export type ReviewSummary = Schemas["ReviewSummary"];

/** Danh sách sau khi trưởng phòng xóa một hợp đồng (việc 4.5): trang hiện lời báo đã xóa. */
export const DELETED_PARAM = "da_xoa";
export const DELETED_PATH = `/contracts?${DELETED_PARAM}=1`;

export const ACCEPTED_FILES =
  ".docx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

/**
 * Kiểm tra nhanh trước khi tải lên, để không phải chờ gửi 20 MB mới biết sai. Backend vẫn kiểm tra
 * lại cả nội dung file (không tin đuôi) — docs/upload.md.
 */
export function checkFile(file: { name: string; size: number }): string | null {
  const name = file.name.toLowerCase();
  if (name.endsWith(".doc")) {
    return "File .doc (Word đời cũ) chưa đọc được: mở bằng Word rồi lưu lại thành .docx.";
  }
  if (!name.endsWith(".docx") && !name.endsWith(".pdf")) {
    return "Chỉ nhận file .docx hoặc .pdf.";
  }
  if (file.size === 0) return "File rỗng.";
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return `File lớn hơn ${MAX_UPLOAD_MB} MB.`;
  return null;
}

export type ReviewState = {
  tone: "none" | "running" | "done" | "error";
  label: string;
  detail: string | null;
};

/** Một dòng mô tả lần rà soát gần nhất cho cột "Rà soát". */
export function reviewState(review: ReviewSummary | null): ReviewState {
  if (review === null) return { tone: "none", label: "Chưa rà soát", detail: null };
  if (review.status === "dang_chay") {
    return { tone: "running", label: "Đang rà soát", detail: review.current_step_label };
  }
  if (review.status === "loi") return { tone: "error", label: "Rà soát lỗi", detail: null };
  const findings = review.finding_count;
  const needsReview = review.needs_review_count;
  const total = findings + needsReview;
  if (total === 0) return { tone: "done", label: "Không thấy rủi ro", detail: null };
  const parts = [`${findings} rủi ro`];
  if (needsReview > 0) parts.push(`${needsReview} cần xem xét`);
  return {
    tone: "done",
    label: parts.join(", "),
    detail: `Đã quyết định ${review.decided_count}/${total}`,
  };
}

/** Còn việc đang chạy (rà soát, đọc bản scan) → trang tự tải lại để cập nhật trạng thái. */
export function hasWorkInProgress(contracts: readonly ContractSummary[]): boolean {
  return contracts.some(
    (contract) =>
      contract.latest_review?.status === "dang_chay" ||
      contract.latest_version.read_status === "dang_doc",
  );
}
