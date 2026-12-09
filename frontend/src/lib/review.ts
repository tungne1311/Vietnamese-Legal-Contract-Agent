/**
 * Logic của màn rà soát (việc 3.3), tách khỏi component để test bằng `node --test`.
 */
import type { Schemas } from "./api/client.ts";

export type Finding = Schemas["FindingOut"];
/** Câu trong hợp đồng giống lệnh cho công cụ AI (prompt injection, việc 4.6). */
export type SuspiciousLine = Schemas["SuspiciousLine"];

const APPENDIX_RE = /^PL(\d+)$/i;

/** Mã neo trong trang cho một Điều / phụ lục: "15" → "dieu-15", "PL2" → "phu-luc-2". */
export function anchorFor(article: string | null): string | null {
  if (!article) return null;
  const appendix = APPENDIX_RE.exec(article.trim());
  if (appendix) return `phu-luc-${appendix[1]}`;
  const slug = article.trim().toLowerCase().replace(/[^0-9a-zđ]+/g, "-").replace(/^-|-$/g, "");
  return slug ? `dieu-${slug}` : null;
}

/** Tên hiển thị: "15" → "Điều 15", "PL2" → "Phụ lục 2", null → "Toàn hợp đồng". */
export function articleLabel(article: string | null): string {
  if (!article) return "Toàn hợp đồng";
  const appendix = APPENDIX_RE.exec(article.trim());
  return appendix ? `Phụ lục ${appendix[1]}` : `Điều ${article.trim()}`;
}

/** Rủi ro kiểu "thiếu điều khoản" hoặc đề xuất chèn điều khoản mới (việc 3.5). */
export function isInsertion(finding: Finding): boolean {
  return finding.method === "missing" || finding.proposal?.kind === "chen";
}

/** Neo của khối "đề xuất chèn" trong toàn văn. */
export function insertionAnchor(findingId: number): string {
  return `chen-${findingId}`;
}

const NEW_ARTICLE_RE = /^\s*Điều\s+(\d+)([a-zđ]?)\b/i;

/**
 * Đặt điều khoản đề xuất chèn sau Điều nào. Đoạn chèn thường tự đánh số: "Điều 20A" → sau Điều 20;
 * "Điều 21" → sau Điều 20. Không đánh số / số không khớp → cuối phần các Điều. null: hợp đồng không
 * có Điều nào.
 */
export function insertAfter(text: string | null, articleNumbers: readonly string[]): string | null {
  const last = articleNumbers.at(-1) ?? null;
  const match = NEW_ARTICLE_RE.exec(text ?? "");
  if (!match?.[1]) return last;
  const number = Number(match[1]);
  const candidate = match[2] ? String(number) : String(number - 1);
  return articleNumbers.includes(candidate) ? candidate : last;
}

const SEVERITY_RANK: Record<string, number> = { cao: 0, trung_binh: 1, thap: 2 };

/** Rủi ro trước "cần xem xét"; trong mỗi nhóm mức độ cao trước, rồi theo thứ tự của Agent. */
export function sortFindings(findings: readonly Finding[]): Finding[] {
  return findings.toSorted(
    (a, b) =>
      Number(a.outcome !== "finding") - Number(b.outcome !== "finding") ||
      (SEVERITY_RANK[a.severity ?? ""] ?? 3) - (SEVERITY_RANK[b.severity ?? ""] ?? 3) ||
      a.position - b.position,
  );
}

export type QuoteLocation = {
  start: { segment: number; offset: number };
  end: { segment: number; offset: number };
};

/**
 * Vị trí của đoạn trích trong văn bản đã chia thành nhiều đoạn (mỗi đoạn là một text node của
 * trang). So khớp bỏ qua khác biệt khoảng trắng (xuống dòng, nhiều dấu cách) vì trang hiển thị và
 * đoạn trích có thể ngắt dòng khác nhau. Không thấy cả câu thì thử 60 ký tự đầu. Trả `end` là vị trí
 * ngay sau ký tự cuối (như Range.setEnd).
 */
export function locateQuote(segments: readonly string[], quote: string): QuoteLocation | null {
  // Văn bản đã gộp khoảng trắng + vị trí gốc (đoạn, ký tự) của từng ký tự
  let text = "";
  const origin: { segment: number; offset: number }[] = [];
  segments.forEach((segment, segmentIndex) => {
    for (let offset = 0; offset < segment.length; offset++) {
      const char = segment[offset] ?? "";
      if (/\s/.test(char)) {
        if (text.length === 0 || text.endsWith(" ")) continue;
        text += " ";
      } else {
        text += char;
      }
      origin.push({ segment: segmentIndex, offset });
    }
  });

  const wanted = quote.replace(/\s+/g, " ").trim();
  if (!wanted) return null;
  for (const needle of [wanted, wanted.slice(0, 60).trim()]) {
    const at = text.indexOf(needle);
    if (at === -1) continue;
    const first = origin[at];
    const last = origin[at + needle.length - 1];
    if (!first || !last) return null;
    return { start: first, end: { segment: last.segment, offset: last.offset + 1 } };
  }
  return null;
}

/**
 * Cảnh báo câu cài lệnh: hiện tối đa `max` câu; phần còn lại chỉ nêu số câu và nơi có (không lặp).
 * Hợp đồng cài cùng một câu vào nhiều Điều thì danh sách không dài cả trang.
 */
export function splitSuspicious(
  lines: readonly SuspiciousLine[],
  max = 4,
): { shown: SuspiciousLine[]; more: number; elsewhere: string[] } {
  const rest = lines.slice(max);
  return { shown: lines.slice(0, max), more: rest.length, elsewhere: [...new Set(rest.map((line) => line.where))] };
}

/** Đoạn để tìm câu cài lệnh trong toàn văn: backend cắt câu dài và thêm "…" ở cuối. */
export function suspiciousQuote(line: Pick<SuspiciousLine, "text">): string {
  return line.text.replace(/…$/, "");
}

/** Lọc đề xuất theo quyết định hiện hành: trưởng phòng xem riêng phần bị từ chối / đã sửa, chuyên
 * viên xem phần còn lại chưa quyết định. */
export type DecisionFilter = "tat_ca" | "chua_quyet_dinh" | Schemas["DecisionOut"]["action"];

export const DECISION_FILTERS: readonly { key: DecisionFilter; label: string }[] = [
  { key: "tat_ca", label: "Tất cả" },
  { key: "chua_quyet_dinh", label: "Chưa quyết định" },
  { key: "chap_nhan", label: "Chấp nhận" },
  { key: "sua_chap_nhan", label: "Đã sửa" },
  { key: "tu_choi", label: "Từ chối" },
];

export function decisionOf(finding: Pick<Finding, "decision">): Exclude<DecisionFilter, "tat_ca"> {
  return finding.decision?.action ?? "chua_quyet_dinh";
}

export function filterCounts(findings: readonly Pick<Finding, "decision">[]): Record<DecisionFilter, number> {
  const counts: Record<DecisionFilter, number> = {
    tat_ca: findings.length,
    chua_quyet_dinh: 0,
    chap_nhan: 0,
    sua_chap_nhan: 0,
    tu_choi: 0,
  };
  for (const finding of findings) counts[decisionOf(finding)] += 1;
  return counts;
}

export function filterFindings<T extends Pick<Finding, "decision">>(findings: readonly T[], filter: DecisionFilter): T[] {
  return filter === "tat_ca" ? [...findings] : findings.filter((finding) => decisionOf(finding) === filter);
}
