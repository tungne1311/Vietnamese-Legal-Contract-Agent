import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Kết quả và báo cáo của test đầu-cuối (Playwright) — sinh ra mỗi lần chạy
    "e2e/.report/**",
    "e2e/.results/**",
    "e2e/.fixtures/**",
    // Sinh tự động từ backend/openapi.json
    "src/lib/api/schema.d.ts",
  ]),
]);
