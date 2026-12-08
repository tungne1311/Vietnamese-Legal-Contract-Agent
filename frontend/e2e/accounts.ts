import path from "node:path";

/**
 * Tài khoản của máy chủ thử (backend/tests/e2e_server.py) — chỉ tồn tại trong database tạm của lần
 * chạy test, không phải tài khoản thật.
 */
export const SPECIALIST = "chuyenvien@e2e.example";
export const MANAGER = "truongphong@e2e.example";
export const PASSWORD = "mat-khau-e2e-123456";

/** Hợp đồng thử HD-DV-03, máy chủ thử ghi ra khi khởi động. */
export const CONTRACT_FILE = path.join(import.meta.dirname, ".fixtures", "HD-DV-03.docx");
