import assert from "node:assert/strict";
import { test } from "node:test";

import { loginErrorMessage } from "./login-error.ts";

test("dùng câu của backend cho sai mật khẩu (kèm cách xử lý) và tạm khóa", () => {
  const wrong = { detail: "Email hoặc mật khẩu không đúng" };
  assert.equal(
    loginErrorMessage(401, wrong),
    "Email hoặc mật khẩu không đúng. Kiểm tra lại; quên mật khẩu thì nhờ quản trị đặt lại.",
  );
  const locked = { detail: "Đăng nhập sai quá nhiều lần, tài khoản tạm khóa. Thử lại sau 15 phút." };
  assert.equal(loginErrorMessage(429, locked), locked.detail);
});

test("lỗi máy chủ và dữ liệu thiếu có câu riêng", () => {
  assert.match(loginErrorMessage(500, "Internal Server Error"), /Máy chủ đang lỗi/);
  assert.match(loginErrorMessage(503, null), /Máy chủ đang lỗi/);
  assert.equal(loginErrorMessage(422, { detail: [{ msg: "Field required" }] }), "Nhập email và mật khẩu.");
});
