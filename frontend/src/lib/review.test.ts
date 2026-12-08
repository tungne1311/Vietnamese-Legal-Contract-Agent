import assert from "node:assert/strict";
import { test } from "node:test";

import { anchorFor, articleLabel, locateQuote, sortFindings, type Finding } from "./review.ts";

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
