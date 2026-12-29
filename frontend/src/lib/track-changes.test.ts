import assert from "node:assert/strict";
import { test } from "node:test";

import type { Schemas } from "./api/client.ts";
import { decidedText, draftText, originalText, trackChanges } from "./track-changes.ts";

type Finding = Schemas["FindingOut"];

test("so theo từng từ: chỉ đánh dấu phần đổi", () => {
  assert.deepEqual(
    trackChanges(
      "Bên vi phạm phải chịu phạt 12% giá trị phần nghĩa vụ bị vi phạm.",
      "Bên vi phạm phải chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm.",
    ),
    [
      { kind: "same", text: "Bên vi phạm phải chịu phạt " },
      { kind: "delete", text: "12" },
      { kind: "insert", text: "8" },
      { kind: "same", text: "% giá trị phần nghĩa vụ bị vi phạm." },
    ],
  );
  // Thêm một từ có dấu tiếng Việt
  assert.deepEqual(trackChanges("Bên B được giao việc", "Bên B không được giao việc"), [
    { kind: "same", text: "Bên B " },
    { kind: "insert", text: "không " },
    { kind: "same", text: "được giao việc" },
  ]);
});

test("câu viết lại nhiều: gộp thành cụm xóa rồi cụm thêm, không xen kẽ từng chữ", () => {
  const changes = trackChanges(
    "10.2. Bên B cam kết sử dụng dữ liệu nêu tại khoản 10.1 đúng mục đích và được lưu giữ bản sao.",
    "10.2. Bên B chỉ xử lý dữ liệu cá nhân nêu tại khoản 10.1 để phát triển, kiểm thử và được lưu giữ bản sao.",
  );
  assert.deepEqual(
    changes.filter((c) => c.kind !== "same").map((c) => [c.kind, c.text.trim()]),
    [
      // "dữ liệu" (2 chữ) kẹp giữa hai chỗ sửa được gộp vào cụm sửa
      ["delete", "cam kết sử dụng dữ liệu"],
      ["insert", "chỉ xử lý dữ liệu cá nhân"],
      ["delete", "đúng mục đích"],
      ["insert", "để phát triển, kiểm thử"],
    ],
  );
  // Ghép lại các phần giữ nguyên + phần thêm thì ra đúng câu mới
  assert.equal(
    changes.filter((c) => c.kind !== "delete").map((c) => c.text).join(""),
    "10.2. Bên B chỉ xử lý dữ liệu cá nhân nêu tại khoản 10.1 để phát triển, kiểm thử và được lưu giữ bản sao.",
  );
});

test("gần như viết lại cả câu thì xóa cả câu cũ, thêm cả câu mới", () => {
  assert.deepEqual(trackChanges("Bên B được tự chọn nhà thầu phụ.", "Mọi việc giao lại phải có chấp thuận của Bên A."), [
    { kind: "delete", text: "Bên B được tự chọn nhà thầu phụ." },
    { kind: "insert", text: "Mọi việc giao lại phải có chấp thuận của Bên A." },
  ]);
});

test("không có câu cũ (chèn điều khoản) thì cả câu là phần thêm", () => {
  assert.deepEqual(trackChanges(null, "Điều 12. Bất khả kháng"), [
    { kind: "insert", text: "Điều 12. Bất khả kháng" },
  ]);
  assert.deepEqual(trackChanges("  ", "Câu mới"), [{ kind: "insert", text: "Câu mới" }]);
});

function finding(overrides: Partial<Finding>): Finding {
  return {
    id: 1,
    position: 0,
    item: "MB-06",
    question: null,
    clause_type: null,
    clause_type_label: null,
    article: "9",
    outcome: "finding",
    method: "rule",
    severity: "cao",
    risk_kind: "bat_loi",
    explanation: "",
    quote: "phạt 12%",
    legal_basis: [],
    citations: [],
    fix: null,
    proposal: { kind: "thay", before: "Phạt 12% giá trị.", after: "Phạt 8% giá trị.", note: null },
    decision: null,
    carried_from: null,
    ...overrides,
  };
}

function decision(action: "chap_nhan" | "tu_choi" | "sua_chap_nhan", edited: string | null = null) {
  return {
    id: 1,
    finding_id: 1,
    action,
    reason: action === "tu_choi" ? "Đã thương lượng" : null,
    edited_text: edited,
    decided_by: 1,
    decided_by_name: "Chuyên viên",
    created_at: "2026-12-08T10:00:00Z",
    carried_from_id: null,
  };
}

test("câu gốc, câu sẽ vào hợp đồng và nội dung soạn sẵn theo quyết định", () => {
  const replace = finding({});
  assert.equal(originalText(replace), "Phạt 12% giá trị.");
  assert.equal(originalText(finding({ proposal: { kind: "chen", before: null, after: "Điều mới", note: null } })), null);
  assert.equal(originalText(finding({ proposal: null })), "phạt 12%");

  assert.equal(decidedText(replace), null); // chưa quyết định: hợp đồng giữ nguyên
  assert.equal(decidedText(finding({ decision: decision("chap_nhan") })), "Phạt 8% giá trị.");
  assert.equal(decidedText(finding({ decision: decision("tu_choi") })), null);
  assert.equal(decidedText(finding({ decision: decision("sua_chap_nhan", "Phạt 8% phần vi phạm.") })), "Phạt 8% phần vi phạm.");

  assert.equal(draftText(replace), "Phạt 8% giá trị.");
  assert.equal(draftText(finding({ decision: decision("sua_chap_nhan", "Bản đã sửa") })), "Bản đã sửa");
  assert.equal(draftText(finding({ proposal: null })), "phạt 12%");
  assert.equal(draftText(finding({ proposal: null, quote: null })), "");
});
