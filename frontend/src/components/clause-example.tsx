/**
 * Một đề xuất mẫu ở trang đăng nhập: cho người mới biết công cụ làm gì bằng chính thứ nó tạo ra —
 * một câu sửa theo kiểu track-changes, kèm căn cứ luật. Nội dung là ví dụ có thật về luật: Điều 301
 * Luật Thương mại 2005 giới hạn mức phạt vi phạm hợp đồng thương mại ở 8%.
 */
export function ClauseExample() {
  return (
    <figure className="flex flex-col gap-4 rounded-lg border bg-card p-6 text-card-foreground shadow-xs">
      <div className="flex flex-col gap-2 font-serif">
        <p className="font-semibold">Điều 9. Phạt vi phạm</p>
        <p className="leading-relaxed">
          Bên vi phạm nghĩa vụ phải chịu phạt{" "}
          <del className="rounded-sm bg-diff-delete-bg px-0.5 text-diff-delete line-through">
            <span className="sr-only">bỏ: </span>12%
          </del>{" "}
          <ins className="rounded-sm bg-diff-insert-bg px-0.5 text-diff-insert no-underline">
            <span className="sr-only">thay bằng: </span>8%
          </ins>{" "}
          giá trị phần nghĩa vụ hợp đồng bị vi phạm.
        </p>
      </div>
      <figcaption className="border-t pt-4 text-sm text-muted-foreground">
        Căn cứ: Điều 301 Luật Thương mại 2005. Mức phạt vi phạm không quá 8% giá trị phần nghĩa vụ
        hợp đồng bị vi phạm.
      </figcaption>
    </figure>
  );
}
