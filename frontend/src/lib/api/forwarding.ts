/**
 * Chuyển tiếp `/api/*` của trình duyệt tới backend (src/app/api/[...path]/route.ts). Các hàm ở đây
 * không phụ thuộc Next.js để test được bằng `node --test`.
 *
 * Vì sao không dùng `rewrites` của Next.js: rewrites cắt request im lặng quá 30 giây, đọc địa chỉ
 * backend lúc build, và không gửi kèm được IP thật của người dùng cho backend — docs/frontend.md.
 */

/** Header giao diện gửi cho backend — phải trùng backend/src/legal_agent/api/ratelimit.py. */
export const CLIENT_IP_HEADER = "x-lca-client-ip";
export const PROXY_SECRET_HEADER = "x-lca-proxy-secret";

/**
 * Thân request lớn nhất backend nhận: upload hợp đồng 20 MB + phần đầu/cuối multipart
 * (UPLOAD_BODY_LIMIT trong backend/src/legal_agent/api/contracts.py). Lớn hơn thì trả 413 ngay:
 * gửi tiếp thì backend đóng kết nối giữa chừng và người dùng chỉ thấy "không kết nối được".
 */
export const MAX_UPLOAD_MB = 20;
export const MAX_REQUEST_BYTES = MAX_UPLOAD_MB * 1024 * 1024 + 64 * 1024;

export function tooLarge(contentLength: string | null): boolean {
  const size = Number(contentLength);
  return contentLength !== null && Number.isFinite(size) && size > MAX_REQUEST_BYTES;
}

/** Header chỉ có nghĩa cho một chặng kết nối (RFC 9110 §7.6.1), không chuyển tiếp. */
const HOP_BY_HOP = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "proxy-connection",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
];

const DROP_FROM_BROWSER = new Set([
  ...HOP_BY_HOP,
  "host",
  // Backend trả nguyên văn; fetch của Node tự giải nén nên nếu backend nén thì header sẽ sai.
  "accept-encoding",
  // Trình duyệt tự điền được → không chuyển tiếp; IP thật đi qua CLIENT_IP_HEADER kèm mã bí mật.
  CLIENT_IP_HEADER,
  PROXY_SECRET_HEADER,
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-forwarded-port",
  "x-real-ip",
  "forwarded",
]);

const DROP_FROM_BACKEND = new Set([...HOP_BY_HOP, "content-encoding"]);

/**
 * IP người dùng từ X-Forwarded-For: phần tử thứ `hops` tính từ cuối (mỗi proxy thêm một phần tử
 * vào cuối; phần bên trái do người gửi tự điền được). `hops` = 0 hoặc thiếu phần tử → null.
 */
export function clientIpFrom(forwardedFor: string | null, hops: number): string | null {
  if (hops <= 0 || !forwardedFor) return null;
  const parts = forwardedFor
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
  return parts.length >= hops ? (parts[parts.length - hops] ?? null) : null;
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/**
 * Yêu cầu thay đổi dữ liệu gửi từ trang web khác (CSRF, việc 4.5 — docs/security.md) → chặn.
 * Cookie phiên đã là SameSite=Lax (trang khác không gửi kèm được khi POST); đây là lớp thứ hai.
 *
 * Trình duyệt luôn gửi `Sec-Fetch-Site` và `Origin` với POST / PUT / PATCH / DELETE. Không có
 * `Origin` (script, curl): không phải trình duyệt, không mang cookie của người dùng → cho qua,
 * backend kiểm tra phiên như thường. `host`: tên miền người dùng đang mở (header Host).
 */
export function crossSiteWrite(method: string, headers: Headers): boolean {
  if (SAFE_METHODS.has(method.toUpperCase())) return false;
  const site = headers.get("sec-fetch-site");
  if (site === "cross-site" || site === "same-site") return true;
  const origin = headers.get("origin");
  if (origin === null) return false;
  try {
    return new URL(origin).host !== headers.get("host");
  } catch {
    return true; // "null" (trang sandbox, file://) hoặc giá trị lạ
  }
}

/** URL backend cho `/api/<path>?<search>`; luôn nằm trên `origin`, mỗi đoạn được mã hóa lại. */
export function upstreamUrl(origin: string, path: readonly string[], search: string): URL {
  const url = new URL(origin);
  url.pathname = `/${path.map((segment) => encodeURIComponent(segment)).join("/")}`;
  url.search = search;
  return url;
}

export function requestHeadersForBackend(
  incoming: Headers,
  forwardedClient: { ip: string; secret: string } | null,
): Headers {
  const headers = new Headers();
  incoming.forEach((value, name) => {
    if (!DROP_FROM_BROWSER.has(name)) headers.set(name, value);
  });
  if (forwardedClient) {
    headers.set(CLIENT_IP_HEADER, forwardedClient.ip);
    headers.set(PROXY_SECRET_HEADER, forwardedClient.secret);
  }
  return headers;
}

export function responseHeadersForBrowser(upstream: Headers, origin: string): Headers {
  const headers = new Headers();
  // Không dùng forEach cho set-cookie: phải giữ từng cookie riêng.
  for (const cookie of upstream.getSetCookie()) headers.append("set-cookie", cookie);
  upstream.forEach((value, name) => {
    if (name === "set-cookie" || DROP_FROM_BACKEND.has(name)) return;
    headers.set(name, value);
  });
  // Chuyển hướng của backend (vd thêm "/" cuối) trỏ về địa chỉ backend → đổi thành /api/…
  const location = headers.get("location");
  if (location?.startsWith(`${origin}/`)) {
    headers.set("location", `/api${location.slice(origin.length)}`);
  }
  // Luồng tiến độ rà soát (SSE): cấm nén / giữ lại, để từng sự kiện tới trình duyệt ngay.
  if (headers.get("content-type")?.startsWith("text/event-stream")) {
    headers.set("cache-control", "no-cache, no-transform");
    headers.set("x-accel-buffering", "no");
  }
  return headers;
}
