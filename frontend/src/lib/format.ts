/** Định dạng hiển thị dùng chung. Giờ luôn theo giờ Việt Nam, kể cả khi máy chủ chạy giờ UTC. */

const DATE_TIME = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "Asia/Ho_Chi_Minh",
});

/**
 * "08/12/2026 14:05" từ chuỗi ISO 8601 của API. Ghép từng phần thay vì dùng chuỗi định dạng sẵn
 * của trình duyệt: thứ tự ngày / giờ của "vi-VN" khác nhau giữa các phiên bản ICU.
 * Chuỗi không hợp lệ → trả lại nguyên văn.
 */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const part: Partial<Record<Intl.DateTimeFormatPartTypes, string>> = {};
  for (const { type, value } of DATE_TIME.formatToParts(date)) part[type] = value;
  return `${part.day}/${part.month}/${part.year} ${part.hour}:${part.minute}`;
}

const DAY_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

/**
 * "08/12/2026": ngày của một mốc ISO 8601 theo giờ Việt Nam. Chuỗi chỉ có ngày ("2026-12-08") giữ
 * nguyên ngày, không đổi múi giờ. Chuỗi không hợp lệ → trả lại nguyên văn.
 */
export function formatDate(iso: string): string {
  const day = DAY_ONLY.exec(iso);
  if (day) return `${day[3]}/${day[2]}/${day[1]}`;
  const full = formatDateTime(iso);
  return full === iso ? iso : full.slice(0, 10);
}

const DECIMAL = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });

/** Dung lượng file: "850 B", "43,8 KB", "2,4 MB" (dấu phẩy thập phân kiểu Việt Nam). */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${DECIMAL.format(bytes / 1024)} KB`;
  return `${DECIMAL.format(bytes / (1024 * 1024))} MB`;
}

/**
 * Chữ cái đầu của họ và tên để hiện trong ảnh đại diện: "Nguyễn Văn An" → "NA".
 * Bỏ phần trong ngoặc ("Trưởng phòng (mẫu)") và ký tự không phải chữ.
 */
export function initials(fullName: string): string {
  const letters = fullName
    .replace(/\([^)]*\)/g, " ")
    .split(/\s+/)
    .map((word) => word.match(/\p{L}/u)?.[0])
    .filter((letter): letter is string => letter !== undefined);
  const first = letters[0] ?? "";
  const last = letters.length > 1 ? (letters.at(-1) ?? "") : "";
  return (first + last).toLocaleUpperCase("vi-VN") || "?";
}
