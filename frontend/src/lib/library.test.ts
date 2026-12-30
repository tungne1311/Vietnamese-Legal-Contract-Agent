import assert from "node:assert/strict";
import { test } from "node:test";

import {
  canPropose,
  clauseAnchor,
  defaultStatus,
  kindOptions,
  libraryHref,
  libraryNote,
  lineage,
  parseQuery,
  parseStatus,
  revisionChanged,
  similarityLabel,
  sortClauses,
} from "./library.ts";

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

test("ô tìm: bỏ khoảng trắng, rỗng như không tìm, giữ bộ lọc trên địa chỉ", () => {
  assert.equal(parseQuery("  phạt chậm "), "phạt chậm");
  assert.equal(parseQuery(["bảo mật", "khác"]), "bảo mật");
  assert.equal(parseQuery("   "), undefined);
  assert.equal(parseQuery(undefined), undefined);
  assert.equal(parseQuery("x".repeat(300))?.length, 200);
  assert.equal(libraryHref("da_duyet"), "/preferred-clauses?status=da_duyet");
  assert.equal(libraryHref("tat_ca", "phạt 8%"), "/preferred-clauses?status=tat_ca&q=ph%E1%BA%A1t+8%25");
});

test("lịch sử điều khoản: bản sửa, gộp", () => {
  const plain = { replaces_id: null, replaced_by_id: null, merged_into_id: null, merged_ids: [] };
  assert.deepEqual(lineage(plain), []);
  assert.deepEqual(lineage({ ...plain, replaces_id: 4, merged_ids: [9, 7] }), [
    { label: "Bản sửa của", ids: [4] },
    { label: "Gộp từ", ids: [7, 9] },
  ]);
  assert.deepEqual(lineage({ ...plain, replaced_by_id: 12 }), [{ label: "Đã thay bằng bản sửa", ids: [12] }]);
  assert.deepEqual(lineage({ ...plain, merged_into_id: 3 }), [{ label: "Đã gộp vào", ids: [3] }]);
  assert.equal(clauseAnchor(12), "clause-12");
  assert.equal(similarityLabel(0.916), "giống 92%");
});

test("sửa điều khoản: loại chọn được theo loại hợp đồng, phải đổi gì đó", () => {
  const kinds = [
    { code: "phat_vi_pham", name: "Phạt vi phạm", contract_types: ["mua_ban_hang_hoa", "dich_vu"] },
    { code: "ld_thu_viec", name: "Thử việc", contract_types: ["lao_dong"] },
  ] as const;
  assert.deepEqual(
    kindOptions(kinds as never, "dich_vu").map((kind) => kind.code),
    ["phat_vi_pham"],
  );
  const clause = { title: "Phạt vi phạm", body: "Bên B chịu phạt 8%.", clause_type: "phat_vi_pham" };
  const same = { title: "phạt  vi phạm ", body: "Bên B chịu\nphạt 8%.", clauseType: "phat_vi_pham" };
  assert.equal(revisionChanged(clause, same), false);
  assert.equal(revisionChanged(clause, { ...same, body: "Bên B chịu phạt 5%." }), true);
  assert.equal(revisionChanged(clause, { ...same, clauseType: "bao_mat" }), true);
});
