import assert from "node:assert/strict";
import { test } from "node:test";

import { canOpen, navItemsFor } from "./roles.ts";

test("thanh điều hướng theo vai trò", () => {
  assert.deepEqual(
    navItemsFor("chuyen_vien").map((item) => item.href),
    ["/contracts", "/drafts", "/preferred-clauses"],
  );
  assert.deepEqual(
    navItemsFor("truong_phong").map((item) => item.href),
    ["/contracts", "/drafts", "/preferred-clauses", "/checklist-notes", "/audit", "/users"],
  );
});

test("chỉ trưởng phòng mở được trang tài khoản, nhật ký chung và ghi chú checklist", () => {
  assert.equal(canOpen("truong_phong", "/users"), true);
  assert.equal(canOpen("chuyen_vien", "/users"), false);
  assert.equal(canOpen("chuyen_vien", "/users/3"), false);
  assert.equal(canOpen("truong_phong", "/audit"), true);
  assert.equal(canOpen("chuyen_vien", "/audit"), false);
  // ghi chú áp dụng của checklist (việc 6.2): trưởng phòng viết
  assert.equal(canOpen("truong_phong", "/checklist-notes"), true);
  assert.equal(canOpen("chuyen_vien", "/checklist-notes"), false);
  // nhật ký một hợp đồng thuộc mục "Hợp đồng": ai thấy hợp đồng thì xem được
  assert.equal(canOpen("chuyen_vien", "/contracts/5/audit"), true);
});

test("trang con thuộc mục cha; tiền tố trùng tên không tính", () => {
  assert.equal(canOpen("chuyen_vien", "/contracts"), true);
  assert.equal(canOpen("chuyen_vien", "/contracts/5/versions/1"), true);
  // "/usersx" không thuộc mục "/users"
  assert.equal(canOpen("chuyen_vien", "/usersx"), true);
});
