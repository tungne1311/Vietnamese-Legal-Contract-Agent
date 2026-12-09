import type { NextConfig } from "next";

/**
 * Header bảo mật cho mọi trang và `/api/*` (việc 4.5) — docs/security.md.
 * CSP chỉ khóa những gì không ảnh hưởng tới script của Next.js: không cho trang khác nhúng (chống
 * clickjacking), không đổi `<base>`, form chỉ gửi về chính trang, không plugin.
 */
const SECURITY_HEADERS = [
  {
    key: "Content-Security-Policy",
    value: "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
  },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Không dùng no-referrer: khi đó trình duyệt gửi "Origin: null" và proxy /api chặn nhầm mọi POST
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  // Cloud Run chỉ phục vụ HTTPS; trình duyệt bỏ qua header này khi chạy http trên máy
  { key: "Strict-Transport-Security", value: "max-age=31536000" },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Image Docker gọn: chỉ chép server.js và các gói thật sự dùng (frontend/Dockerfile).
  output: "standalone",
  // /api/* đi qua src/app/api/[...path]/route.ts (không dùng rewrites) — docs/frontend.md.
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }];
  },
};

export default nextConfig;
