// Chạy: npm test (node --test; Node 24 chạy thẳng TypeScript)
import assert from "node:assert/strict";
import { test } from "node:test";

import { HOME_PATH, isPublicPath, loginPath, safeNextPath } from "./paths.ts";

test("chỉ trang đăng nhập mở được khi chưa đăng nhập", () => {
  assert.equal(isPublicPath("/login"), true);
  assert.equal(isPublicPath("/contracts"), false);
  assert.equal(isPublicPath("/users"), false);
  assert.equal(isPublicPath("/"), false);
  assert.equal(isPublicPath("/login/khac"), false);
});

test("giữ đường dẫn trong trang, kể cả tham số", () => {
  assert.equal(safeNextPath("/users"), "/users");
  assert.equal(safeNextPath("/contracts/5?tab=rui-ro#dieu-9"), "/contracts/5?tab=rui-ro#dieu-9");
});

test("không chuyển hướng ra trang web khác (open redirect)", () => {
  for (const raw of [
    "https://trang-khac.example",
    "//trang-khac.example",
    "/\\trang-khac.example",
    "\\\\trang-khac.example",
    "/\t/trang-khac.example",
    "/\n/trang-khac.example",
    "javascript:alert(1)",
    "trang-khac.example",
    "",
    null,
    undefined,
  ]) {
    assert.equal(safeNextPath(raw), HOME_PATH, `next=${JSON.stringify(raw)}`);
  }
});

test("không quay lại chính trang đăng nhập", () => {
  assert.equal(safeNextPath("/login"), HOME_PATH);
  assert.equal(safeNextPath("/login?next=/users"), HOME_PATH);
});

test("đường dẫn trang đăng nhập kèm trang cần quay lại", () => {
  assert.equal(loginPath("/users"), "/login?next=%2Fusers");
  assert.equal(loginPath("/contracts/5?tab=a"), "/login?next=%2Fcontracts%2F5%3Ftab%3Da");
  // Trang chủ thì không cần ?next=
  assert.equal(loginPath(HOME_PATH), "/login");
  assert.equal(loginPath("/"), "/login");
  assert.equal(loginPath(null), "/login");
  assert.equal(loginPath("//trang-khac.example"), "/login");
});
