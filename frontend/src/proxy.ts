/**
 * Kiểm tra nhanh trước mỗi trang: chưa có cookie phiên → chuyển tới /login?next=… ngay, không dựng
 * trang. Chỉ xem cookie CÓ hay không (không hỏi backend): cookie hết hạn vẫn lọt qua đây và bị chặn
 * ở src/lib/server/session.ts.
 *
 * Không chạy cho `/api/*`: những request đó đi thẳng tới backend qua app/api/[...path] (backend tự
 * kiểm tra quyền). Nếu proxy chạy cho `/api/*`, Next.js còn đệm thân request trong bộ nhớ và cắt ở
 * 10 MB — hỏng upload hợp đồng 20 MB.
 */
import { NextResponse, type NextRequest } from "next/server";

import { isPublicPath, loginPath, PATH_HEADER, SESSION_COOKIE } from "@/lib/auth/paths";

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const current = pathname + search;

  if (!isPublicPath(pathname) && !request.cookies.has(SESSION_COOKIE)) {
    return NextResponse.redirect(new URL(loginPath(current), request.url));
  }

  // Cho Server Components biết trang đang mở (requireUser dùng khi phiên hết hạn giữa chừng).
  const headers = new Headers(request.headers);
  headers.set(PATH_HEADER, current);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: [
    // Mọi trang, trừ /api/*, file tĩnh của Next.js và file có đuôi (icon, ảnh…)
    "/((?!api(?:/|$)|_next/static|_next/image|.*\\.[a-zA-Z0-9]+$).*)",
  ],
};
