/**
 * Đọc luồng tiến độ rà soát (Server-Sent Events) của `POST …/reviews` — docs/review-api.md.
 *
 * Không dùng `EventSource` của trình duyệt: nó chỉ gửi GET và không gửi thân yêu cầu. Ở đây dùng
 * `fetch` + đọc luồng. Mỗi sự kiện là một dòng `data: {json}`, trường `type` cho biết loại; kiểu
 * của từng loại sinh từ OpenAPI (RunEvent, StepEvent, DoneEvent, ErrorEvent).
 *
 * Ví dụ:
 *   for await (const event of streamReview(1, 1)) {
 *     if (event.type === "step") setProgress(event.label, event.status);
 *     if (event.type === "done") router.push(`/reviews/${event.run_id}`);
 *   }
 */
import { API_BASE, ApiError, errorMessage, type paths, type Schemas } from "./client";
import { takeEvents } from "./sse";

export type ReviewEvent =
  | Schemas["RunEvent"]
  | Schemas["StepEvent"]
  | Schemas["DoneEvent"]
  | Schemas["ErrorEvent"];

export type ReviewRequest = Schemas["ReviewRequest"];

// `satisfies`: backend đổi đường dẫn này thì `npm run typecheck` báo lỗi ngay
const REVIEW_PATH = "/contracts/{contract_id}/versions/{version_no}/reviews" satisfies keyof paths;

export interface StreamReviewOptions {
  /** `{ x_party: "A" | "B" }` khi hệ thống không tự nhận ra X là bên nào. */
  body?: ReviewRequest;
  baseUrl?: string;
  /** Hủy việc đọc luồng (vd rời trang). Lần rà soát trên máy chủ vẫn chạy nốt và lưu kết quả. */
  signal?: AbortSignal;
}

export async function* streamReview(
  contractId: number,
  versionNo: number,
  options: StreamReviewOptions = {},
): AsyncGenerator<ReviewEvent, void, undefined> {
  const path = REVIEW_PATH.replace("{contract_id}", String(contractId)).replace(
    "{version_no}",
    String(versionNo),
  );
  const response = await fetch(`${options.baseUrl ?? API_BASE}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(options.body ?? {}),
    signal: options.signal ?? null,
  });
  if (!response.ok || response.body === null) {
    // 404 / 409 / 429 / 503 trả trước khi luồng mở — kèm câu báo lỗi tiếng Việt
    const body: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, errorMessage(response.status, body));
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const { events, rest } = takeEvents<ReviewEvent>(buffer + value);
    buffer = rest;
    yield* events;
  }
}
