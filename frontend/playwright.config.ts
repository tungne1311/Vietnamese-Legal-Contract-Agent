/**
 * Test đầu-cuối (việc 3.7): giao diện bản production + API thật với LLM giả — docs/frontend.md.
 *
 *   npx playwright install chromium   # một lần
 *   npm run test:e2e
 *
 * Cần PostgreSQL (docker compose up -d postgres) và venv của backend (backend/.venv).
 */
import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

const API_PORT = 8001;
const WEB_PORT = 3100;

// Python trong venv của backend; đổi bằng E2E_PYTHON
const python =
  process.env.E2E_PYTHON ??
  path.join(".venv", process.platform === "win32" ? "Scripts" : "bin", process.platform === "win32" ? "python.exe" : "python");

export default defineConfig({
  testDir: "e2e",
  // Các bước dùng chung một database (đăng nhập → tải lên → rà soát → quyết định), chạy lần lượt
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  reporter: [["list"], ["html", { open: "never", outputFolder: "e2e/.report" }]],
  outputDir: "e2e/.results",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    locale: "vi-VN",
    timezoneId: "Asia/Ho_Chi_Minh",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      // API thật + LLM giả + database tạm (backend/tests/e2e_server.py)
      command: `"${python}" tests/e2e_server.py`,
      cwd: path.join("..", "backend"),
      url: `http://127.0.0.1:${API_PORT}/health`,
      env: { E2E_API_PORT: String(API_PORT) },
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      // Đúng bản chạy trên Cloud Run: build standalone rồi `node server.js`
      command: "npm run build && node e2e/start-web.mjs",
      url: `http://localhost:${WEB_PORT}/login`,
      env: { PORT: String(WEB_PORT), LCA_API_ORIGIN: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: !process.env.CI,
      timeout: 300_000,
    },
  ],
});
