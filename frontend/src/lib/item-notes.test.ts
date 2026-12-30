import assert from "node:assert/strict";
import { test } from "node:test";

import { countsLine, formatRate, matchesFilter, parseFilter, pastNotes, sortFeedback, type ItemNote } from "./item-notes.ts";

const note = (id: number, item: string, active: boolean) => ({ id, item, active }) as ItemNote;

test("bộ lọc từ địa chỉ trang; giá trị lạ thì như chưa chọn", () => {
  assert.equal(parseFilter(undefined), "tu_choi");
  assert.equal(parseFilter("co_ghi_chu"), "co_ghi_chu");
  assert.equal(parseFilter(["tat_ca", "tu_choi"]), "tat_ca");
  assert.equal(parseFilter("toString"), "tu_choi"); // không lấy thuộc tính kế thừa
  assert.equal(parseFilter("khac"), "tu_choi");
});

test("lọc: có từ chối, có ghi chú, tất cả", () => {
  const rejected = { tu_choi: 2, findings: 3, note: null };
  const noted = { tu_choi: 0, findings: 0, note: note(1, "CH-13", true) };
  assert.deepEqual(
    [rejected, noted].map((item) => [matchesFilter(item, "tu_choi"), matchesFilter(item, "co_ghi_chu")]),
    [
      [true, false],
      [false, true],
    ],
  );
  assert.ok(matchesFilter({ tu_choi: 0, findings: 0, note: null }, "tat_ca"));
});

test("bị từ chối nhiều lên đầu, rồi nhiều đề xuất; bằng nhau giữ thứ tự checklist", () => {
  const items = [
    { id: "CH-02", tu_choi: 1, findings: 2, note: null },
    { id: "CH-05", tu_choi: 3, findings: 3, note: null },
    { id: "CH-07", tu_choi: 1, findings: 9, note: null },
    { id: "CH-09", tu_choi: 1, findings: 2, note: null },
  ];
  assert.deepEqual(
    sortFeedback(items).map((item) => item.id),
    ["CH-05", "CH-07", "CH-02", "CH-09"],
  );
});

test("tỷ lệ chấp nhận dạng phần trăm kèm số; chưa quyết định thì không có", () => {
  assert.equal(formatRate({ decided: 5, accepted: 2, rate: 0.4 }), "40% (2/5)");
  assert.equal(formatRate({ decided: 3, accepted: 2, rate: 2 / 3 }), "67% (2/3)");
  assert.equal(formatRate({ decided: 0, accepted: 0, rate: null }), null);
});

test("dòng số đếm bỏ phần bằng 0", () => {
  assert.equal(
    countsLine({ findings: 5, chap_nhan: 2, sua_chap_nhan: 1, tu_choi: 2, undecided: 0 }),
    "5 đề xuất · 2 chấp nhận · 1 sửa rồi chấp nhận · 2 từ chối",
  );
  assert.equal(countsLine({ findings: 0, chap_nhan: 0, sua_chap_nhan: 0, tu_choi: 0, undecided: 0 }), "0 đề xuất");
  assert.equal(
    countsLine({ findings: 2, chap_nhan: 0, sua_chap_nhan: 0, tu_choi: 0, undecided: 2 }),
    "2 đề xuất · 2 chưa quyết định",
  );
});

test("các bản đã thôi dùng gom theo item, giữ thứ tự mới trước", () => {
  const past = pastNotes([note(9, "CH-13", true), note(8, "CH-13", false), note(7, "CH-05", false), note(5, "CH-13", false)]);
  assert.deepEqual(
    [...past].map(([item, notes]) => [item, notes.map((n) => n.id)]),
    [
      ["CH-13", [8, 5]],
      ["CH-05", [7]],
    ],
  );
});
