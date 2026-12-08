/**
 * Client gọi API backend. Kiểu dữ liệu lấy từ `schema.d.ts` — file SINH TỰ ĐỘNG từ
 * backend/openapi.json bằng `npm run gen:api`, không sửa tay (docs/api-client.md).
 *
 * Giao diện gọi API qua cùng tên miền: `/api/*` được giao diện chuyển tới API (quyết định 8
 * trong docs/sprint-plan.md), nên cookie phiên đăng nhập (httpOnly, SameSite=Lax) tự đi kèm.
 *
 * Ví dụ:
 *   const { data, error } = await api.GET("/contracts/{contract_id}", {
 *     params: { path: { contract_id: 1 } },
 *   });
 *   if (data) data.versions[0]?.read_status; // "da_doc" | "can_dong_y_ocr" | "dang_doc" | "loi_doc"
 */
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type { components, paths };

/** Các model của API: `Schemas["ContractDetail"]`, `Schemas["FindingOut"]`… */
export type Schemas = components["schemas"];

export { ApiError, errorMessage } from "./errors";

/** Tiền tố đường dẫn tới backend: `/api/*` của giao diện chuyển tiếp tới API (app/api/[...path]). */
export const API_BASE = "/api";

/**
 * Trình duyệt: `createApiClient()` — gọi `/api/*`, cookie phiên tự đi kèm.
 * Server Components: `serverApi()` trong src/lib/server/session.ts — gọi thẳng backend, kèm phiên
 * của người đang xem trang.
 */
export function createApiClient(baseUrl: string = API_BASE, headers?: Record<string, string>) {
  return createClient<paths>({ baseUrl, credentials: "include", headers });
}

export const api = createApiClient();
