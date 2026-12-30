import { BookTextIcon, FilePenLineIcon, LibraryBigIcon, NotebookPenIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { MemoryNav } from "@/components/memory-nav";
import { buttonVariants } from "@/components/ui/button";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatDate } from "@/lib/format";
import { formSummary, libraryCounts } from "@/lib/memory";
import { requireAccess, serverApi } from "@/lib/server/session";

export const metadata: Metadata = { title: "Bộ nhớ tổ chức" };

/**
 * Bộ nhớ tổ chức (việc 6.5) — docs/frontend.md: những gì phòng pháp chế đã dạy cho công cụ, ở một
 * chỗ. Kho điều khoản ưa dùng và ghi chú checklist quản lý ở trang riêng; quy ước văn phong và phiếu
 * soạn dự thảo nằm cùng mã nguồn (kiểm với hợp đồng mẫu), ở đây chỉ đọc.
 */
export default async function MemoryPage() {
  const { user } = await requireAccess("/memory");
  const head = user.role === "truong_phong";

  const api = await serverApi();
  const [clauses, notes, style, forms, similar] = await Promise.all([
    api.GET("/preferred-clauses", { cache: "no-store" }),
    api.GET("/item-notes", { params: { query: { active: true } }, cache: "no-store" }),
    api.GET("/style", { cache: "no-store" }),
    api.GET("/drafts/forms", { cache: "no-store" }),
    head ? api.GET("/preferred-clauses/similar", { cache: "no-store" }) : null,
  ]);
  if (!clauses.data) throw new Error(`GET /preferred-clauses trả mã ${clauses.response.status}`);
  if (!notes.data) throw new Error(`GET /item-notes trả mã ${notes.response.status}`);
  if (!style.data) throw new Error(`GET /style trả mã ${style.response.status}`);
  if (!forms.data) throw new Error(`GET /drafts/forms trả mã ${forms.response.status}`);
  if (similar && !similar.data) throw new Error(`GET /preferred-clauses/similar trả mã ${similar.response.status}`);
  const counts = libraryCounts(clauses.data);
  const pairs = similar?.data?.length ?? 0;

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Bộ nhớ tổ chức</h1>
        <p className="max-w-3xl text-sm text-muted-foreground">
          Những gì phòng pháp chế đã dạy cho công cụ. Mỗi lần rà soát và soạn dự thảo đọc bộ nhớ lúc bắt đầu, nên thay đổi
          có hiệu lực từ lần sau.
        </p>
      </div>
      <MemoryNav role={user.role} />

      <div className="grid gap-4 lg:grid-cols-2">
        <MemorySection
          id="kho"
          icon={<LibraryBigIcon />}
          title="Kho điều khoản ưa dùng"
          use="Bước đề xuất sửa ưu tiên điều khoản đúng loại hợp đồng và loại điều khoản; soạn dự thảo thêm được vào mẫu."
          action={
            <Link href="/preferred-clauses" className={buttonVariants({ size: "sm", variant: "outline" })}>
              Mở kho điều khoản
            </Link>
          }
        >
          <p>
            <span className="text-2xl font-semibold tabular-nums">{counts.inUse}</span> điều khoản đang dùng
            {counts.byType.length > 0 ? ": " + counts.byType.map((t) => `${t.label} ${t.count}`).join(", ") : ""}.
          </p>
          <ul className="flex flex-col gap-0.5 text-muted-foreground">
            {counts.inUse === 0 && counts.waiting === 0 ? (
              <li>
                Chuyên viên sửa một đề xuất (“Sửa”) rồi bấm “Đề nghị đưa vào kho”; trưởng phòng duyệt thì điều khoản
                vào kho.
              </li>
            ) : null}
            {counts.waiting > 0 ? (
              <li>
                <Link href="/preferred-clauses?status=cho_duyet" className="text-link hover:underline">
                  {counts.waiting} {head ? "đề nghị chờ bạn duyệt" : "đề nghị của bạn đang chờ trưởng phòng duyệt"}
                </Link>
              </li>
            ) : null}
            {head && pairs > 0 ? (
              <li>
                <Link href="/preferred-clauses?status=da_duyet#gan-giong" className="text-link hover:underline">
                  {pairs} cặp điều khoản gần giống nhau — xem và gộp
                </Link>
              </li>
            ) : null}
            {counts.retired > 0 ? <li>{counts.retired} điều khoản đã ngừng dùng (kể cả bản cũ đã được sửa, gộp)</li> : null}
          </ul>
        </MemorySection>

        <MemorySection
          id="ghi-chu"
          icon={<NotebookPenIcon />}
          title="Ghi chú áp dụng của checklist"
          use="Trưởng phòng viết từ lý do luật sư từ chối đề xuất; ghi chú đi kèm câu hỏi của đúng item đó ở mỗi lần rà soát."
          action={
            head ? (
              <Link href="/checklist-notes" className={buttonVariants({ size: "sm", variant: "outline" })}>
                Quản lý ghi chú
              </Link>
            ) : null
          }
        >
          {notes.data.length === 0 ? (
            <p className="text-muted-foreground">Chưa có ghi chú nào đang dùng.</p>
          ) : (
            <ul className="flex flex-col gap-2" aria-label="Ghi chú đang dùng">
              {notes.data.map((note) => (
                <li key={note.id} className="flex flex-col gap-0.5">
                  <span className="font-medium">
                    {note.item}
                    {note.clause_type_label ? ` · ${note.clause_type_label}` : ""}
                  </span>
                  <span className="text-pretty">{note.body}</span>
                  <span className="text-xs text-muted-foreground">
                    {note.created_by_name}, {formatDate(note.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </MemorySection>
      </div>

      <MemorySection
        id="van-phong"
        icon={<BookTextIcon />}
        title="Quy ước văn phong của X"
        use="X tự soạn hợp đồng thì viết thế nào. Đoạn sửa theo quy ước của chính hợp đồng đang xét trước; hợp đồng không có quy ước riêng thì theo quy ước này. Dự thảo viết theo quy ước này."
      >
        <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-3">
          <div>
            <dt className="text-muted-foreground">Đánh số khoản</dt>
            <dd className="font-medium">“{style.data.numbering_example}” (số Điều rồi số khoản)</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Đánh điểm trong khoản</dt>
            <dd className="font-medium">“{style.data.points}”</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Ô để trống chờ điền</dt>
            <dd className="font-medium">{style.data.blank}</dd>
          </div>
        </dl>
        <div className="rounded-lg border">
          <Table>
            <TableCaption className="sr-only">Cách gọi các bên và đơn vị tiền theo loại hợp đồng</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Loại hợp đồng</TableHead>
                <TableHead>X gọi là</TableHead>
                <TableHead>Bên kia</TableHead>
                <TableHead className="hidden md:table-cell">Nhãn các bên</TableHead>
                <TableHead>Đơn vị tiền</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {style.data.contract_types.map((t) => (
                <TableRow key={t.contract_type}>
                  <TableCell>
                    {t.name}
                    {t.template ? <span className="block text-xs text-muted-foreground">mẫu {t.template}</span> : null}
                  </TableCell>
                  <TableCell>{t.x}</TableCell>
                  <TableCell>{t.other}</TableCell>
                  <TableCell className="hidden whitespace-normal md:table-cell">
                    X: {t.x_label} · bên kia: {t.other_label}
                  </TableCell>
                  <TableCell>{t.currency}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <p className="text-xs text-pretty text-muted-foreground">
          Rút từ 3 hợp đồng mẫu của X và được kiểm lại với các mẫu mỗi lần cập nhật tri thức
          {style.data.reviewer ? ` · Rà soát: ${style.data.reviewer}` : ""}
          {style.data.reviewed_on ? `, ${formatDate(style.data.reviewed_on)}` : ""}.
          {style.data.pending ? ` Còn chờ: ${style.data.pending}` : ""} Quy ước lưu cùng mã nguồn, không sửa ở đây — muốn
          đổi, báo người quản trị hệ thống.
        </p>
      </MemorySection>

      <MemorySection
        id="soan-du-thao"
        icon={<FilePenLineIcon />}
        title="Mẫu và phiếu soạn dự thảo"
        use="Soạn dự thảo chỉ điền vào ô trống của mẫu theo phiếu; thông tin chưa có giữ ô [●]."
        action={
          <Link href="/drafts" className={buttonVariants({ size: "sm", variant: "outline" })}>
            Soạn dự thảo
          </Link>
        }
      >
        <ul className="flex flex-col gap-1" aria-label="Phiếu soạn dự thảo">
          {forms.data.forms.map((form) => (
            <li key={form.contract_type} className="flex flex-col">
              <span>
                <span className="font-medium">{form.name}</span>
                <span className="text-muted-foreground">
                  {" "}
                  — mẫu {form.template}: {formSummary(form)}
                </span>
              </span>
              <span className="text-xs text-muted-foreground">{form.x_role}.</span>
            </li>
          ))}
        </ul>
      </MemorySection>
    </>
  );
}

function MemorySection({
  id,
  icon,
  title,
  use,
  action,
  children,
}: {
  id: string;
  icon: ReactNode;
  title: string;
  use: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  const titleId = `memory-${id}-title`;
  return (
    <section id={id} aria-labelledby={titleId} className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-sm">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2">
          <span className="mt-0.5 text-muted-foreground [&>svg]:size-4" aria-hidden="true">
            {icon}
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 id={titleId} className="font-semibold">
              {title}
            </h2>
            <p className="text-pretty text-muted-foreground">{use}</p>
          </div>
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}
