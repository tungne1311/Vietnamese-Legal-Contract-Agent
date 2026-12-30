"use client";

import { AlertCircleIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import { clauseAnchor, revisionChanged, type PreferredClause } from "@/lib/library";

const SELECT_CLASS =
  "h-8 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";

/** Như backend: tên ≤ 200 ký tự (review/library.py), câu chữ ≤ 1.500 ký tự (db/models.py). */
const TITLE_CHARS = 200;
const BODY_CHARS = 1500;

/**
 * Trưởng phòng sửa một điều khoản đang dùng (việc 6.5): tên, câu chữ, loại điều khoản, lý do sửa.
 * Câu chữ không sửa tại chỗ — máy chủ thêm bản sửa (đã duyệt) và cho bản cũ ngừng dùng; câu còn
 * thông tin riêng thì từ chối (422), như khi đề nghị.
 */
export function ReviseForm({
  clause,
  kinds,
  onCancel,
}: {
  clause: PreferredClause;
  kinds: Schemas["ClauseTypeOut"][];
  onCancel: () => void;
}) {
  const router = useRouter();
  const [title, setTitle] = useState(clause.title);
  const [body, setBody] = useState(clause.body);
  const [clauseType, setClauseType] = useState(clause.clause_type);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const id = (field: string) => `clause-${clause.id}-${field}`;
  const changed = revisionChanged(clause, { title, body, clauseType });
  const known = kinds.some((kind) => kind.code === clause.clause_type);

  function send() {
    setError(null);
    startTransition(async () => {
      try {
        const { data, error: problem, response } = await api.POST("/preferred-clauses/{clause_id}/revise", {
          params: { path: { clause_id: clause.id } },
          body: { title: title.trim(), body: body.trim(), clause_type: clauseType, reason: reason.trim() || null },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok || !data) {
          setError(errorMessage(response.status, problem));
          return;
        }
        router.push(`/preferred-clauses?status=da_duyet#${clauseAnchor(data.id)}`);
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <form
      className="flex flex-col gap-3"
      aria-label={`Sửa điều khoản #${clause.id}`}
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <Field>
        <FieldLabel htmlFor={id("title")}>Tên điều khoản</FieldLabel>
        <Input
          id={id("title")}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          maxLength={TITLE_CHARS}
          required
        />
      </Field>
      <Field>
        <FieldLabel htmlFor={id("body")}>Câu chữ</FieldLabel>
        <Textarea
          id={id("body")}
          value={body}
          onChange={(event) => setBody(event.target.value)}
          maxLength={BODY_CHARS}
          rows={6}
          required
          autoFocus
          className="font-serif"
        />
        <FieldDescription>
          Dùng “Bên A” / “Bên B” và “[…]” thay cho tên, số tiền, mã số riêng của một hợp đồng.
        </FieldDescription>
      </Field>
      <Field>
        <FieldLabel htmlFor={id("kind")}>Loại điều khoản</FieldLabel>
        <select
          id={id("kind")}
          value={clauseType}
          onChange={(event) => setClauseType(event.target.value)}
          className={SELECT_CLASS}
        >
          {known ? null : <option value={clause.clause_type}>{clause.clause_type_label}</option>}
          {kinds.map((kind) => (
            <option key={kind.code} value={kind.code}>
              {kind.name}
            </option>
          ))}
        </select>
        <FieldDescription>Bước đề xuất sửa lấy điều khoản theo loại này.</FieldDescription>
      </Field>
      <Field>
        <FieldLabel htmlFor={id("reason")}>Vì sao sửa (không bắt buộc)</FieldLabel>
        <Textarea
          id={id("reason")}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          maxLength={2000}
          rows={2}
          placeholder="vd: Hạ mức phạt theo chính sách mới của công ty"
        />
        <FieldDescription>
          Bản cũ ngừng dùng nhưng vẫn ở kho để tra lại; lần rà soát sau chỉ lấy bản sửa.
        </FieldDescription>
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={pending || !changed || !title.trim() || !body.trim()}>
          {pending ? <Spinner data-icon="inline-start" /> : null}
          Lưu bản sửa
        </Button>
        <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={onCancel}>
          Hủy
        </Button>
        {changed ? null : <span className="self-center text-xs text-muted-foreground">Chưa sửa gì.</span>}
      </div>
      {error ? (
        <Alert variant="destructive">
          <AlertCircleIcon />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
    </form>
  );
}
