"use client";

import { AlertCircleIcon, LibraryBigIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import { libraryNote } from "@/lib/library";
import { cn } from "@/lib/utils";

type Draft = Schemas["PreferredDraft"];

/** Câu đã sửa đang ở đâu trong kho điều khoản ưa dùng (việc 6.1). */
export function LibraryStatus({ clause }: { clause: Schemas["PreferredClauseBrief"] }) {
  return (
    <p className={cn("text-xs", clause.status === "tu_choi" ? "text-muted-foreground" : "text-foreground")}>
      <LibraryBigIcon className="mr-1 inline size-3.5 align-[-2px]" aria-hidden="true" />
      {libraryNote(clause)} ·{" "}
      <Link href="/preferred-clauses" className="text-link hover:underline">
        Xem kho
      </Link>
    </p>
  );
}

/**
 * Đề nghị đưa câu đã sửa vào kho (việc 6.1): lấy bản nháp máy chủ đã ẩn thông tin riêng (tên các
 * bên thành "Bên A" / "Bên B", họ tên, mã số, email, điện thoại thành "[…]"), chuyên viên đọc lại,
 * sửa cho dùng được ở hợp đồng khác rồi gửi. Trưởng phòng duyệt rồi bước đề xuất sửa mới dùng.
 */
export function ProposeClause({ decisionId }: { decisionId: number }) {
  const router = useRouter();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const ids = { title: `kho-${decisionId}-title`, body: `kho-${decisionId}-body`, note: `kho-${decisionId}-note` };

  function call(run: () => Promise<{ response: Response; error?: unknown }>, onOk: () => void) {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await run();
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        onOk();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  function open() {
    call(
      async () => {
        const result = await api.GET("/decisions/{decision_id}/preferred-clause-draft", {
          params: { path: { decision_id: decisionId } },
        });
        if (result.data) {
          setDraft(result.data);
          setTitle(result.data.title);
          setBody(result.data.body);
          setNote("");
        }
        return result;
      },
      () => {},
    );
  }

  function submit() {
    call(
      () =>
        api.POST("/decisions/{decision_id}/preferred-clause", {
          params: { path: { decision_id: decisionId } },
          body: { title: title.trim(), body: body.trim(), note: note.trim() || null },
        }),
      () => {
        setDraft(null);
        router.refresh();
      },
    );
  }

  const alert = error ? (
    <Alert variant="destructive">
      <AlertCircleIcon />
      <AlertDescription>{error}</AlertDescription>
    </Alert>
  ) : null;

  if (!draft) {
    return (
      <div className="flex flex-col gap-2">
        <div>
          <Button size="sm" variant="outline" disabled={pending} onClick={open}>
            {pending ? <Spinner data-icon="inline-start" /> : <LibraryBigIcon data-icon="inline-start" />}
            Đề nghị đưa vào kho
          </Button>
        </div>
        {alert}
      </div>
    );
  }

  return (
    <form
      aria-label="Đề nghị đưa vào kho điều khoản"
      className="flex flex-col gap-3 rounded-lg border border-dashed p-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="flex flex-col gap-0.5">
        <p className="text-xs font-medium">Đề nghị đưa vào kho điều khoản ưa dùng</p>
        <p className="text-xs text-muted-foreground">
          {draft.contract_type_label} · {draft.clause_type_label} · trong câu chữ này, X là Bên {draft.x_party}.
          Trưởng phòng duyệt rồi, bước đề xuất sửa dùng câu chữ này cho mọi hợp đồng cùng loại.
        </p>
      </div>
      <FieldGroup className="gap-3">
        <Field>
          <FieldLabel htmlFor={ids.title}>Tên điều khoản</FieldLabel>
          <Input
            id={ids.title}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            maxLength={draft.max_title_chars}
            required
          />
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.body}>Câu chữ đưa vào kho</FieldLabel>
          <Textarea
            id={ids.body}
            value={body}
            onChange={(event) => setBody(event.target.value)}
            maxLength={draft.max_body_chars}
            required
            rows={6}
            className="font-serif"
            autoFocus
          />
          <FieldDescription>
            Tên các bên đã đổi thành “Bên A”, “Bên B”; họ tên, mã số, email, điện thoại thành “[…]”. Đọc lại và bỏ
            chi tiết chỉ đúng với hợp đồng này. Còn tên, mã số thuế, số tài khoản, email hay điện thoại của hợp đồng
            gốc thì máy chủ không nhận.
          </FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.note}>Vì sao nên dùng (không bắt buộc)</FieldLabel>
          <Textarea
            id={ids.note}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            maxLength={2000}
            rows={2}
            placeholder="vd: Đối tác lớn đều chấp nhận mức này khi đàm phán"
          />
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" size="sm" disabled={pending || !title.trim() || !body.trim()}>
            {pending ? <Spinner data-icon="inline-start" /> : null}
            Gửi trưởng phòng duyệt
          </Button>
          <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => setDraft(null)}>
            Hủy
          </Button>
        </div>
      </FieldGroup>
      {alert}
    </form>
  );
}
