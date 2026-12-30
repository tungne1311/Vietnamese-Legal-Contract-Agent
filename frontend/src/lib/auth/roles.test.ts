import assert from "node:assert/strict";
import { test } from "node:test";

import { canOpen, MEMORY_PATH, navItemsFor, sectionItemsFor } from "./roles.ts";

test("thanh điều hướng theo vai trò", () => {
  assert.deepEqual(
    navItemsFor("chuyen_vien").map((item) => item.href),
    ["/contracts", "/drafts", "/memory"],
  );
  assert.deepEqual(
    navItemsFor("truong_phong").map((item) => item.href),
    ["/contracts", "/drafts", "/memory", "/audit", "/users"],
  );
  // Kho điều khoản, ghi chú checklist thuộc mục "Bộ nhớ" (việc 6.5): làm mục đó sáng lên
  const memory = navItemsFor("chuyen_vien").find((item) => item.href === MEMORY_PATH);
  assert.deepEqual(memory?.also, ["/preferred-clauses", "/checklist-notes"]);
});

test("thanh con của bộ nhớ: ghi chú checklist chỉ trưởng phòng", () => {
  assert.deepEqual(
    sectionItemsFor("chuyen_vien", MEMORY_PATH).map((item) => item.href),
    ["/memory", "/preferred-clauses"],
  );
  assert.deepEqual(
    sectionItemsFor("truong_phong", MEMORY_PATH).map((item) => item.href),
    ["/memory", "/preferred-clauses", "/checklist-notes"],
  );
});

test("chỉ trưởng phòng mở được trang tài khoản, nhật ký chung và ghi chú checklist", () => {
  assert.equal(canOpen("truong_phong", "/users"), true);
  assert.equal(canOpen("chuyen_vien", "/users"), false);
  assert.equal(canOpen("chuyen_vien", "/users/3"), false);
  assert.equal(canOpen("truong_phong", "/audit"), true);
  assert.equal(canOpen("chuyen_vien", "/audit"), false);
  // ghi chú áp dụng của checklist (việc 6.2): trưởng phòng viết — trang con vẫn giữ quyền riêng
  assert.equal(canOpen("truong_phong", "/checklist-notes"), true);
  assert.equal(canOpen("chuyen_vien", "/checklist-notes"), false);
  assert.equal(canOpen("chuyen_vien", "/memory"), true);
  assert.equal(canOpen("chuyen_vien", "/preferred-clauses"), true);
  // nhật ký một hợp đồng thuộc mục "Hợp đồng": ai thấy hợp đồng thì xem được
  assert.equal(canOpen("chuyen_vien", "/contracts/5/audit"), true);
});

test("trang con thuộc mục cha; tiền tố trùng tên không tính", () => {
  assert.equal(canOpen("chuyen_vien", "/contracts"), true);
  assert.equal(canOpen("chuyen_vien", "/contracts/5/versions/1"), true);
  // "/usersx" không thuộc mục "/users"
  assert.equal(canOpen("chuyen_vien", "/usersx"), true);
});
