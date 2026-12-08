import assert from "node:assert/strict";
import { test } from "node:test";

import { canOpen, navItemsFor } from "./roles.ts";

test("thanh điều hướng theo vai trò", () => {
  assert.deepEqual(
    navItemsFor("chuyen_vien").map((item) => item.href),
    ["/contracts"],
  );
  assert.deepEqual(
    navItemsFor("truong_phong").map((item) => item.href),
    ["/contracts", "/users"],
  );
});

test("chỉ trưởng phòng mở được trang tài khoản", () => {
  assert.equal(canOpen("truong_phong", "/users"), true);
  assert.equal(canOpen("chuyen_vien", "/users"), false);
  assert.equal(canOpen("chuyen_vien", "/users/3"), false);
});

test("trang con thuộc mục cha; tiền tố trùng tên không tính", () => {
  assert.equal(canOpen("chuyen_vien", "/contracts"), true);
  assert.equal(canOpen("chuyen_vien", "/contracts/5/versions/1"), true);
  // "/usersx" không thuộc mục "/users"
  assert.equal(canOpen("chuyen_vien", "/usersx"), true);
});
