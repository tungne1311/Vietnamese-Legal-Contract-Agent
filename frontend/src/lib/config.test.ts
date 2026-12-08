import assert from "node:assert/strict";
import { test } from "node:test";

import { apiOrigin, DEFAULT_API_ORIGIN, trustedProxyHops, trustedProxySecret } from "./config.ts";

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

test("số proxy phía trước: mặc định 0, phải là số nguyên không âm", () => {
  assert.equal(trustedProxyHops({}), 0);
  assert.equal(trustedProxyHops({ LCA_TRUSTED_PROXY_HOPS: "1" }), 1);
  assert.throws(() => trustedProxyHops({ LCA_TRUSTED_PROXY_HOPS: "-1" }), /số nguyên/);
  assert.throws(() => trustedProxyHops({ LCA_TRUSTED_PROXY_HOPS: "một" }), /số nguyên/);
});

test("mã bí mật dùng chung với backend: trống trên máy, đủ dài trên cloud", () => {
  assert.equal(trustedProxySecret({}), null);
  assert.equal(trustedProxySecret({ LCA_TRUSTED_PROXY_SECRET: "m".repeat(40) }), "m".repeat(40));
  assert.throws(() => trustedProxySecret({ LCA_TRUSTED_PROXY_SECRET: "ngan" }), /32 ký tự/);
});
