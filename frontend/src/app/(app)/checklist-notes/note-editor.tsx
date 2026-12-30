"use client";

import { AlertCircleIcon, ArchiveIcon, PencilIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import type { ItemNote } from "@/lib/item-notes";

type Mode = "viet" | "bo";

/**
 * Trưởng phòng: viết / sửa ghi chú áp dụng của một item (sửa là thêm bản mới, bản cũ thôi dùng), hoặc
 * bỏ ghi chú (bắt buộc lý do). Máy chủ kiểm tra lại vai trò, item có hỏi LLM không, câu còn thông tin
 * riêng không (422), trùng ghi chú đang dùng không (409).
 */
export function NoteEditor({
  item,
  note,
  maxChars,
  titleId,
}: {
  item: string;
  note: ItemNote | null;
  maxChars: number;
  titleId: string;
}) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const fieldId = `item-${item}-${mode ?? "note"}`;

  function open(next: Mode) {
    setMode(next);
    setText(next === "viet" ? (note?.body ?? "") : "");
    setError(null);
  }

  function send() {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } =
          mode === "bo" && note
            ? await api.POST("/item-notes/{note_id}/retire", {
                params: { path: { note_id: note.id } },
                body: { reason: text.trim() },
              })
            : await api.POST("/item-notes", { body: { item, body: text.trim() } });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        setMode(null);
        setText("");
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <div className="flex flex-col gap-3 border-t pt-3">
      {mode === null ? (
        <div role="group" aria-labelledby={titleId} className="flex flex-wrap gap-2">
          <Button size="sm" variant={note ? "outline" : "default"} onClick={() => open("viet")}>
            <PencilIcon data-icon="inline-start" />
            {note ? "Sửa ghi chú" : "Viết ghi chú"}
          </Button>
          {note ? (
            <Button size="sm" variant="ghost" onClick={() => open("bo")}>
              <ArchiveIcon data-icon="inline-start" />
              Bỏ ghi chú
            </Button>
          ) : null}
        </div>
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            send();
          }}
        >
          <Field>
            <FieldLabel htmlFor={fieldId}>
              {mode === "viet" ? `Ghi chú áp dụng cho ${item}` : `Lý do bỏ ghi chú của ${item}`}
            </FieldLabel>
            <Textarea
              id={fieldId}
              value={text}
              onChange={(event) => setText(event.target.value)}
              maxLength={mode === "viet" ? maxChars : 2000}
              rows={mode === "viet" ? 3 : 2}
              required
              autoFocus
              placeholder={
                mode === "viet"
                  ? "vd: X chấp nhận mức phạt tới 8% trong hợp đồng dịch vụ đã đàm phán; chỉ coi là rủi ro khi cao hơn"
                  : "vd: Đã sửa câu hỏi trong checklist, không cần ghi chú nữa"
              }
            />
            <FieldDescription>
              {mode === "viet" ? (
                <>
                  Viết quy tắc chung cho mọi hợp đồng — không ghi họ tên, email, điện thoại, mã số hay tên đối tác. Từ
                  lần rà soát sau Agent đọc ghi chú kèm câu hỏi của item này; ghi chú không thắng quy định bắt buộc của
                  luật. {text.length}/{maxChars} ký tự.
                </>
              ) : (
                "Từ lần rà soát sau item được hỏi như trước khi có ghi chú. Ghi chú vẫn còn trong “Các bản trước”."
              )}
            </FieldDescription>
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" size="sm" disabled={pending || !text.trim()}>
              {pending ? <Spinner data-icon="inline-start" /> : null}
              {mode === "viet" ? "Lưu ghi chú" : "Bỏ ghi chú"}
            </Button>
            <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => setMode(null)}>
              Hủy
            </Button>
          </div>
        </form>
      )}

      {error ? (
        <Alert variant="destructive">
          <AlertCircleIcon />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
    </div>
  );
}
