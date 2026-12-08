// Bảng màu tối khai báo hai lần trong globals.css (theo hệ điều hành / ép bằng class `dark`).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const css = readFileSync(new URL("./globals.css", import.meta.url), "utf8");

function declarations(block: string): string[] {
  return block
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.startsWith("--") || line.startsWith("color-scheme"))
    .sort();
}

function blockAfter(marker: string): string {
  const start = css.indexOf(marker);
  assert.notEqual(start, -1, `không thấy ${marker}`);
  return css.slice(start, css.indexOf("}", start));
}

test("hai khối màu tối giống hệt nhau", () => {
  const byOs = declarations(blockAfter("@media (prefers-color-scheme: dark) {\n  :root {"));
  const forced = declarations(blockAfter("\n.dark {"));
  assert.ok(byOs.length > 20);
  assert.deepEqual(forced, byOs);
});

test("màu tối khai báo đủ mọi biến của màu sáng", () => {
  // --radius không đổi theo sáng / tối; --chart-* chưa dùng (chưa có biểu đồ), dùng chung màu sáng
  const names = (lines: string[]) =>
    lines
      .map((line) => line.split(":")[0])
      .filter((name) => name !== "--radius" && !name?.startsWith("--chart-"));
  const light = names(declarations(blockAfter(":root {\n  color-scheme: light;")));
  const dark = names(declarations(blockAfter("\n.dark {")));
  assert.deepEqual(dark, light);
});
