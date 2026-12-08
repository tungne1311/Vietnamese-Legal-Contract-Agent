/**
 * Cấu hình đọc từ biến môi trường lúc chạy — chỉ dùng ở server (Route Handler, Server Components,
 * proxy). Không đọc lúc build, nên một image dùng được cho mọi môi trường.
 */
type Env = Record<string, string | undefined>;

/**
 * `LCA_API_ORIGIN`: địa chỉ backend FastAPI, không có `/` ở cuối.
 *   - Trên máy: mặc định `http://127.0.0.1:8000` (`fastapi dev`). Dùng 127.0.0.1 thay cho
 *     `localhost`: trên Windows `localhost` thử IPv6 trước, chậm ~2 giây mỗi lần gọi.
 *   - Trên Cloud Run: URL của service API.
 */
export const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";

export function apiOrigin(env: Env = process.env): string {
  const value = env.LCA_API_ORIGIN?.trim() || DEFAULT_API_ORIGIN;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new Error(`LCA_API_ORIGIN không phải URL hợp lệ: ${value}`);
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error(`LCA_API_ORIGIN phải bắt đầu bằng http:// hoặc https://: ${value}`);
  }
  if (url.pathname !== "/" || url.search || url.hash) {
    throw new Error(`LCA_API_ORIGIN chỉ gồm giao thức, tên máy và cổng (không có đường dẫn): ${value}`);
  }
  return url.origin;
}

/**
 * `LCA_TRUSTED_PROXY_HOPS`: số proxy phía trước giao diện thêm IP vào X-Forwarded-For — 0 trên máy
 * (không lấy được IP thật, không gửi cho backend), 1 trên Cloud Run.
 */
export function trustedProxyHops(env: Env = process.env): number {
  const value = env.LCA_TRUSTED_PROXY_HOPS?.trim();
  if (!value) return 0;
  const hops = Number(value);
  if (!Number.isInteger(hops) || hops < 0) {
    throw new Error(`LCA_TRUSTED_PROXY_HOPS phải là số nguyên ≥ 0: ${value}`);
  }
  return hops;
}

/**
 * `LCA_TRUSTED_PROXY_SECRET`: mã bí mật dùng chung với backend (cùng một secret). Có mã thì giao
 * diện báo backend IP thật của người dùng — docs/auth.md. Trống trên máy.
 */
export function trustedProxySecret(env: Env = process.env): string | null {
  const value = env.LCA_TRUSTED_PROXY_SECRET?.trim();
  if (!value) return null;
  if (value.length < 32) throw new Error("LCA_TRUSTED_PROXY_SECRET phải dài ít nhất 32 ký tự");
  return value;
}
