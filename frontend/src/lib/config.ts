/**
 * Cấu hình đọc từ biến môi trường — chỉ dùng ở server (next.config.ts, Server Components, proxy).
 *
 * `LCA_API_ORIGIN`: địa chỉ backend FastAPI, không có `/` ở cuối.
 *   - Trên máy: mặc định `http://127.0.0.1:8000` (`fastapi dev`). Dùng 127.0.0.1 thay cho
 *     `localhost`: trên Windows `localhost` thử IPv6 trước, chậm ~2 giây mỗi lần gọi.
 *   - Trên Vercel: URL Cloud Run, vd `https://legal-agent-api-….run.app`.
 */
export const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";

export function apiOrigin(env: Record<string, string | undefined> = process.env): string {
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
