/**
 * Nhật ký (việc 4.4) — docs/audit.md. Câu mô tả ("Chấp nhận đề xuất CH-12 (Phạt vi phạm)") do
 * backend viết; ở đây chỉ có cách gọi người làm và cách đọc / ghép bộ lọc trên địa chỉ trang.
 */
import type { Schemas } from "./api/client.ts";

export type AuditEntry = Schemas["AuditEntry"];
export type AuditGroup = Schemas["AuditEntry"]["group"];

/** Ai làm: họ tên, hoặc người làm không phải một tài khoản (quản trị, máy chủ, không rõ). */
export function actorLabel(entry: Pick<AuditEntry, "actor_kind" | "actor_id" | "actor_name">): string {
  switch (entry.actor_kind) {
    case "nguoi_dung":
      return entry.actor_name ?? `Tài khoản #${entry.actor_id}`;
    case "quan_tri":
      return "Quản trị (dòng lệnh)";
    case "he_thong":
      return "Hệ thống";
    case "khong_ro":
      return "Không rõ";
  }
}

/** Hợp đồng được nói tới; hợp đồng đã bị xóa thì nhật ký vẫn còn, chỉ không còn tiêu đề. */
export function contractLabel(entry: Pick<AuditEntry, "contract_id" | "contract_title">): string | null {
  if (entry.contract_id === null) return null;
  return entry.contract_title ?? `Hợp đồng #${entry.contract_id} (đã xóa)`;
}

/** Tài khoản được nói tới, khi khác người làm ("Tạo tài khoản" do quản trị làm cho ai). */
export function subjectLabel(entry: Pick<AuditEntry, "user_id" | "user_name" | "actor_id">): string | null {
  if (entry.user_id === null || entry.user_id === entry.actor_id) return null;
  return entry.user_name ?? `Tài khoản #${entry.user_id}`;
}

export const GROUP_LABELS: Record<AuditGroup, string> = {
  hop_dong: "Hợp đồng",
  kho_dieu_khoan: "Kho điều khoản",
  ghi_chu_checklist: "Ghi chú checklist",
  tai_khoan: "Đăng nhập, tài khoản",
};

/** Nhóm của nhật ký chung khi chưa chọn: việc với hợp đồng — không để đăng nhập / đăng xuất lấn hết. */
export const DEFAULT_GROUP: AuditGroup = "hop_dong";
/** Giá trị bộ lọc "Tất cả" (mọi nhóm). */
export const ALL_GROUPS = "tat_ca";
export type GroupFilter = AuditGroup | typeof ALL_GROUPS;

export type AuditFilters = {
  /** Không có: chưa chọn (nhật ký chung dùng DEFAULT_GROUP). */
  group?: GroupFilter;
  actorId?: number;
  before?: number;
};

type SearchParams = Record<string, string | string[] | undefined>;

function positiveInt(value: string | string[] | undefined): number | undefined {
  const text = Array.isArray(value) ? value[0] : value;
  if (!text || !/^\d+$/.test(text)) return undefined;
  const number = Number(text);
  return Number.isSafeInteger(number) && number > 0 ? number : undefined;
}

/** Bộ lọc từ địa chỉ trang (`?group=hop_dong&actor=3&before=120`); giá trị lạ thì bỏ qua. */
export function parseFilters(params: SearchParams): AuditFilters {
  const group = Array.isArray(params.group) ? params.group[0] : params.group;
  return {
    group: group === ALL_GROUPS || (group !== undefined && Object.hasOwn(GROUP_LABELS, group)) ? (group as GroupFilter) : undefined,
    actorId: positiveInt(params.actor),
    before: positiveInt(params.before),
  };
}

/** Nhóm gửi sang API: chưa chọn → DEFAULT_GROUP; "Tất cả" → không lọc theo nhóm. */
export function apiGroup(group: GroupFilter | undefined): AuditGroup | undefined {
  const chosen = group ?? DEFAULT_GROUP;
  return chosen === ALL_GROUPS ? undefined : chosen;
}

/** Địa chỉ trang với bộ lọc này; bỏ các tham số trống. */
export function auditHref(path: string, filters: AuditFilters): string {
  const query = new URLSearchParams();
  if (filters.group) query.set("group", filters.group);
  if (filters.actorId) query.set("actor", String(filters.actorId));
  if (filters.before) query.set("before", String(filters.before));
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}

/**
 * Lời nhắn khi nhật ký chung không có dòng nào (việc 7.3): nói rõ là trống THEO BỘ LỌC — mặc định chỉ
 * xem nhóm "Hợp đồng", nên lúc mới dùng chưa thấy cả các lần đăng nhập.
 */
export function emptyAuditMessage(
  group: GroupFilter,
  byActor: boolean,
  olderPage: boolean,
): { title: string; description: string } {
  if (olderPage) return { title: "Hết nhật ký", description: "Không còn dòng nào cũ hơn." };
  const who = byActor ? " của người này" : "";
  if (group === ALL_GROUPS) {
    return byActor
      ? { title: "Người này chưa làm việc gì", description: "Chọn “Tất cả” ở ô Người làm để xem việc của mọi người." }
      : { title: "Chưa có dòng nào", description: "Mỗi việc làm với hợp đồng hoặc tài khoản sẽ được ghi ở đây." };
  }
  return {
    title: `Chưa có việc nào${who} trong nhóm “${GROUP_LABELS[group]}”`,
    description: "Chọn nhóm “Tất cả” để xem mọi việc, kể cả đăng nhập và quản lý tài khoản.",
  };
}
