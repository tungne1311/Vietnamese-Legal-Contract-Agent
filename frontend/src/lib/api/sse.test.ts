// Chạy: npm test (node --test; Node 24 chạy thẳng TypeScript)
import assert from "node:assert/strict";
import { test } from "node:test";

import { takeEvents } from "./sse.ts";

type Event = { type: string; [key: string]: unknown };

test("tách các sự kiện trọn vẹn, bỏ dòng ping", () => {
  const stream =
    'data: {"type":"run","run_id":1}\n\n' +
    ": ping\n\n" +
    'data: {"type":"step","step":"plan","status":"xong"}\n\n';
  const { events, rest } = takeEvents<Event>(stream);
  assert.deepEqual(
    events.map((e) => e.type),
    ["run", "step"],
  );
  assert.equal(rest, "");
});

test("giữ lại sự kiện còn dở cho lần đọc sau", () => {
  const first = takeEvents<Event>('data: {"type":"run","run_id":1}\n\ndata: {"type":"do');
  assert.deepEqual(first.events, [{ type: "run", run_id: 1 }]);
  assert.equal(first.rest, 'data: {"type":"do');
  const second = takeEvents<Event>(first.rest + 'ne","run_id":1}\n\n');
  assert.deepEqual(second.events, [{ type: "done", run_id: 1 }]);
});

test("chấp nhận xuống dòng kiểu Windows và tiếng Việt trong dữ liệu", () => {
  const { events } = takeEvents<Event>(
    'data: {"type":"step","label":"Hỏi LLM theo từng Điều"}\r\n\r\n',
  );
  assert.equal(events[0]?.label, "Hỏi LLM theo từng Điều");
});

test("đúng định dạng FastAPI gửi: mỗi sự kiện một dòng data, ping là dòng ghi chú", () => {
  const { events } = takeEvents<Event>(
    'data: {"type":"run","run_id":7}\n\n: ping\n\ndata: {"type":"error","run_id":7,"message":"Lỗi"}\n\n',
  );
  assert.deepEqual(events, [
    { type: "run", run_id: 7 },
    { type: "error", run_id: 7, message: "Lỗi" },
  ]);
});
