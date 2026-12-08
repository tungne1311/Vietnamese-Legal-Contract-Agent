import assert from "node:assert/strict";
import { test } from "node:test";

import {
  anchorFor,
  articleLabel,
  insertAfter,
  isInsertion,
  locateQuote,
  sortFindings,
  type Finding,
} from "./review.ts";

test("vị trí chèn điều khoản còn thiếu", () => {
  const articles = ["1", "2", "19", "20", "21"];
  assert.equal(insertAfter("Điều 20A. Bất khả kháng\n…", articles), "20"); // Điều bổ sung → sau Điều 20
  assert.equal(insertAfter("điều 20a. Bất khả kháng", articles), "20");
  assert.equal(insertAfter("Điều 22. Bảo mật", articles), "21"); // Điều mới cuối → sau Điều 21
  assert.equal(insertAfter("Điều 20. Phạt vi phạm", articles), "19");
  // Không đánh số, hoặc số không có trong hợp đồng → cuối phần các Điều
  assert.equal(insertAfter("Bên B có nghĩa vụ bảo mật …", articles), "21");
  assert.equal(insertAfter("Điều 40. Khác", articles), "21");
  assert.equal(insertAfter(null, articles), "21");
  assert.equal(insertAfter("Điều 5. X", []), null);
});

test("neo và tên của Điều / phụ lục", () => {
  assert.equal(anchorFor("15"), "dieu-15");
  assert.equal(anchorFor("86a"), "dieu-86a");
  assert.equal(anchorFor("PL2"), "phu-luc-2");
  assert.equal(anchorFor(null), null);
  assert.equal(articleLabel("15"), "Điều 15");
  assert.equal(articleLabel("PL1"), "Phụ lục 1");
  assert.equal(articleLabel(null), "Toàn hợp đồng");
});

function finding(id: number, overrides: Partial<Finding>): Finding {
  return {
    id,
    position: id,
    item: "DV-01",
    question: null,
    clause_type: null,
    clause_type_label: null,
    article: "1",
    outcome: "finding",
    method: "llm",
    severity: "trung_binh",
    explanation: "",
    quote: null,
    legal_basis: [],
    citations: [],
    fix: null,
    proposal: null,
    decision: null,
    ...overrides,
  };
}

test("rủi ro thiếu điều khoản và đề xuất chèn là phần chèn", () => {
  assert.equal(isInsertion(finding(1, { method: "missing", article: null })), true);
  assert.equal(
    isInsertion(finding(2, { proposal: { kind: "chen", before: null, after: "Điều 9A. …", note: null } })),
    true,
  );
  assert.equal(isInsertion(finding(3, {})), false);
});

test("rủi ro trước cần xem xét, mức độ cao trước, rồi theo thứ tự của Agent", () => {
  const sorted = sortFindings([
    finding(1, { outcome: "needs_review", severity: "cao" }),
    finding(2, { severity: "thap" }),
    finding(3, { severity: "cao" }),
    finding(4, { severity: "trung_binh" }),
    finding(5, { severity: "cao" }),
  ]);
  assert.deepEqual(
    sorted.map((f) => f.id),
    [3, 5, 4, 2, 1],
  );
});

test("tìm đoạn trích qua nhiều text node, bỏ qua khác biệt khoảng trắng", () => {
  const segments = ["15.2. ", "Bên B được giao một phần\n  công việc", " (bao gồm trực ca đêm) cho nhà thầu phụ."];
  const found = locateQuote(segments, "Bên B được giao một phần công việc (bao gồm trực ca đêm)");
  assert.deepEqual(found, {
    start: { segment: 1, offset: 0 },
    end: { segment: 2, offset: " (bao gồm trực ca đêm)".length },
  });
});

test("không thấy cả câu thì thử phần đầu; không có thì null", () => {
  const segments = ["Tổng trách nhiệm bồi thường của mỗi Bên theo Hợp đồng không vượt quá 30% giá trị Hợp đồng."];
  const quote =
    "Tổng trách nhiệm bồi thường của mỗi Bên theo Hợp đồng không vượt quá 30% giá trị Hợp đồng, trừ trường hợp cố ý.";
  const found = locateQuote(segments, quote);
  assert.ok(found);
  // 60 ký tự đầu của đoạn trích (bỏ dấu cách cuối) được tô
  assert.equal(
    segments[0]?.slice(found.start.offset, found.end.offset),
    "Tổng trách nhiệm bồi thường của mỗi Bên theo Hợp đồng không",
  );
  assert.equal(locateQuote(segments, "Câu không có trong hợp đồng"), null);
  assert.equal(locateQuote(segments, "   "), null);
});
