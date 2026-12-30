/**
 * Trang nào vai trò nào được mở. Một nơi duy nhất: thanh điều hướng lọc theo bảng này, và trang
 * gọi `requireAccess(đường dẫn)` (src/lib/server/session.ts) cũng tra bảng này.
 *
 * Đây chỉ là lớp giao diện (ẩn mục, báo "không có quyền"). Quyền thật nằm ở backend: mọi endpoint
 * tự kiểm tra vai trò, gọi sai vai trò trả 403 (docs/auth.md).
 */
import type { Schemas } from "../api/client.ts";

export type Role = Schemas["CurrentUser"]["role"];

export type NavItem = {
  href: string;
  label: string;
  roles: readonly Role[];
  // Trang con của một mục trên thanh điều hướng chính (vd "Kho điều khoản" thuộc "Bộ nhớ", việc 6.5):
  // không hiện trên thanh chính, hiện trên thanh con của mục đó
  section?: string;
};

const BOTH: readonly Role[] = ["chuyen_vien", "truong_phong"];
export const MEMORY_PATH = "/memory";

export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/contracts", label: "Hợp đồng", roles: BOTH },
  { href: "/drafts", label: "Soạn dự thảo", roles: BOTH },
  { href: MEMORY_PATH, label: "Bộ nhớ", roles: BOTH },
  { href: "/preferred-clauses", label: "Kho điều khoản", roles: BOTH, section: MEMORY_PATH },
  { href: "/checklist-notes", label: "Ghi chú checklist", roles: ["truong_phong"], section: MEMORY_PATH },
  { href: "/audit", label: "Nhật ký", roles: ["truong_phong"] },
  { href: "/users", label: "Tài khoản", roles: ["truong_phong"] },
];

/** Mục trên thanh điều hướng chính; `also`: trang con làm mục đó sáng lên. */
export function navItemsFor(role: Role): (NavItem & { also: string[] })[] {
  return NAV_ITEMS.filter((item) => item.section === undefined && item.roles.includes(role)).map((item) => ({
    ...item,
    also: NAV_ITEMS.filter((child) => child.section === item.href).map((child) => child.href),
  }));
}

/** Thanh con của một mục (vd "Bộ nhớ"): chính mục đó rồi các trang con vai trò này mở được. */
export function sectionItemsFor(role: Role, section: string): NavItem[] {
  return NAV_ITEMS.filter(
    (item) => (item.href === section || item.section === section) && item.roles.includes(role),
  );
}

function matches(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Mục điều hướng chứa đường dẫn này (vd `/contracts/5` thuộc mục `/contracts`). */
export function navItemFor(pathname: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => matches(pathname, item.href));
}

/** Vai trò được mở đường dẫn này. Trang không có trong bảng: mọi người đã đăng nhập. */
export function canOpen(role: Role, pathname: string): boolean {
  const item = navItemFor(pathname);
  return item === undefined || item.roles.includes(role);
}
