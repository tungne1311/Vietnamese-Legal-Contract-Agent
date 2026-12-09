import assert from "node:assert/strict";
import { test } from "node:test";

import { currentApproval, decisionSummary, isEditable, queueOrder, submitBlocker, type Approval } from "./approvals.ts";

test("chỉ sửa được khi chưa trình hoặc bị trả lại", () => {
  assert.equal(isEditable("dang_ra_soat"), true);
  assert.equal(isEditable("tra_lai"), true);
  assert.equal(isEditable("da_trinh"), false);
  assert.equal(isEditable("da_duyet"), false);
});

test("trình được khi đã rà soát xong và quyết định hết mọi đề xuất", () => {
  const decided = { decision: { action: "chap_nhan" } } as never;
  const open = { decision: null };
  assert.equal(submitBlocker({ running: true, findings: [decided] }), "Đang rà soát — chờ xong rồi trình.");
  assert.equal(submitBlocker({ running: false, findings: null }), "Chưa rà soát hợp đồng.");
  assert.equal(submitBlocker({ running: false, findings: [decided, open, open] }), "Còn 2 đề xuất chưa quyết định.");
  assert.equal(submitBlocker({ running: false, findings: [decided, decided] }), null);
  assert.equal(submitBlocker({ running: false, findings: [] }), null); // không có rủi ro nào
});

function approval(id: number, action: Approval["action"], comment: string | null = null): Approval {
  return {
    id,
    contract_id: 1,
    version_no: 1,
    action,
    comment,
    actor_id: 1,
    actor_name: "Người thử",
    created_at: "2026-12-09T03:00:00Z",
  };
}

test("lần chuyển trạng thái hiện hành khớp với trạng thái hợp đồng", () => {
  const history = [approval(1, "trinh"), approval(2, "tra_lai", "Sửa lại Điều 9")];
  assert.equal(currentApproval("tra_lai", history)?.comment, "Sửa lại Điều 9");
  assert.equal(currentApproval("da_trinh", [...history, approval(3, "trinh")])?.id, 3);
  assert.equal(currentApproval("dang_ra_soat", []), null);
  // Lịch sử lệch trạng thái (không nên xảy ra) thì không đoán
  assert.equal(currentApproval("da_duyet", history), null);
});

test("hàng chờ: trình sớm nhất lên trước", () => {
  const item = (id: number, at: string | null) => ({ id, last_approval: at ? { ...approval(id, "trinh"), created_at: at } : null });
  const queue = [item(1, "2026-12-09T05:00:00Z"), item(2, "2026-12-09T03:00:00Z"), item(3, null), item(4, "2026-12-09T03:00:00Z")];
  assert.deepEqual(queueOrder(queue).map((contract) => contract.id), [2, 4, 1, 3]);
});

test("tóm tắt quyết định bỏ loại bằng 0", () => {
  assert.equal(decisionSummary({ chap_nhan: 5, sua_chap_nhan: 1, tu_choi: 2, chua_quyet_dinh: 0 }), "chấp nhận 5, sửa rồi chấp nhận 1, từ chối 2");
  assert.equal(decisionSummary({ chap_nhan: 0, tu_choi: 3 }), "từ chối 3");
  assert.equal(decisionSummary({}), "");
});
