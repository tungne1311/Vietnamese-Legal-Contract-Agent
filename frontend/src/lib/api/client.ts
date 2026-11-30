/**
 * Client gọi API backend. Kiểu dữ liệu lấy từ `schema.d.ts` — file SINH TỰ ĐỘNG từ
 * backend/openapi.json bằng `npm run gen:api`, không sửa tay (docs/api-client.md).
 *
 * Giao diện gọi API qua cùng tên miền: `/api/*` được Next.js chuyển tới Cloud Run (quyết định 8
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

/** Tiền tố đường dẫn tới backend (Next.js rewrites `/api/*` → Cloud Run). */
export const API_BASE = "/api";

export function createApiClient(baseUrl: string = API_BASE) {
  return createClient<paths>({ baseUrl, credentials: "include" });
}

export const api = createApiClient();

/** Lỗi trả về từ API: mã HTTP + câu báo lỗi tiếng Việt của backend (`detail`). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Lấy câu báo lỗi từ thân phản hồi lỗi của FastAPI: `{"detail": "…"}` hoặc lỗi kiểm tra dữ liệu. */
export function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") return first.msg;
    }
  }
  return `Lỗi ${status}`;
}
