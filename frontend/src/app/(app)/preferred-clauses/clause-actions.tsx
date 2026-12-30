"use client";

import { AlertCircleIcon, ArchiveIcon, CheckIcon, PencilIcon, XIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import type { PreferredClause } from "@/lib/library";

import { ReviseForm } from "./revise-form";

type Action = Schemas["PreferredReview"]["action"];

/**
 * Trưởng phòng: duyệt / từ chối (bắt buộc lý do) một đề nghị đang chờ; với một điều khoản đang dùng:
 * sửa (việc 6.5 — thành bản sửa, bản cũ ngừng dùng) hoặc ngừng dùng (bắt buộc lý do) — từ lần rà soát
 * sau bước đề xuất sửa không lấy nữa. Máy chủ kiểm tra lại vai trò và trạng thái (bấm hai lần: 409).
 */
export function ClauseActions({
  clause,
  kinds,
  titleId,
}: {
  clause: PreferredClause & { status: "cho_duyet" | "da_duyet" };
  kinds: Schemas["ClauseTypeOut"][];
  titleId: string;
}) {
  const router = useRouter();
  const clauseId = clause.id;
  const status = clause.status;
  const [asking, setAsking] = useState<Exclude<Action, "duyet"> | "sua" | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const noteId = `clause-${clauseId}-note`;

  function send(action: Action) {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.POST("/preferred-clauses/{clause_id}/review", {
          params: { path: { clause_id: clauseId } },
          body: { action, note: note.trim() || null },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        setAsking(null);
        setNote("");
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <div className="flex flex-col gap-3 border-t pt-3">
      {asking === null ? (
        <div role="group" aria-labelledby={titleId} className="flex flex-wrap gap-2">
          {status === "cho_duyet" ? (
            <>
              <Button size="sm" disabled={pending} onClick={() => send("duyet")}>
                {pending ? <Spinner data-icon="inline-start" /> : <CheckIcon data-icon="inline-start" />}
                Duyệt vào kho
              </Button>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => setAsking("tu_choi")}>
                <XIcon data-icon="inline-start" />
                Từ chối
              </Button>
            </>
          ) : (
            <>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => setAsking("sua")}>
                <PencilIcon data-icon="inline-start" />
                Sửa
              </Button>
              <Button size="sm" variant="outline" disabled={pending} onClick={() => setAsking("ngung_dung")}>
                <ArchiveIcon data-icon="inline-start" />
                Ngừng dùng
              </Button>
            </>
          )}
        </div>
      ) : asking === "sua" ? (
        <ReviseForm clause={clause} kinds={kinds} onCancel={() => setAsking(null)} />
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            send(asking);
          }}
        >
          <Field>
            <FieldLabel htmlFor={noteId}>{asking === "tu_choi" ? "Lý do từ chối" : "Lý do ngừng dùng"}</FieldLabel>
            <Textarea
              id={noteId}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              maxLength={2000}
              rows={2}
              required
              autoFocus
              placeholder={
                asking === "tu_choi"
                  ? "vd: Mức phạt chỉ hợp với đối tác này, không dùng chung được"
                  : "vd: Luật mới thay đổi mức trần, cần soạn lại"
              }
            />
            <FieldDescription>
              {asking === "tu_choi"
                ? "Chuyên viên thấy lý do này trên đề xuất của mình."
                : "Điều khoản vẫn ở kho để tra lại, nhưng từ lần rà soát sau không được đề xuất nữa."}
            </FieldDescription>
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" size="sm" disabled={pending || !note.trim()}>
              {pending ? <Spinner data-icon="inline-start" /> : null}
              {asking === "tu_choi" ? "Từ chối đề nghị" : "Ngừng dùng điều khoản"}
            </Button>
            <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => setAsking(null)}>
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
