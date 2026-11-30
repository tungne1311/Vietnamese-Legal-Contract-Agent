/**
 * Tách luồng Server-Sent Events thành các sự kiện JSON — dùng cho `streamReview`.
 *
 * Mỗi sự kiện kết thúc bằng một dòng trống; dữ liệu nằm ở các dòng `data: …`. Dòng bắt đầu bằng
 * `:` là ghi chú (máy chủ gửi `: ping` mỗi 15 giây khi một bước chạy lâu) và được bỏ qua. Dữ liệu
 * có thể đến thành nhiều mảnh cắt ngang một sự kiện: phần còn dở được giữ lại cho lần đọc sau.
 *
 * Không có phụ thuộc lúc chạy — test bằng `node --test` (sse.test.ts).
 */

export function takeEvents<T>(buffer: string): { events: T[]; rest: string } {
  const events: T[] = [];
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    const data = block
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice("data:".length).replace(/^ /, ""))
      .join("\n");
    if (data) events.push(JSON.parse(data) as T);
  }
  return { events, rest };
}
