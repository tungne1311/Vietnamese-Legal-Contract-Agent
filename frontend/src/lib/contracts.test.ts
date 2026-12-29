import assert from "node:assert/strict";
import { test } from "node:test";

import {
  checkFile,
  countsLabel,
  hasWorkInProgress,
  illegalRejectedText,
  reviewState,
  type ContractSummary,
  type ReviewSummary,
} from "./contracts.ts";

const MB = 1024 * 1024;

test("chỉ nhận .docx / .pdf đến 20 MB, báo rõ cách sửa", () => {
  assert.equal(checkFile({ name: "HD-DV-01.docx", size: 44_000 }), null);
  assert.equal(checkFile({ name: "Ban Scan.PDF", size: 20 * MB }), null);
  assert.match(checkFile({ name: "cu.doc", size: 1000 }) ?? "", /lưu lại thành \.docx/);
  assert.match(checkFile({ name: "anh.png", size: 1000 }) ?? "", /\.docx hoặc \.pdf/);
  assert.equal(checkFile({ name: "rong.pdf", size: 0 }), "File rỗng.");
  assert.equal(checkFile({ name: "lon.pdf", size: 20 * MB + 1 }), "File lớn hơn 20 MB.");
});

function review(overrides: Partial<ReviewSummary>): ReviewSummary {
  return {
    id: 1,
    contract_id: 1,
    version_no: 1,
    status: "xong",
    current_step: null,
    current_step_label: null,
    started_by: 1,
    started_at: "2026-12-08T07:00:00Z",
    finished_at: "2026-12-08T07:03:00Z",
    llm_model: "claude-haiku-5-5",
    cost_usd: 0.03,
    finding_count: 0,
    needs_review_count: 0,
    illegal_count: 0,
    illegal_rejected: 0,
    decided_count: 0,
    decision_counts: { chap_nhan: 0, tu_choi: 0, sua_chap_nhan: 0, chua_quyet_dinh: 0 },
    errors: [],
    reuse: null,
    ...overrides,
  };
}

test("mô tả lần rà soát gần nhất", () => {
  assert.deepEqual(reviewState(null), { tone: "none", label: "Chưa rà soát", detail: null, warning: null });
  assert.deepEqual(
    reviewState(review({ status: "dang_chay", finished_at: null, current_step: "ask", current_step_label: "Hỏi từng Điều" })),
    { tone: "running", label: "Đang rà soát", detail: "Hỏi từng Điều", warning: null },
  );
  assert.equal(reviewState(review({ status: "loi" })).tone, "error");
  assert.deepEqual(reviewState(review({ finding_count: 6, needs_review_count: 2, decided_count: 3 })), {
    tone: "done",
    label: "6 rủi ro, 2 cần xem xét",
    detail: "Đã quyết định 3/8",
    warning: null,
  });
  assert.equal(reviewState(review({ finding_count: 4 })).label, "4 rủi ro");
  assert.deepEqual(reviewState(review({})), { tone: "done", label: "Không thấy rủi ro", detail: null, warning: null });
});

test("cảnh báo trái luật: đếm riêng, báo khi bị từ chối (việc 5.3)", () => {
  assert.equal(countsLabel(review({ finding_count: 6, illegal_count: 2, needs_review_count: 1 })), "6 rủi ro (2 trái luật), 1 cần xem xét");
  assert.equal(countsLabel(review({ finding_count: 3 })), "3 rủi ro");
  assert.equal(countsLabel(review({ needs_review_count: 2 })), "0 rủi ro, 2 cần xem xét");
  assert.equal(illegalRejectedText(0), null);
  const state = reviewState(review({ finding_count: 2, illegal_count: 1, illegal_rejected: 1, decided_count: 2 }));
  assert.equal(state.label, "2 rủi ro (1 trái luật)");
  assert.equal(state.warning, "Đã từ chối 1 cảnh báo trái luật");
});

test("tự tải lại khi còn rà soát hoặc đọc bản scan đang chạy", () => {
  const base = { latest_version: { read_status: "da_doc" }, latest_review: null } as unknown as ContractSummary;
  assert.equal(hasWorkInProgress([base]), false);
  assert.equal(hasWorkInProgress([{ ...base, latest_review: review({ status: "dang_chay" }) }]), true);
  assert.equal(
    hasWorkInProgress([{ ...base, latest_version: { ...base.latest_version, read_status: "dang_doc" } }]),
    true,
  );
});
