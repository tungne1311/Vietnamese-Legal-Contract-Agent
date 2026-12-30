import assert from "node:assert/strict";
import { test } from "node:test";

import {
  appliedSummary,
  currentApproval,
  decisionSummary,
  isEditable,
  queueOrder,
  splitVersions,
  submitBlocker,
  type Approval,
} from "./approvals.ts";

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

test("màn rà soát hiện bản được trình; bản đã duyệt đi kèm bản đó", () => {
  const upload = { version_no: 1, origin: "upload", parent_version_no: null } as const;
  const approved = { version_no: 2, origin: "ap_dung", parent_version_no: 1 } as const;
  assert.deepEqual(splitVersions([upload]), { reviewed: upload, approved: null });
  assert.deepEqual(splitVersions([approved, upload]), { reviewed: upload, approved });
  // Tải lên bản mới sau khi duyệt: bản đã duyệt cũ không thuộc bản mới
  const newer = { version_no: 3, origin: "upload", parent_version_no: null } as const;
  assert.deepEqual(splitVersions([upload, approved, newer]), { reviewed: newer, approved: null });
  assert.deepEqual(splitVersions([]), { reviewed: null, approved: null });
  // Dự thảo soạn từ mẫu (việc 6.4) cũng là bản được rà soát
  const draft = { version_no: 1, origin: "du_thao", parent_version_no: null } as const;
  const approvedDraft = { version_no: 2, origin: "ap_dung", parent_version_no: 1 } as const;
  assert.deepEqual(splitVersions([draft, approvedDraft]), { reviewed: draft, approved: approvedDraft });
});

test("tóm tắt bản đã duyệt", () => {
  const change = (kind: "thay" | "chen", article: string, applied = true) => ({
    finding_id: 1,
    item: "X",
    kind,
    article,
    applied,
    note: applied ? null : "Trùng chỗ",
  });
  assert.equal(
    appliedSummary([change("thay", "5"), change("chen", "7"), change("thay", "9"), change("thay", "2", false)]),
    "Gồm 3 thay đổi đã chấp nhận: sửa 2 chỗ, chèn 1 điều khoản (Điều 7).",
  );
  assert.equal(appliedSummary([change("chen", "2a"), change("chen", "21")]), "Gồm 2 thay đổi đã chấp nhận: chèn 2 điều khoản (Điều 2a, Điều 21).");
  assert.equal(appliedSummary([]), "Không có thay đổi nào đưa vào văn bản — nội dung giữ nguyên bản đã trình.");
});
