import assert from "node:assert/strict";
import { test } from "node:test";

import { carriedLabel, reuseProgress, reuseSummary, type Reuse, type ReuseInfo } from "./rereview.ts";

const REUSED: Reuse = {
  base_version_no: 1,
  full_reason: null,
  message: null,
  parts_reused: 21,
  parts_total: 22,
  questions_skipped: 80,
  findings_carried: 2,
  decisions_carried: 2,
};
const REMOVED = "Bản mới bỏ Điều 20 so với phiên bản 1 — câu trả lời ở các phần khác có thể đã dựa vào phần này";

test("dòng kết quả: dùng lại bao nhiêu phần, giữ bao nhiêu quyết định", () => {
  assert.equal(
    reuseSummary(REUSED),
    "Dùng lại kết quả phiên bản 1 cho 21/22 phần không đổi, giữ 2 quyết định.",
  );
  assert.equal(
    reuseSummary({ ...REUSED, decisions_carried: 0 }),
    "Dùng lại kết quả phiên bản 1 cho 21/22 phần không đổi.",
  );
});

test("dòng kết quả: vì sao rà soát toàn bộ", () => {
  const full = { ...REUSED, full_reason: "bo_phan", message: REMOVED, parts_reused: 0 } as const;
  assert.equal(reuseSummary(full), `Rà soát toàn bộ: b${REMOVED.slice(1)}.`);
});

test("ghi chú tiến độ", () => {
  const info: ReuseInfo = { base_version_no: 1, parts_reused: 21, parts_total: 22, questions_skipped: 80, message: null };
  assert.equal(reuseProgress(info), "Dùng lại 21/22 phần không đổi của phiên bản 1 — bỏ qua 80 câu hỏi");
  assert.equal(
    reuseProgress({ ...info, parts_reused: 22, questions_skipped: 0 }),
    "Dùng lại 22/22 phần không đổi của phiên bản 1",
  );
  assert.equal(reuseProgress({ ...info, parts_reused: 0, message: REMOVED }), `Rà soát toàn bộ: b${REMOVED.slice(1)}`);
});

test("đề xuất giữ từ phiên bản trước, kèm số Điều cũ khi đã đánh số lại", () => {
  assert.equal(carriedLabel({ article: "17", carried_from: null }), null);
  assert.equal(
    carriedLabel({ article: "17", carried_from: { finding_id: 5, version_no: 1, article: "17" } }),
    "Giữ từ phiên bản 1",
  );
  assert.equal(
    carriedLabel({ article: "18", carried_from: { finding_id: 5, version_no: 2, article: "17" } }),
    "Giữ từ phiên bản 2, khi đó là Điều 17",
  );
  assert.equal(
    carriedLabel({ article: "PL2", carried_from: { finding_id: 5, version_no: 1, article: "PL1" } }),
    "Giữ từ phiên bản 1, khi đó là Phụ lục 1",
  );
  // rủi ro "thiếu" không có Điều: không ghi gì thêm
  assert.equal(
    carriedLabel({ article: null, carried_from: { finding_id: 6, version_no: 1, article: null } }),
    "Giữ từ phiên bản 1",
  );
});
