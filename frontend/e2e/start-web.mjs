// Chạy bản build standalone như trong image Docker (frontend/Dockerfile): chép file tĩnh vào cạnh
// server.js rồi `node .next/standalone/server.js`. Dùng cho test đầu-cuối (playwright.config.ts).
import { spawn } from "node:child_process";
import { cpSync, existsSync } from "node:fs";

const standalone = ".next/standalone";
if (!existsSync(`${standalone}/server.js`)) {
  console.error("Chưa có bản build standalone — chạy `npm run build` trước.");
  process.exit(1);
}
cpSync(".next/static", `${standalone}/.next/static`, { recursive: true });

const server = spawn(process.execPath, [`${standalone}/server.js`], {
  stdio: "inherit",
  env: { ...process.env, HOSTNAME: "127.0.0.1", PORT: process.env.PORT ?? "3100" },
});
server.on("exit", (code) => process.exit(code ?? 0));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => server.kill(signal));
