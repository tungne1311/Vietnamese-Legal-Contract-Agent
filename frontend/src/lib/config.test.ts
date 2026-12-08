import assert from "node:assert/strict";
import { test } from "node:test";

import { apiOrigin, DEFAULT_API_ORIGIN } from "./config.ts";

test("mặc định gọi backend trên máy", () => {
  assert.equal(apiOrigin({}), DEFAULT_API_ORIGIN);
  assert.equal(apiOrigin({ LCA_API_ORIGIN: "  " }), DEFAULT_API_ORIGIN);
});

test("bỏ dấu / ở cuối", () => {
  assert.equal(
    apiOrigin({ LCA_API_ORIGIN: "https://legal-agent-api.example.run.app/" }),
    "https://legal-agent-api.example.run.app",
  );
});

test("báo lỗi rõ khi cấu hình sai", () => {
  assert.throws(() => apiOrigin({ LCA_API_ORIGIN: "legal-agent-api" }), /không phải URL/);
  assert.throws(() => apiOrigin({ LCA_API_ORIGIN: "ftp://may-chu.example" }), /http/);
  assert.throws(() => apiOrigin({ LCA_API_ORIGIN: "https://may-chu.example/api" }), /đường dẫn/);
});
