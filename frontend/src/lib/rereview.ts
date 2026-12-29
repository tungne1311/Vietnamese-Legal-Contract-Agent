/**
 * Chỉ rà soát lại phần đã đổi (việc 5.2) — docs/rereview.md. Tách khỏi component để test bằng
 * `node --test`.
 */
import type { Schemas } from "./api/client.ts";
import { articleLabel } from "./review.ts";

export type Reuse = Schemas["ReuseOut"];
export type ReuseInfo = Schemas["ReuseInfo"];
type Finding = Pick<Schemas["FindingOut"], "article" | "carried_from">;

/** Phạm vi gửi kèm yêu cầu rà soát: chỉ phần đã đổi (mặc định của backend) hay toàn bộ. */
export type ReviewScope = "thay_doi" | "toan_bo";

/** Một dòng dưới kết quả rà soát: dùng lại gì của phiên bản trước, hoặc vì sao rà soát toàn bộ. */
export function reuseSummary(reuse: Reuse): string {
  if (reuse.full_reason !== null) {
    return `Rà soát toàn bộ: ${lower(reuse.message)}.`;
  }
  const kept = reuse.decisions_carried > 0 ? `, giữ ${reuse.decisions_carried} quyết định` : "";
  return (
    `Dùng lại kết quả phiên bản ${reuse.base_version_no} cho ${reuse.parts_reused}/${reuse.parts_total} ` +
    `phần không đổi${kept}.`
  );
}

/** Ghi chú dưới bước "phân công câu hỏi" khi đang rà soát. */
export function reuseProgress(info: ReuseInfo): string {
  if (info.message) return `Rà soát toàn bộ: ${lower(info.message)}`;
  const skipped = info.questions_skipped > 0 ? ` — bỏ qua ${info.questions_skipped} câu hỏi` : "";
  return `Dùng lại ${info.parts_reused}/${info.parts_total} phần không đổi của phiên bản ${info.base_version_no}${skipped}`;
}

/** "Giữ từ phiên bản 1" — kèm số Điều cũ khi Điều đã được đánh số lại (lời giải thích có thể nhắc số cũ). */
export function carriedLabel(finding: Finding): string | null {
  const source = finding.carried_from;
  if (!source) return null;
  const label = `Giữ từ phiên bản ${source.version_no}`;
  return source.article !== finding.article ? `${label}, khi đó là ${articleLabel(source.article)}` : label;
}

function lower(text: string | null): string {
  if (!text) return "";
  return text.charAt(0).toLowerCase() + text.slice(1);
}
