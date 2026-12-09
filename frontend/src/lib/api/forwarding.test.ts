import assert from "node:assert/strict";
import { test } from "node:test";

import {
  clientIpFrom,
  crossSiteWrite,
  MAX_REQUEST_BYTES,
  requestHeadersForBackend,
  responseHeadersForBrowser,
  tooLarge,
  upstreamUrl,
} from "./forwarding.ts";

test("chặn yêu cầu thay đổi dữ liệu gửi từ trang khác (CSRF)", () => {
  const from = (headers: Record<string, string>) => new Headers({ host: "app.example", ...headers });
  // Cùng trang
  assert.equal(crossSiteWrite("POST", from({ origin: "https://app.example", "sec-fetch-site": "same-origin" })), false);
  assert.equal(crossSiteWrite("DELETE", from({ origin: "http://app.example" })), false);
  // Trang khác, kể cả tên miền con cùng gốc
  assert.equal(crossSiteWrite("POST", from({ origin: "https://evil.example", "sec-fetch-site": "cross-site" })), true);
  assert.equal(crossSiteWrite("POST", from({ origin: "https://evil.example" })), true);
  assert.equal(crossSiteWrite("PUT", from({ origin: "https://a.app.example", "sec-fetch-site": "same-site" })), true);
  assert.equal(crossSiteWrite("PATCH", from({ origin: "null" })), true);
  // Chỉ đọc: không chặn (trình duyệt không cho trang khác đọc phản hồi — không có CORS)
  assert.equal(crossSiteWrite("GET", from({ origin: "https://evil.example", "sec-fetch-site": "cross-site" })), false);
  // Không phải trình duyệt (không có Origin): backend tự kiểm tra phiên
  assert.equal(crossSiteWrite("POST", from({})), false);
});

test("chặn trước thân request lớn hơn giới hạn upload của backend", () => {
  assert.equal(tooLarge(String(20 * 1024 * 1024)), false); // đúng 20 MB vẫn được
  assert.equal(tooLarge(String(MAX_REQUEST_BYTES)), false);
  assert.equal(tooLarge(String(MAX_REQUEST_BYTES + 1)), true);
  assert.equal(tooLarge(null), false); // không có độ dài: để backend kiểm
  assert.equal(tooLarge("khong-phai-so"), false);
});

const ORIGIN = "https://legal-agent-api.example.run.app";

test("IP người dùng: phần tử thứ `hops` tính từ cuối X-Forwarded-For", () => {
  // Người gửi tự điền 6.6.6.6; Cloud Run thêm IP thật 1.1.1.1
  assert.equal(clientIpFrom("6.6.6.6, 1.1.1.1", 1), "1.1.1.1");
  assert.equal(clientIpFrom("1.1.1.1", 1), "1.1.1.1");
  assert.equal(clientIpFrom("6.6.6.6, 1.1.1.1, 2.2.2.2", 2), "1.1.1.1");
  // Trên máy (hops = 0), thiếu header, thiếu phần tử → không đoán
  assert.equal(clientIpFrom("1.1.1.1", 0), null);
  assert.equal(clientIpFrom(null, 1), null);
  assert.equal(clientIpFrom("1.1.1.1", 2), null);
});

test("URL backend luôn nằm trên địa chỉ backend", () => {
  assert.equal(
    upstreamUrl(ORIGIN, ["contracts", "5", "versions", "1", "reviews"], "?x=1").href,
    `${ORIGIN}/contracts/5/versions/1/reviews?x=1`,
  );
  // Đoạn đường dẫn lạ không đưa request ra ngoài
  assert.equal(upstreamUrl(ORIGIN, ["..", "..", "auth", "me"], "").origin, ORIGIN);
  assert.equal(upstreamUrl(ORIGIN, ["//trang-khac.example", "x"], "").origin, ORIGIN);
  assert.equal(upstreamUrl(ORIGIN, ["a b", "c?d"], "").pathname, "/a%20b/c%3Fd");
});

test("trình duyệt không tự điền được IP hay mã bí mật", () => {
  const incoming = new Headers({
    cookie: "lca_session=abc",
    "content-type": "application/json",
    host: "giao-dien.example",
    "accept-encoding": "gzip",
    connection: "keep-alive",
    "x-forwarded-for": "6.6.6.6",
    "x-lca-client-ip": "6.6.6.6",
    "x-lca-proxy-secret": "doan-thu",
  });
  const plain = requestHeadersForBackend(incoming, null);
  assert.equal(plain.get("cookie"), "lca_session=abc");
  assert.equal(plain.get("content-type"), "application/json");
  for (const name of ["host", "accept-encoding", "connection", "x-forwarded-for", "x-lca-client-ip", "x-lca-proxy-secret"]) {
    assert.equal(plain.get(name), null, name);
  }
  const trusted = requestHeadersForBackend(incoming, { ip: "1.1.1.1", secret: "m".repeat(40) });
  assert.equal(trusted.get("x-lca-client-ip"), "1.1.1.1");
  assert.equal(trusted.get("x-lca-proxy-secret"), "m".repeat(40));
});

test("giữ từng cookie, đổi địa chỉ chuyển hướng, cấm nén luồng SSE", () => {
  const upstream = new Headers();
  upstream.append("set-cookie", "lca_session=abc; HttpOnly; Path=/");
  upstream.append("set-cookie", "khac=1; Path=/");
  upstream.set("location", `${ORIGIN}/contracts/`);
  upstream.set("content-encoding", "gzip");
  upstream.set("transfer-encoding", "chunked");
  const headers = responseHeadersForBrowser(upstream, ORIGIN);
  assert.deepEqual(headers.getSetCookie(), ["lca_session=abc; HttpOnly; Path=/", "khac=1; Path=/"]);
  assert.equal(headers.get("location"), "/api/contracts/");
  assert.equal(headers.get("content-encoding"), null);
  assert.equal(headers.get("transfer-encoding"), null);

  const sse = responseHeadersForBrowser(new Headers({ "content-type": "text/event-stream; charset=utf-8" }), ORIGIN);
  assert.equal(sse.get("cache-control"), "no-cache, no-transform");
  assert.equal(sse.get("x-accel-buffering"), "no");
});
