import assert from "node:assert/strict";
import { test } from "node:test";

import { formatBytes, formatDate, formatDateTime, initials } from "./format.ts";

test("dung lượng file kiểu Việt Nam", () => {
  assert.equal(formatBytes(850), "850 B");
  assert.equal(formatBytes(43_785), "42,8 KB");
  assert.equal(formatBytes(2.4 * 1024 * 1024), "2,4 MB");
  assert.equal(formatBytes(20 * 1024 * 1024), "20 MB");
});

test("giờ theo múi giờ Việt Nam", () => {
  // 07:05 UTC = 14:05 giờ Việt Nam
  assert.equal(formatDateTime("2026-12-08T07:05:00Z"), "08/12/2026 14:05");
  // 17:30 UTC đã sang ngày hôm sau ở Việt Nam
  assert.equal(formatDateTime("2026-12-08T17:30:00+00:00"), "09/12/2026 00:30");
});

test("chỉ ngày: mốc giờ theo giờ Việt Nam, chuỗi ngày giữ nguyên", () => {
  assert.equal(formatDate("2026-12-08T17:30:00+00:00"), "09/12/2026");
  assert.equal(formatDate("2026-12-15"), "15/12/2026");
});

test("chuỗi không phải ngày giờ thì giữ nguyên", () => {
  assert.equal(formatDateTime("không rõ"), "không rõ");
  assert.equal(formatDate("không rõ"), "không rõ");
});

test("chữ cái đầu cho ảnh đại diện", () => {
  assert.equal(initials("Nguyễn Văn An"), "NA");
  assert.equal(initials("  Trần   Thị   Ánh  "), "TÁ");
  assert.equal(initials("Minh"), "M");
  assert.equal(initials(""), "?");
  // Bỏ phần trong ngoặc và dấu câu
  assert.equal(initials("Trưởng phòng pháp chế (mẫu)"), "TC");
  assert.equal(initials("Lê \"Bình\" Minh"), "LM");
  assert.equal(initials("(mẫu)"), "?");
});
