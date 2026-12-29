/**
 * Phiên bản mới và so sánh hai phiên bản (việc 5.1) — docs/versions.md. Tách khỏi component để test
 * bằng `node --test`; backend kiểm tra lại mọi điều kiện (api/versions.py).
 */
import type { Schemas } from "./api/client.ts";

export type Comparison = Schemas["VersionComparison"];
export type Section = Schemas["SectionChange"];
export type LineChange = Schemas["LineChange"];
export type FindingBrief = Schemas["FindingBrief"];
type ContractStatus = Schemas["ContractDetail"]["status"];
type Version = Pick<Schemas["VersionDetail"], "version_no" | "read_status">;

/** Tham số của trang so sánh: `?phien_ban=3&so_voi=2&tat_ca=1`. */
export const VERSION_PARAM = "phien_ban";
export const BASE_PARAM = "so_voi";
export const ALL_PARAM = "tat_ca";

/**
 * Chuyên viên phụ trách tải được bản sửa khi hợp đồng không chờ trưởng phòng duyệt và không đang rà
 * soát. Hợp đồng đã duyệt cũng được: backend mở lại để rà soát vòng mới.
 */
export function canUploadVersion(status: ContractStatus, running: boolean): boolean {
  return status !== "da_trinh" && !running;
}

/** Đường tới trang so sánh; `base` bỏ trống = so với bản mà phiên bản này sửa từ đó. */
export function compareHref(contractId: number, versionNo: number, base?: number | null): string {
  const query = new URLSearchParams({ [VERSION_PARAM]: String(versionNo) });
  if (base) query.set(BASE_PARAM, String(base));
  return `/contracts/${contractId}/compare?${query}`;
}

function positive(value: string | string[] | undefined): number | null {
  const number = Number(Array.isArray(value) ? value[0] : value);
  return Number.isSafeInteger(number) && number > 0 ? number : null;
}

/**
 * Hai phiên bản cần so từ tham số trang. Không ghi phiên bản → bản mới nhất đã đọc được; không ghi
 * bản để so → null (backend tự lấy bản mà phiên bản này sửa từ đó).
 */
export function comparePair(
  params: Record<string, string | string[] | undefined>,
  versions: readonly Version[],
): { version: number | null; base: number | null; showAll: boolean } {
  const readable = versions.filter((v) => v.read_status === "da_doc").map((v) => v.version_no);
  const newest = readable.length > 0 ? Math.max(...readable) : null;
  return {
    version: positive(params[VERSION_PARAM]) ?? newest,
    base: positive(params[BASE_PARAM]),
    showAll: params[ALL_PARAM] !== undefined,
  };
}

export const SECTION_STATUS_LABELS: Record<Section["status"], string> = {
  giu_nguyen: "Giữ nguyên",
  sua: "Đã sửa",
  them: "Thêm mới",
  bo: "Đã bỏ",
};

function appendixNumber(number: string | null): string {
  return (number ?? "").replace(/^PL/i, "");
}

/** Tiêu đề một phần: "Điều 3. Giá và thanh toán", tên phụ lục, "Phần ký tên". */
export function sectionHeading(section: Pick<Section, "kind" | "number" | "base_number" | "title" | "base_title">): string {
  switch (section.kind) {
    case "mo_dau":
      return "Phần mở đầu và thông tin các bên";
    case "ky_ten":
      return "Phần ký tên";
    case "phu_luc":
      return section.title ?? section.base_title ?? `Phụ lục ${appendixNumber(section.number ?? section.base_number)}`;
    case "dieu": {
      const number = section.number ?? section.base_number;
      const title = section.title ?? section.base_title;
      return title ? `Điều ${number}. ${title}` : `Điều ${number}`;
    }
  }
}

/** Ghi chú cạnh tiêu đề: "trước là Điều 2", "tên cũ: Phạt vi phạm". */
export function sectionNotes(section: Section): string[] {
  const notes: string[] = [];
  if (section.renumbered && section.base_number) {
    notes.push(
      section.kind === "phu_luc"
        ? `trước là phụ lục ${appendixNumber(section.base_number)}`
        : `trước là Điều ${section.base_number}`,
    );
  }
  if (section.status === "sua" && section.base_title && section.title && section.base_title !== section.title) {
    notes.push(`tên cũ: ${section.base_title}`);
  }
  return notes;
}

export type LineItem = { kind: "line"; line: LineChange } | { kind: "gap"; lines: LineChange[] };

/**
 * Trong một phần đã sửa, chỉ hiện `context` đoạn giữ nguyên quanh mỗi chỗ đổi; các đoạn giữ nguyên
 * khác gộp thành một dòng "… 4 đoạn giữ nguyên" (mở ra xem được). Một đoạn lẻ thì hiện luôn.
 */
export function collapseLines(lines: readonly LineChange[], context = 1): LineItem[] {
  const changed = lines.map((line) => line.kind !== "giu");
  const out: LineItem[] = [];
  let hidden: LineChange[] = [];
  const flush = () => {
    if (hidden.length === 1 && hidden[0]) out.push({ kind: "line", line: hidden[0] });
    else if (hidden.length > 1) out.push({ kind: "gap", lines: hidden });
    hidden = [];
  };
  lines.forEach((line, index) => {
    const near = changed.slice(Math.max(0, index - context), index + context + 1).some(Boolean);
    if (near) {
      flush();
      out.push({ kind: "line", line });
    } else {
      hidden.push(line);
    }
  });
  flush();
  return out;
}

export type SectionItem = { kind: "section"; section: Section } | { kind: "unchanged"; sections: Section[] };

/**
 * Các phần giữ nguyên liền nhau gộp thành một dòng ("Điều 4–6 giữ nguyên"), để thấy ngay chỗ đổi.
 * `showAll`: không gộp.
 */
export function groupSections(sections: readonly Section[], showAll = false): SectionItem[] {
  const out: SectionItem[] = [];
  for (const section of sections) {
    const last = out.at(-1);
    if (section.status !== "giu_nguyen" || showAll) out.push({ kind: "section", section });
    else if (last?.kind === "unchanged") last.sections.push(section);
    else out.push({ kind: "unchanged", sections: [section] });
  }
  return out;
}

/** "Phần mở đầu và thông tin các bên, Điều 1–3, Điều 5, Phụ lục 1" — các Điều liền số gộp thành một dải. */
export function unchangedLabel(sections: readonly Section[]): string {
  const parts: string[] = [];
  let run: number[] = [];
  const flush = () => {
    if (run.length === 1) parts.push(`Điều ${run[0]}`);
    else if (run.length > 1) parts.push(`Điều ${run[0]}–${run.at(-1)}`);
    run = [];
  };
  for (const section of sections) {
    const number = section.kind === "dieu" && /^\d+$/.test(section.number ?? "") ? Number(section.number) : null;
    if (number === null) {
      flush();
      // Phụ lục: số thay cho tên (tên phụ lục thường dài, viết hoa)
      parts.push(
        section.kind === "phu_luc"
          ? `Phụ lục ${appendixNumber(section.number ?? section.base_number)}`
          : sectionHeading(section),
      );
    } else {
      if (run.length > 0 && number !== (run.at(-1) ?? 0) + 1) flush();
      run.push(number);
    }
  }
  flush();
  return parts.join(", ");
}

/** "Phạt vi phạm (CH-13) · Điều 4"; rủi ro thiếu điều khoản không có Điều. */
export function findingLabel(finding: FindingBrief): string {
  const name = finding.clause_type_label ? `${finding.clause_type_label} (${finding.item})` : finding.item;
  if (finding.article === null) return `${name} · thiếu điều khoản`;
  const appendix = /^PL(\d+)$/i.exec(finding.article);
  return `${name} · ${appendix ? `Phụ lục ${appendix[1]}` : `Điều ${finding.article}`}`;
}
