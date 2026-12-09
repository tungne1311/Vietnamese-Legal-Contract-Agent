"use client";

import { AlertCircleIcon, Trash2Icon } from "lucide-react";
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
import { Spinner } from "@/components/ui/spinner";
import { api, errorMessage } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import { DELETED_PATH } from "@/lib/contracts";

/**
 * Xóa hẳn hợp đồng theo yêu cầu (việc 4.5) — chỉ trưởng phòng; máy chủ kiểm tra lại. Phải đánh dấu
 * "tôi hiểu" mới bấm được: xóa xong không khôi phục được từ ứng dụng.
 */
export function DeleteContract({ contractId, title }: { contractId: number; title: string }) {
  const router = useRouter();
  const confirmId = useId();
  const [open, setOpen] = useState(false);
  const [understood, setUnderstood] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function remove() {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.DELETE("/contracts/{contract_id}", {
          params: { path: { contract_id: contractId } },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        router.replace(DELETED_PATH);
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
        if (next) {
          setError(null);
          setUnderstood(false);
        }
      }}
    >
      <AlertDialogTrigger
        render={
          <Button variant="ghost" size="sm" className="text-destructive hover:bg-destructive/10 hover:text-destructive">
            <Trash2Icon data-icon="inline-start" />
            Xóa hợp đồng
          </Button>
        }
      />
      <AlertDialogContent className="sm:max-w-md">
        <AlertDialogHeader>
          <AlertDialogTitle>Xóa hẳn hợp đồng này?</AlertDialogTitle>
          <AlertDialogDescription>
            “{title}” cùng mọi phiên bản, file gốc và file bản đã duyệt, kết quả rà soát, quyết định, lịch sử trình
            duyệt sẽ bị xóa khỏi hệ thống và không khôi phục được từ ứng dụng. Nhật ký vẫn ghi ai xóa, lúc nào (không
            có nội dung hợp đồng). Bản sao lưu tự động của máy chủ tự hết hạn sau 7 ngày.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className="flex items-start gap-2">
          <input
            id={confirmId}
            type="checkbox"
            checked={understood}
            onChange={(event) => setUnderstood(event.target.checked)}
            disabled={pending}
            className="mt-0.5 size-4 shrink-0 accent-destructive"
          />
          <label htmlFor={confirmId} className="text-sm">
            Tôi hiểu dữ liệu bị xóa hẳn. Chỉ xóa khi có yêu cầu xóa dữ liệu.
          </label>
        </div>
        {error ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Thôi</AlertDialogCancel>
          <Button variant="destructive" onClick={remove} disabled={pending || !understood}>
            {pending ? <Spinner data-icon="inline-start" /> : <Trash2Icon data-icon="inline-start" />}
            Xóa hẳn
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
