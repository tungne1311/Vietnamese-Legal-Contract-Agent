/**
 * Lỗi trả về từ API. Tách khỏi client.ts để test được bằng `node --test` (không phụ thuộc
 * openapi-fetch); client.ts xuất lại cả hai.
 */

/** Lỗi trả về từ API: mã HTTP + câu báo lỗi tiếng Việt của backend (`detail`). */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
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
