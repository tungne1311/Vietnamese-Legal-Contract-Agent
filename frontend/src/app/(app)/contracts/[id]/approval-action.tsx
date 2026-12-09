"use client";

import { AlertCircleIcon, CheckIcon, SendIcon, Undo2Icon } from "lucide-react";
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
import { api, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";

type Action = Schemas["ApprovalRequest"]["action"];

type Copy = {
  button: string;
  title: string;
  description: string;
  commentLabel: string;
  placeholder: string;
  confirm: string;
  icon: typeof SendIcon;
  variant: "default" | "outline";
};

function copyFor(action: Action, resubmit: boolean): Copy {
  switch (action) {
    case "trinh": {
      const button = resubmit ? "Trình lại trưởng phòng" : "Trình trưởng phòng";
      return {
        button,
        title: `${button}?`,
        description:
          "Trưởng phòng sẽ xem các quyết định của bạn rồi duyệt hoặc trả lại. Trong lúc chờ, bạn không đổi được quyết định và không rà soát lại được.",
        commentLabel: "Ghi chú cho trưởng phòng (không bắt buộc)",
        placeholder: "Ví dụ: đã thương lượng lại mức phạt ở Điều 9…",
        confirm: "Trình",
        icon: SendIcon,
        variant: "default",
      };
    }
    case "duyet":
      return {
        button: "Duyệt",
        title: "Duyệt hợp đồng này?",
        description:
          "Các quyết định của chuyên viên được chốt, không ai đổi được nữa. Hệ thống tạo phiên bản mới gồm các thay đổi đã chấp nhận để tải về dạng file Word.",
        commentLabel: "Nhận xét (không bắt buộc)",
        placeholder: "Ví dụ: đồng ý với các sửa đổi, lưu ý khi đàm phán Điều 12…",
        confirm: "Duyệt",
        icon: CheckIcon,
        variant: "default",
      };
    case "tra_lai":
      return {
        button: "Trả lại",
        title: "Trả lại cho chuyên viên?",
        description:
          "Chuyên viên sẽ thấy nhận xét của bạn, sửa quyết định (hoặc rà soát lại) rồi trình lại.",
        commentLabel: "Nhận xét cho chuyên viên (bắt buộc)",
        placeholder: "Cần sửa gì, ở Điều nào, vì sao…",
        confirm: "Trả lại",
        icon: Undo2Icon,
        variant: "outline",
      };
  }
}

/**
 * Trình (chuyên viên phụ trách), duyệt hoặc trả lại (trưởng phòng) — việc 4.1, 4.2. Bấm nút thì mở hộp
 * xác nhận có ô ghi chú; trả lại bắt buộc có nhận xét. Máy chủ kiểm tra lại người và trạng thái.
 */
export function ApprovalAction({
  contractId,
  action,
  disabled = false,
  describedBy,
  resubmit = false,
}: {
  contractId: number;
  action: Action;
  disabled?: boolean;
  /** id của dòng giải thích vì sao nút bị tắt. */
  describedBy?: string;
  /** Bị trả lại rồi trình lại (chỉ đổi chữ trên nút). */
  resubmit?: boolean;
}) {
  const router = useRouter();
  const commentId = useId();
  const copy = copyFor(action, resubmit);
  const Icon = copy.icon;
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const missingComment = action === "tra_lai" && comment.trim() === "";

  function submit() {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.POST("/contracts/{contract_id}/approvals", {
          params: { path: { contract_id: contractId } },
          body: { action, comment: comment.trim() || null },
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
        setComment("");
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
          <Button variant={copy.variant} disabled={disabled} aria-describedby={describedBy}>
            <Icon data-icon="inline-start" />
            {copy.button}
          </Button>
        }
      />
      <AlertDialogContent className="sm:max-w-md">
        <AlertDialogHeader>
          <AlertDialogTitle>{copy.title}</AlertDialogTitle>
          <AlertDialogDescription>{copy.description}</AlertDialogDescription>
        </AlertDialogHeader>
        <Field>
          <FieldLabel htmlFor={commentId}>{copy.commentLabel}</FieldLabel>
          <Textarea
            id={commentId}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            maxLength={4000}
            rows={action === "tra_lai" ? 4 : 3}
            required={action === "tra_lai"}
            placeholder={copy.placeholder}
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
          <Button onClick={submit} disabled={pending || missingComment}>
            {pending ? <Spinner data-icon="inline-start" /> : <Icon data-icon="inline-start" />}
            {copy.confirm}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
