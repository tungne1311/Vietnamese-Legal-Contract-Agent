import { trackChanges, type Change } from "@/lib/track-changes";

/**
 * Câu cũ → câu mới kiểu track-changes: chữ bị xóa đỏ gạch ngang, chữ thêm xanh. Trình đọc màn hình
 * nghe "xóa: …" / "thêm: …" (thẻ <del>/<ins> thường không được đọc khác chữ thường).
 */
export function TrackChanges({ before, after }: { before: string | null; after: string }) {
  const changes = trackChanges(before, after);
  // Thay cả câu: câu cũ và câu mới thành hai đoạn riêng, không dính liền nhau
  if (changes.length === 2 && changes[0]?.kind === "delete" && changes[1]?.kind === "insert") {
    return (
      <div className="flex flex-col gap-1.5 font-serif leading-relaxed whitespace-pre-line">
        <p>
          <Piece change={changes[0]} />
        </p>
        <p>
          <Piece change={changes[1]} />
        </p>
      </div>
    );
  }
  return (
    <p className="font-serif leading-relaxed whitespace-pre-line">
      {changes.map((change, index) => (
        <Piece key={index} change={change} />
      ))}
    </p>
  );
}

function Piece({ change }: { change: Change }) {
  if (change.kind === "delete") {
    return (
      <del className="rounded-sm bg-diff-delete-bg text-diff-delete line-through decoration-1">
        <span className="sr-only">xóa: </span>
        {change.text}
      </del>
    );
  }
  if (change.kind === "insert") {
    return (
      <ins className="rounded-sm bg-diff-insert-bg text-diff-insert no-underline">
        <span className="sr-only">thêm: </span>
        {change.text}
      </ins>
    );
  }
  return <span>{change.text}</span>;
}
