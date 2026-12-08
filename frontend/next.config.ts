import type { NextConfig } from "next";

import { apiOrigin } from "./src/lib/config";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Trình duyệt chỉ gọi `/api/*` trên chính tên miền của giao diện; Next.js chuyển tiếp sang
  // backend FastAPI. Cookie phiên đăng nhập vì thế là cookie cùng tên miền (SameSite=Lax dùng
  // được) — quyết định 8 trong docs/sprint-plan.md, chi tiết ở docs/frontend.md.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin()}/:path*` }];
  },
};

export default nextConfig;
