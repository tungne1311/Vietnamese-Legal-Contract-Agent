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
  /** Cảnh báo trái luật bị từ chối (việc 5.3): hiện nổi, trưởng phòng xem kỹ trước khi duyệt. */
  warning: string | null;
};

type Counts = Pick<ReviewSummary, "finding_count" | "needs_review_count" | "illegal_count">;

/**
 * "6 rủi ro (2 trái luật), 2 cần xem xét" — dòng đếm chung của danh sách, hàng chờ duyệt và trang
 * rà soát. Không có gì: "Không thấy rủi ro".
 */
export function countsLabel(review: Counts): string {
  if (review.finding_count + review.needs_review_count === 0) return "Không thấy rủi ro";
  const illegal = review.illegal_count > 0 ? ` (${review.illegal_count} trái luật)` : "";
  const parts = [`${review.finding_count} rủi ro${illegal}`];
  if (review.needs_review_count > 0) parts.push(`${review.needs_review_count} cần xem xét`);
  return parts.join(", ");
}

/** "Đã từ chối 1 cảnh báo trái luật"; null khi không có. */
export function illegalRejectedText(count: number): string | null {
  return count > 0 ? `Đã từ chối ${count} cảnh báo trái luật` : null;
}

/** Một dòng mô tả lần rà soát gần nhất cho cột "Rà soát". */
export function reviewState(review: ReviewSummary | null): ReviewState {
  if (review === null) return { tone: "none", label: "Chưa rà soát", detail: null, warning: null };
  if (review.status === "dang_chay") {
    return { tone: "running", label: "Đang rà soát", detail: review.current_step_label, warning: null };
  }
  if (review.status === "loi") return { tone: "error", label: "Rà soát lỗi", detail: null, warning: null };
  const total = review.finding_count + review.needs_review_count;
  return {
    tone: "done",
    label: countsLabel(review),
    detail: total > 0 ? `Đã quyết định ${review.decided_count}/${total}` : null,
    warning: illegalRejectedText(review.illegal_rejected),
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
