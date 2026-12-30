import assert from "node:assert/strict";
import { test } from "node:test";

import { canPropose, defaultStatus, libraryNote, parseStatus, sortClauses } from "./library.ts";

const brief = { id: 5, review_note: null, retire_note: null };

test("trạng thái trong kho ghi kèm lý do từ chối / ngừng dùng", () => {
  assert.equal(libraryNote({ ...brief, status: "cho_duyet" }), "Đã đề nghị đưa vào kho, chờ trưởng phòng duyệt");
  assert.equal(libraryNote({ ...brief, status: "da_duyet" }), "Đã vào kho điều khoản ưa dùng");
  assert.equal(
    libraryNote({ ...brief, status: "tu_choi", review_note: "Mức phạt riêng của đối tác này" }),
    "Trưởng phòng không đưa vào kho: Mức phạt riêng của đối tác này",
  );
  assert.equal(
    libraryNote({ ...brief, status: "ngung_dung", retire_note: "Luật mới" }),
    "Đã vào kho, nay ngừng dùng: Luật mới",
  );
});

test("chỉ người đã sửa câu, chưa đề nghị, mới thấy nút đề nghị", () => {
  const edited = { action: "sua_chap_nhan", decided_by: 3, preferred_clause: null } as const;
  assert.equal(canPropose(edited, 3), true);
  assert.equal(canPropose(edited, null), false); // không phải chuyên viên phụ trách
  assert.equal(canPropose(edited, 4), false); // người khác sửa
  assert.equal(canPropose({ ...edited, action: "chap_nhan" }, 3), false); // không sửa gì
  assert.equal(canPropose({ ...edited, preferred_clause: { ...brief, status: "tu_choi" } }, 3), false);
  assert.equal(canPropose(null, 3), false);
});

test("bộ lọc trạng thái: giá trị lạ như chưa chọn; mặc định theo vai trò", () => {
  assert.equal(parseStatus("cho_duyet"), "cho_duyet");
  assert.equal(parseStatus(["ngung_dung", "da_duyet"]), "ngung_dung");
  assert.equal(parseStatus("tat_ca"), "tat_ca");
  assert.equal(parseStatus("khac"), undefined);
  assert.equal(parseStatus("constructor"), undefined);
  assert.equal(parseStatus(undefined), undefined);
  assert.equal(defaultStatus(true), "cho_duyet");
  assert.equal(defaultStatus(false), "da_duyet");
});

test("xem tất cả: chờ duyệt lên đầu, cùng trạng thái giữ thứ tự", () => {
  const clauses = [
    { id: 1, status: "ngung_dung" },
    { id: 2, status: "da_duyet" },
    { id: 3, status: "cho_duyet" },
    { id: 4, status: "tu_choi" },
    { id: 5, status: "da_duyet" },
  ] as const;
  assert.deepEqual(
    sortClauses(clauses).map((clause) => clause.id),
    [3, 2, 5, 4, 1],
  );
});
