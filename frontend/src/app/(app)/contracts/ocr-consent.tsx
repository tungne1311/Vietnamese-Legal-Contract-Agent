"use client";

import { AlertCircleIcon, ScanTextIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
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

type Props = {
  contractId: number;
  versionNo: number;
  /** Lời báo của backend: dữ liệu nào được gửi đi đâu (ocr_notice). */
  notice: string | null;
  /** "Đọc lại" khi lần đọc trước lỗi. */
  retry?: boolean;
  /** Mở sẵn hộp xác nhận (ngay sau khi tải lên một bản scan). */
  defaultOpen?: boolean;
  /** Đọc xong: nơi gọi cập nhật phần của mình (vd khung "Đã tải lên" — router.refresh không đổi được). */
  onRead?: () => void | Promise<void>;
};

const DEFAULT_NOTICE =
  "Bản scan sẽ được gửi tới Google Document AI để nhận dạng chữ. Chỉ gửi khi bạn đồng ý.";

/**
 * Bản scan chỉ được gửi đi OCR khi người dùng đồng ý — backend ghi nhận ai đồng ý, lúc nào trước khi
 * gửi (docs/upload.md). Hộp xác nhận hiện nguyên văn lời báo của backend.
 */
export function OcrConsent({ contractId, versionNo, notice, retry = false, defaultOpen = false, onRead }: Props) {
  const router = useRouter();
  const [open, setOpen] = useState(defaultOpen);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function consent() {
    setError(null);
    startTransition(async () => {
      try {
        const { error: body, response } = await api.POST(
          "/contracts/{contract_id}/versions/{version_no}/ocr",
          { params: { path: { contract_id: contractId, version_no: versionNo } } },
        );
        if (!response.ok) {
          setError(errorMessage(response.status, body));
          return;
        }
        setOpen(false);
        await onRead?.();
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <AlertDialog open={open} onOpenChange={(next) => !pending && setOpen(next)}>
      <AlertDialogTrigger render={<Button variant="outline" size="sm" />}>
        <ScanTextIcon data-icon="inline-start" />
        {retry ? "Đọc lại bản scan" : "Đồng ý đọc bản scan"}
      </AlertDialogTrigger>
      <AlertDialogContent className="sm:max-w-md">
        <AlertDialogHeader>
          <AlertDialogTitle>Gửi bản scan đi nhận dạng chữ?</AlertDialogTitle>
          <AlertDialogDescription>{notice ?? DEFAULT_NOTICE}</AlertDialogDescription>
        </AlertDialogHeader>
        {error ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Để sau</AlertDialogCancel>
          <AlertDialogAction onClick={consent} disabled={pending}>
            {pending ? <Spinner data-icon="inline-start" /> : null}
            {pending ? "Đang đọc bản scan…" : "Đồng ý và đọc"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
