/**
 * Nhãn tiếng Việt cho các giá trị của API — dùng chung cho giao diện.
 *
 * Kiểu `Record<…>` bắt buộc có nhãn cho MỌI giá trị trong OpenAPI: backend thêm một trạng thái mới
 * (vd thêm `dang_doc` cho bản scan) mà quên thêm nhãn ở đây thì `npm run typecheck` báo lỗi.
 */
import type { Schemas } from "./client";
import type { ReviewEvent } from "./review-stream";

type Values<T extends string | null> = Exclude<T, null>;

export const ROLE_LABELS: Record<Schemas["CurrentUser"]["role"], string> = {
  chuyen_vien: "Chuyên viên pháp chế",
  truong_phong: "Trưởng phòng",
};

export const CONTRACT_STATUS_LABELS: Record<Schemas["ContractSummary"]["status"], string> = {
  // Trước khi trình trưởng phòng; "đang rà soát" dễ nhầm với lần rà soát đang chạy
  dang_ra_soat: "Chưa trình",
  da_trinh: "Đã trình",
  da_duyet: "Đã duyệt",
  tra_lai: "Trả lại",
};

export const APPROVAL_ACTION_LABELS: Record<Schemas["ApprovalOut"]["action"], string> = {
  trinh: "trình trưởng phòng",
  duyet: "duyệt",
  tra_lai: "trả lại",
};

export const READ_STATUS_LABELS: Record<Schemas["VersionInfo"]["read_status"], string> = {
  da_doc: "Đã đọc",
  can_dong_y_ocr: "Bản scan — cần đồng ý gửi OCR",
  dang_doc: "Đang đọc bản scan",
  loi_doc: "Đọc lỗi",
};

export const RUN_STATUS_LABELS: Record<Schemas["ReviewSummary"]["status"], string> = {
  dang_chay: "Đang rà soát",
  xong: "Xong",
  loi: "Lỗi",
};

export const SEVERITY_LABELS: Record<Values<Schemas["FindingOut"]["severity"]>, string> = {
  cao: "Cao",
  trung_binh: "Trung bình",
  thap: "Thấp",
};

export const OUTCOME_LABELS: Record<Schemas["FindingOut"]["outcome"], string> = {
  finding: "Rủi ro",
  needs_review: "Cần xem xét",
};

export const DECISION_LABELS: Record<Schemas["DecisionOut"]["action"], string> = {
  chap_nhan: "Chấp nhận",
  tu_choi: "Từ chối",
  sua_chap_nhan: "Sửa rồi chấp nhận",
};

export const PROPOSAL_KIND_LABELS: Record<Schemas["ProposalOut"]["kind"], string> = {
  thay: "Sửa câu",
  chen: "Chèn điều khoản",
};

/** Tình trạng một văn bản viện dẫn ở phần "Căn cứ" (việc 5.4). */
export const BASIS_STATUS_LABELS: Record<Schemas["LegalBasisOut"]["status"], string> = {
  con_hieu_luc: "Còn hiệu lực",
  het_hieu_luc_mot_phan: "Hết hiệu lực một phần",
  het_hieu_luc: "Hết hiệu lực",
  sai_so_hieu: "Số hiệu không khớp tên",
  chua_co: "Chưa có trong danh mục",
  khong_ro: "Không ghi số hiệu, năm",
};

/** Một dòng mô tả cho mỗi sự kiện rà soát. Thêm loại sự kiện mới mà quên xử lý → lỗi biên dịch. */
export function describeReviewEvent(event: ReviewEvent): string {
  switch (event.type) {
    case "run":
      return `Bắt đầu lần rà soát #${event.run_id}`;
    case "step":
      return `${event.label} — ${event.status === "bat_dau" ? "đang làm" : "xong"}`;
    case "done":
      return `Xong: ${event.findings} rủi ro${event.illegal > 0 ? ` (${event.illegal} trái luật)` : ""}, ${event.needs_review} cần xem xét`;
    case "error":
      return event.message;
  }
}
