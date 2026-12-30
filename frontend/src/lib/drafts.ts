/**
 * Soạn dự thảo từ mẫu của X (việc 6.4) — docs/drafting.md. Tách khỏi component để test bằng
 * `node --test`; backend đọc lại và kiểm tra mọi giá trị (drafting/values.py).
 */
import type { Schemas } from "./api/client.ts";

export type DraftForm = Schemas["DraftFormOut"];
export type DraftField = Schemas["DraftFieldOut"];
export type DraftClause = Schemas["DraftClauseOut"];
export type DraftInfo = Schemas["DraftInfo"];
export type Intake = Schemas["IntakeOut"];
export type DraftRequest = Schemas["DraftRequest"];

/** Giới hạn mô tả bằng lời — trùng backend (drafting/intake.py REQUEST_CHARS). */
export const REQUEST_CHARS = 2000;

/** Phiếu đang điền: giá trị như người soạn gõ, ô bắt buộc chọn để trống, ô điền từ mô tả. */
export type FormState = {
  values: Readonly<Record<string, string>>;
  blank: readonly string[];
  fromRequest: readonly string[];
};

export const EMPTY_STATE: FormState = { values: {}, blank: [], fromRequest: [] };

function filled(state: FormState, key: string): boolean {
  return (state.values[key] ?? "").trim() !== "";
}

/** Thông tin bắt buộc chưa điền mà cũng chưa chọn để trống: phải hỏi lại người soạn. */
export function missingRequired(form: DraftForm, state: FormState): DraftField[] {
  return form.fields.filter((field) => field.required && !filled(state, field.key) && !state.blank.includes(field.key));
}

/** Người soạn sửa một ô: không còn là giá trị chép từ mô tả nữa; đã có giá trị thì thôi "để trống". */
export function setValue(state: FormState, key: string, value: string): FormState {
  return {
    values: { ...state.values, [key]: value },
    blank: value.trim() ? state.blank.filter((k) => k !== key) : state.blank,
    fromRequest: state.fromRequest.filter((k) => k !== key),
  };
}

export function setBlank(state: FormState, key: string, blank: boolean): FormState {
  const others = state.blank.filter((k) => k !== key);
  return { ...state, blank: blank ? [...others, key] : others };
}

/**
 * Điền phiếu bằng kết quả đọc mô tả. Chỉ điền ô còn trống: ô người soạn đã gõ thì giữ (`kept`).
 * Mã không có trên phiếu bị bỏ qua.
 */
export function applyIntake(
  form: DraftForm,
  state: FormState,
  intake: Pick<Intake, "values">,
): { state: FormState; added: string[]; kept: string[] } {
  const keys = new Set(form.fields.map((field) => field.key));
  const values = { ...state.values };
  const added: string[] = [];
  const kept: string[] = [];
  for (const [key, value] of Object.entries(intake.values)) {
    if (!keys.has(key)) continue;
    if (filled(state, key)) {
      if (state.values[key]?.trim() !== value.trim()) kept.push(key);
      continue;
    }
    values[key] = value;
    added.push(key);
  }
  return {
    state: {
      values,
      blank: state.blank.filter((key) => !added.includes(key)),
      fromRequest: [...state.fromRequest.filter((key) => !added.includes(key)), ...added],
    },
    added,
    kept,
  };
}

/**
 * Thân request POST /drafts: chỉ ô có giá trị; "để trống" chỉ với ô chưa có giá trị. `contractId`:
 * soạn tiếp hợp đồng đó (việc 6.5) — máy chủ bỏ qua tên hợp đồng.
 */
export function draftRequest(
  form: DraftForm,
  state: FormState,
  preferredIds: readonly number[],
  title: string,
  contractId?: number,
): DraftRequest {
  const keys = form.fields.map((field) => field.key);
  const values: Record<string, string> = {};
  for (const key of keys) if (filled(state, key)) values[key] = (state.values[key] ?? "").trim();
  return {
    contract_type: form.contract_type,
    values,
    leave_blank: state.blank.filter((key) => keys.includes(key) && !(key in values)),
    preferred_ids: [...preferredIds],
    from_request: state.fromRequest.filter((key) => key in values),
    title: contractId === undefined ? title.trim() || null : null,
    ...(contractId === undefined ? {} : { contract_id: contractId }),
  };
}

// --- Soạn tiếp từ phiếu (việc 6.5) --------------------------------------------------------------

/** Trang soạn dự thảo mở phiếu của một dự thảo đã có: `/drafts?soan_tiep=12`. */
export const CONTINUE_PARAM = "soan_tiep";

export function continueHref(contractId: number): string {
  return `/drafts?${CONTINUE_PARAM}=${contractId}`;
}

/** Mã hợp đồng cần soạn tiếp từ địa chỉ trang; không phải số nguyên dương thì null. */
export function parseContinue(value: string | string[] | undefined): number | null {
  const text = Array.isArray(value) ? value[0] : value;
  if (!text || !/^\d+$/.test(text)) return null;
  const id = Number(text);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

type Version = Pick<Schemas["VersionDetail"], "version_no" | "origin" | "draft">;

/**
 * Phiên bản soạn tiếp được: phiên bản mới nhất của hợp đồng (kể cả bản đã duyệt), là dự thảo soạn
 * từ phiếu và còn lưu phiếu. Bản tải lên hay bản đã duyệt có thể đã sửa tay — soạn lại từ phiếu sẽ
 * mất phần đó; dự thảo soạn trước việc 6.5 không lưu phiếu. Backend kiểm tra lại (409).
 */
export function continuableDraft<T extends Version>(versions: readonly T[]): (T & { draft: DraftInfo }) | null {
  const latest = versions.reduce<T | null>((top, v) => (top === null || v.version_no > top.version_no ? v : top), null);
  const info = latest?.draft;
  if (!latest || latest.origin !== "du_thao" || !info) return null;
  if (info.filled.length > 0 && Object.keys(info.entered ?? {}).length === 0) return null;
  return latest as T & { draft: DraftInfo };
}

/** Phiếu như người soạn đã điền ở phiên bản trước: giá trị, ô chọn để trống, ô lấy từ mô tả. */
export function stateFromDraft(form: DraftForm, info: DraftInfo): FormState {
  const keys = new Set(form.fields.map((field) => field.key));
  const values = Object.fromEntries(Object.entries(info.entered ?? {}).filter(([key]) => keys.has(key)));
  return {
    values,
    blank: info.left_blank.filter((key) => keys.has(key) && !(key in values)),
    fromRequest: info.from_request.filter((key) => key in values),
  };
}

/**
 * Điều khoản ưa dùng đã thêm ở phiên bản trước mà vẫn dùng được (còn trong kho, mẫu có Điều nhận);
 * điều khoản đã ngừng dùng hoặc đã thay bằng bản sửa thì không chọn sẵn.
 */
export function preferredFromDraft(form: DraftForm, info: DraftInfo): number[] {
  const usable = new Set(form.preferred.filter((clause) => clause.article !== null).map((clause) => clause.id));
  return [...new Set(info.preferred.map((placed) => placed.id))].filter((id) => usable.has(id));
}

const sameSet = (a: readonly (string | number)[], b: readonly (string | number)[]) => {
  const left = new Set(a);
  const right = new Set(b);
  return left.size === right.size && [...left].every((x) => right.has(x));
};

/** Phiếu soạn tiếp có khác phiếu của phiên bản trước không — như backend (409 nếu không đổi gì). */
export function draftChanged(info: DraftInfo, body: Pick<DraftRequest, "values" | "leave_blank" | "preferred_ids">): boolean {
  const before = info.entered ?? {};
  const after = body.values;
  const sameValues =
    Object.keys(before).length === Object.keys(after).length &&
    Object.entries(after).every(([key, value]) => before[key] === value);
  return !(
    sameValues &&
    sameSet(info.left_blank, body.leave_blank ?? []) &&
    sameSet(
      info.preferred.map((placed) => placed.id),
      body.preferred_ids ?? [],
    )
  );
}

const KIND_EXAMPLES: Partial<Record<DraftField["kind"], string>> = {
  money: "vd 600 triệu, 1,2 tỷ, 600.000.000",
  percent: "vd 8",
  year: "vd 2026",
  date: "vd 15/01/2027",
};

/** Chữ mờ trong ô nhập: ví dụ của phiếu, hoặc cách viết theo kiểu thông tin. */
export function placeholder(field: Pick<DraftField, "kind" | "unit" | "example">): string {
  if (field.kind === "count") return `số ${field.unit ?? ""}`.trim() + (field.example ? `, vd ${field.example}` : "");
  if (field.kind === "text") return field.example ? `vd ${field.example}` : "";
  return KIND_EXAMPLES[field.kind] ?? "";
}

/** Giới hạn của phiếu, đọc được: "từ 3 đến 10", "tối đa 180". */
export function rangeNote(field: Pick<DraftField, "kind" | "min" | "max" | "unit">): string | null {
  if (field.kind === "money" || field.kind === "year") return null;
  const unit = field.kind === "percent" ? "%" : field.unit ? ` ${field.unit}` : "";
  const number = (value: number) => String(value).replace(".", ",");
  if (field.min !== null && field.max !== null && field.min > 1) return `từ ${number(field.min)} đến ${number(field.max)}${unit}`;
  if (field.max !== null) return `tối đa ${number(field.max)}${unit}`;
  return null;
}

/** "Điền 6 thông tin (2 từ mô tả), còn 17 ô [●]; thêm 1 điều khoản ưa dùng (Điều 12)." */
export function draftSummary(info: DraftInfo): string {
  const fromRequest = info.from_request.length > 0 ? ` (${info.from_request.length} từ mô tả)` : "";
  let text = `Điền ${info.filled.length} thông tin${fromRequest}, còn ${info.blanks_after} ô [●]`;
  if (info.left_blank.length > 0) text += ` (trong đó ${info.left_blank.length} thông tin bắt buộc chọn để trống)`;
  if (info.preferred.length > 0) {
    const articles = [...new Set(info.preferred.map((clause) => `Điều ${clause.article}`))].join(", ");
    text += `; thêm ${info.preferred.length} điều khoản ưa dùng (${articles})`;
  }
  return `${text}.`;
}

/** Kết quả tự rà soát (các bước không dùng AI của đồ thị rà soát). */
export function selfCheckSummary(check: DraftInfo["self_check"]): string {
  if (check.findings.length === 0 && check.needs_review.length === 0)
    return "Tự rà soát (không dùng AI): không thiếu điều khoản hay thông tin bắt buộc nào, phần căn cứ còn hiệu lực — như hợp đồng mẫu.";
  const parts = [
    check.findings.length > 0 ? `${check.findings.length} rủi ro (${check.findings.join(", ")})` : null,
    check.needs_review.length > 0 ? `${check.needs_review.length} cần xem xét (${check.needs_review.join(", ")})` : null,
  ].filter(Boolean);
  return `Tự rà soát (không dùng AI): ${parts.join(", ")}.`;
}

/** Nhãn của một mã thông tin trên phiếu ("gia_tri" → "Tổng giá trị hợp đồng…"). */
export function fieldLabels(form: DraftForm, keys: readonly string[]): string[] {
  const labels = new Map(form.fields.map((field) => [field.key, field.label]));
  return keys.map((key) => labels.get(key) ?? key);
}
