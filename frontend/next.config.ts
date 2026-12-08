import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Image Docker gọn: chỉ chép server.js và các gói thật sự dùng (frontend/Dockerfile).
  output: "standalone",
  // /api/* đi qua src/app/api/[...path]/route.ts (không dùng rewrites) — docs/frontend.md.
};

export default nextConfig;
