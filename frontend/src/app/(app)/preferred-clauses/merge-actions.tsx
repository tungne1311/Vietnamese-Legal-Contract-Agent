"use client";

import { AlertCircleIcon, CombineIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";

type Choice = { keep: number; drop: number };

/**
 * Trưởng phòng gộp một cặp điều khoản gần giống (việc 6.5): giữ một, điều khoản kia ngừng dùng và trỏ
 * tới điều khoản được giữ. Hỏi lại trước khi gộp; máy chủ kiểm tra lại cả hai còn đang dùng (409).
 */
export function MergeActions({ first, second, labelId }: { first: number; second: number; labelId: string }) {
  const router = useRouter();
  const [choice, setChoice] = useState<Choice | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const noteId = `merge-${first}-${second}-note`;

  function send({ keep, drop }: Choice) {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.POST("/preferred-clauses/{clause_id}/merge", {
          params: { path: { clause_id: drop } },
          body: { into_id: keep, note: note.trim() || null },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        setChoice(null);
        setNote("");
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <div className="flex flex-col gap-3">
      {choice === null ? (
        <div role="group" aria-labelledby={labelId} className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setChoice({ keep: first, drop: second })}>
            <CombineIcon data-icon="inline-start" />
            Giữ #{first}, gộp #{second} vào
          </Button>
          <Button size="sm" variant="outline" onClick={() => setChoice({ keep: second, drop: first })}>
            <CombineIcon data-icon="inline-start" />
            Giữ #{second}, gộp #{first} vào
          </Button>
        </div>
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            send(choice);
          }}
        >
          <Field>
            <FieldLabel htmlFor={noteId}>Ghi chú khi gộp (không bắt buộc)</FieldLabel>
            <Textarea
              id={noteId}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              maxLength={2000}
              rows={2}
              autoFocus
              placeholder="vd: Hai bản chỉ khác cách viết, giữ bản rõ hơn"
            />
            <FieldDescription>
              Điều khoản #{choice.drop} ngừng dùng, ghi “gộp vào #{choice.keep}”, vẫn ở kho để tra lại. Lần rà soát sau
              chỉ lấy #{choice.keep}.
            </FieldDescription>
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" size="sm" disabled={pending}>
              {pending ? <Spinner data-icon="inline-start" /> : null}
              Gộp #{choice.drop} vào #{choice.keep}
            </Button>
            <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => setChoice(null)}>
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
