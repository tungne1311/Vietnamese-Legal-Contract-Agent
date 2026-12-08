/**
 * Đường dẫn và tên cookie dùng chung cho proxy, Server Components và form đăng nhập.
 * Không phụ thuộc Next.js để test được bằng `node --test`.
 */

/** Tên cookie phiên đăng nhập — phải trùng backend (`backend/src/legal_agent/api/auth.py`). */
export const SESSION_COOKIE = "lca_session";

export const LOGIN_PATH = "/login";
/** Trang mở ra sau khi đăng nhập (khi không có `?next=`). */
export const HOME_PATH = "/contracts";

/**
 * Header proxy gắn vào request để Server Components biết đường dẫn đang mở — dùng khi phiên hết
 * hạn giữa chừng, đưa người dùng về đúng trang đó sau khi đăng nhập lại. Proxy luôn ghi đè header
 * này, nên trình duyệt không tự đặt được.
 */
export const PATH_HEADER = "x-lca-path";

/** Trang mở được khi chưa đăng nhập. */
export function isPublicPath(pathname: string): boolean {
  return pathname === LOGIN_PATH;
}

const BASE = "http://lca.invalid";

/**
 * Đường dẫn an toàn để chuyển tới sau khi đăng nhập. Chỉ nhận đường dẫn trong chính trang web:
 * `?next=//trang-khac.example` hay `?next=https://…` sẽ bị bỏ (chống chuyển hướng ra ngoài —
 * open redirect), thay bằng trang chủ.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return HOME_PATH;
  }
  // Trình duyệt bỏ tab, xuống dòng trong URL: "/\t/trang-khac.example" thành "//trang-khac.example"
  if (/[\u0000-\u001f\u007f]/.test(raw)) return HOME_PATH;
  let url: URL;
  try {
    url = new URL(raw, BASE);
  } catch {
    return HOME_PATH;
  }
  if (url.origin !== BASE || url.pathname === LOGIN_PATH || url.pathname === "/") return HOME_PATH;
  return url.pathname + url.search + url.hash;
}

/** Trang đăng nhập, kèm `?next=` để quay lại trang đang mở. */
export function loginPath(next?: string | null): string {
  const target = safeNextPath(next);
  return target === HOME_PATH ? LOGIN_PATH : `${LOGIN_PATH}?next=${encodeURIComponent(target)}`;
}
