"use client";

import { AlertCircleIcon, SendIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";

/**
 * Chuyên viên trình trưởng phòng khi đã quyết định hết các đề xuất (việc 4.1). Chưa đủ điều kiện thì
 * nút bị tắt, lý do nằm ở `describedBy`; máy chủ vẫn kiểm tra lại.
 */
export function SubmitForApproval({
  contractId,
  disabled,
  describedBy,
  resubmit,
}: {
  contractId: number;
  disabled: boolean;
  describedBy?: string;
  /** Bị trả lại rồi trình lại. */
  resubmit: boolean;
}) {
  const router = useRouter();
  const noteId = useId();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const label = resubmit ? "Trình lại trưởng phòng" : "Trình trưởng phòng";

  function submit() {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.POST("/contracts/{contract_id}/approvals", {
          params: { path: { contract_id: contractId } },
          body: { action: "trinh", comment: note.trim() || null },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        setOpen(false);
        setNote("");
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (pending) return;
        setOpen(next);
        if (next) setError(null);
      }}
    >
      <AlertDialogTrigger
        render={
          <Button disabled={disabled} aria-describedby={describedBy}>
            <SendIcon data-icon="inline-start" />
            {label}
          </Button>
        }
      />
      <AlertDialogContent className="sm:max-w-md">
        <AlertDialogHeader>
          <AlertDialogTitle>{label}?</AlertDialogTitle>
          <AlertDialogDescription>
            Trưởng phòng sẽ xem các quyết định của bạn rồi duyệt hoặc trả lại. Trong lúc chờ, bạn không đổi
            được quyết định và không rà soát lại được.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <Field>
          <FieldLabel htmlFor={noteId}>Ghi chú cho trưởng phòng (không bắt buộc)</FieldLabel>
          <Textarea
            id={noteId}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            maxLength={4000}
            rows={3}
            placeholder="Ví dụ: đã thương lượng lại mức phạt ở Điều 9…"
          />
        </Field>
        {error ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Thôi</AlertDialogCancel>
          <Button onClick={submit} disabled={pending}>
            {pending ? <Spinner data-icon="inline-start" /> : <SendIcon data-icon="inline-start" />}
            Trình
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
