/** Câu báo lỗi khi đăng nhập không thành công, theo mã HTTP của `POST /auth/login`. */
import { errorMessage } from "../api/errors.ts";

export const NETWORK_ERROR = "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.";

export const WRONG_CREDENTIALS_HINT = "Kiểm tra lại; quên mật khẩu thì nhờ quản trị đặt lại.";

export function loginErrorMessage(status: number, body: unknown): string {
  // 401 sai email / mật khẩu: câu của backend + cách xử lý.
  if (status === 401) return `${errorMessage(status, body)}. ${WRONG_CREDENTIALS_HINT}`;
  // 429 tài khoản tạm khóa hoặc IP bị chặn: câu của backend đã có số phút phải chờ.
  if (status === 429) return errorMessage(status, body);
  if (status === 422) return "Nhập email và mật khẩu.";
  if (status >= 500) return "Máy chủ đang lỗi hoặc chưa chạy. Thử lại sau ít phút.";
  return errorMessage(status, body);
}
