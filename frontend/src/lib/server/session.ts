/**
 * Lớp truy cập dữ liệu phía server (Data Access Layer): mọi kiểm tra đăng nhập, vai trò của giao
 * diện đi qua đây. Chỉ chạy ở server — `server-only` làm build lỗi nếu Client Component import.
 *
 * Phiên đăng nhập do backend quản lý (bảng `user_sessions`, docs/auth.md). Giao diện không tự giải
 * mã gì: hỏi backend `GET /auth/me` với token trong cookie. Proxy (src/proxy.ts) chỉ kiểm tra có
 * cookie hay không, để chuyển nhanh về trang đăng nhập.
 */
import "server-only";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { createApiClient, type Schemas } from "@/lib/api/client";
import { loginPath, PATH_HEADER, SESSION_COOKIE } from "@/lib/auth/paths";
import { canOpen } from "@/lib/auth/roles";
import { apiOrigin } from "@/lib/config";

export type CurrentUser = Schemas["CurrentUser"];

async function sessionToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}

/**
 * Client gọi thẳng backend từ server (không qua `/api` rewrites), kèm token phiên của người đang
 * xem trang dưới dạng `Authorization: Bearer` — backend nhận cả cookie lẫn Bearer.
 */
export async function serverApi() {
  const token = await sessionToken();
  return createApiClient(apiOrigin(), token ? { Authorization: `Bearer ${token}` } : undefined);
}

/**
 * Người đang đăng nhập, hoặc `null` nếu chưa đăng nhập / phiên hết hạn / bị thu hồi.
 * `cache`: gọi nhiều lần trong một lần dựng trang (layout + page) chỉ hỏi backend một lần.
 * Backend không trả lời được → ném lỗi (error.tsx hiện "không tải được trang").
 */
export const getCurrentUser = cache(async (): Promise<CurrentUser | null> => {
  if (!(await sessionToken())) return null;
  const { data, response } = await (await serverApi()).GET("/auth/me", { cache: "no-store" });
  if (response.status === 401) return null;
  if (!data) throw new Error(`GET /auth/me trả mã ${response.status}`);
  return data;
});

/** Người đang đăng nhập; chưa đăng nhập thì chuyển tới trang đăng nhập (kèm trang đang mở). */
export async function requireUser(): Promise<CurrentUser> {
  const user = await getCurrentUser();
  if (!user) redirect(loginPath((await headers()).get(PATH_HEADER)));
  return user;
}

/**
 * Kiểm tra vai trò cho trang `pathname` theo bảng src/lib/auth/roles.ts. Sai vai trò thì trang hiện
 * "không có quyền" (`allowed: false`) thay vì nội dung.
 */
export async function requireAccess(
  pathname: string,
): Promise<{ user: CurrentUser; allowed: boolean }> {
  const user = await requireUser();
  return { user, allowed: canOpen(user.role, pathname) };
}
