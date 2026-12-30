"use client";

import { AlertCircleIcon, CheckIcon, LayersIcon, PlayIcon, RotateCcwIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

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
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { ApiError, type Schemas } from "@/lib/api/client";
import { streamReview } from "@/lib/api/review-stream";
import { reuseProgress, type ReviewScope } from "@/lib/rereview";

type Step = Pick<Schemas["StepEvent"], "step" | "label" | "status" | "reuse">;
type Party = "A" | "B";

/**
 * Chạy rà soát và hiện tiến độ từng bước (Server-Sent Events, docs/review-api.md). Rời trang giữa
 * chừng thì lần rà soát vẫn chạy nốt ở máy chủ và lưu kết quả.
 *
 * Bản sửa của một bản đã rà soát (việc 5.2, docs/rereview.md): mặc định chỉ rà soát phần đã đổi,
 * phần không đổi giữ đề xuất và quyết định của lần trước; vẫn chọn được rà soát toàn bộ.
 */
export function RunReview({
  contractId,
  versionNo,
  xParty,
  rerun,
  baseVersionNo,
  duration,
}: {
  contractId: number;
  versionNo: number;
  /** X là bên nào theo bộ đọc; null = chưa nhận ra, người dùng phải chọn. */
  xParty: Party | null;
  /** Đã có kết quả: hỏi lại trước khi chạy (tốn chi phí, phải quyết định lại). */
  rerun: boolean;
  /** Bản trước đã rà soát mà lần này dùng lại được kết quả; null: rà soát toàn bộ. */
  baseVersionNo: number | null;
  /** Thời gian dự kiến theo độ dài hợp đồng ("2–3 phút", "5–10 phút" — reviewDuration). */
  duration: string;
}) {
  const router = useRouter();
  const [party, setParty] = useState<Party | null>(null);
  const [running, setRunning] = useState(false);
  const [steps, setSteps] = useState<Step[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [now, setNow] = useState(0);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  async function start(scope: ReviewScope = "thay_doi") {
    setRunning(true);
    setSteps([]);
    setError(null);
    setStartedAt(Date.now());
    setNow(Date.now());
    try {
      const body = { scope, ...(xParty === null && party ? { x_party: party } : {}) };
      for await (const event of streamReview(contractId, versionNo, { body })) {
        if (event.type === "step") {
          setSteps((previous) => {
            const rest = previous.filter((step) => step.step !== event.step);
            return [...rest, { step: event.step, label: event.label, status: event.status, reuse: event.reuse }];
          });
        } else if (event.type === "error") {
          setError(event.message);
          setRunning(false);
          router.refresh();
          return;
        }
      }
      // Xong (sự kiện "done") hoặc luồng đóng: tải lại để hiện kết quả đã lưu
      setRunning(false);
      router.refresh();
    } catch (caught) {
      setRunning(false);
      setError(caught instanceof ApiError ? caught.message : "Mất kết nối với máy chủ. Lần rà soát vẫn chạy tiếp; tải lại trang sau ít phút để xem kết quả.");
      router.refresh();
    }
  }

  const needsParty = xParty === null && !party;
  const seconds = startedAt ? Math.max(0, Math.round((now - startedAt) / 1000)) : 0;

  if (running) {
    return (
      <div className="flex flex-col gap-3 rounded-xl border bg-card p-4" aria-live="polite">
        <p className="flex items-center gap-2 text-sm font-medium">
          <Spinner />
          Đang rà soát… <span className="font-normal text-muted-foreground tabular-nums">{seconds} giây</span>
        </p>
        <ol className="flex flex-col gap-1 text-sm">
          {steps.map((step) => (
            <li key={step.step} className="flex items-center gap-2">
              {step.status === "xong" ? (
                <CheckIcon className="size-4 text-muted-foreground" aria-hidden="true" />
              ) : (
                <Spinner className="size-4" />
              )}
              <span className={step.status === "xong" ? "text-muted-foreground" : undefined}>
                {step.label}
                {step.reuse ? <span className="block text-xs">{reuseProgress(step.reuse)}</span> : null}
              </span>
            </li>
          ))}
        </ol>
        <p className="text-xs text-muted-foreground">
          Thường mất {duration}. Có thể rời trang: lần rà soát vẫn chạy tiếp và lưu kết quả.
        </p>
      </div>
    );
  }

  const incremental = !rerun && baseVersionNo !== null;
  const button = (
    // Đã có kết quả thì việc chính là quyết định rồi trình; rà soát lại là việc phụ
    <Button variant={rerun ? "outline" : "default"} disabled={needsParty} onClick={rerun ? undefined : () => start()}>
      {rerun ? <RotateCcwIcon data-icon="inline-start" /> : <PlayIcon data-icon="inline-start" />}
      {rerun ? "Rà soát lại" : incremental ? "Rà soát phần đã đổi" : "Rà soát hợp đồng"}
    </Button>
  );

  return (
    <div className="flex flex-col items-start gap-3">
      {xParty === null ? (
        <div className="flex flex-col gap-1.5">
          <p className="text-sm">
            Chưa nhận ra Tập đoàn X là bên nào trong hợp đồng. Chọn trước khi rà soát:
          </p>
          <ToggleGroup
            variant="outline"
            value={party ? [party] : []}
            onValueChange={(value) => setParty((value[0] as Party | undefined) ?? null)}
            aria-label="Tập đoàn X là"
          >
            <ToggleGroupItem value="A">X là Bên A</ToggleGroupItem>
            <ToggleGroupItem value="B">X là Bên B</ToggleGroupItem>
          </ToggleGroup>
        </div>
      ) : null}

      {rerun ? (
        <AlertDialog>
          <AlertDialogTrigger render={button} />
          <AlertDialogContent className="sm:max-w-md">
            <AlertDialogHeader>
              <AlertDialogTitle>Rà soát lại hợp đồng này?</AlertDialogTitle>
              <AlertDialogDescription>
                Lần rà soát mới gọi lại mô hình ngôn ngữ (mất {duration}, có chi phí) và thay kết quả hiện
                tại. Các quyết định đã ghi vẫn được lưu trong lịch sử, nhưng đề xuất mới cần quyết định
                lại.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Thôi</AlertDialogCancel>
              <AlertDialogAction onClick={() => start("toan_bo")}>Rà soát lại</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      ) : incremental ? (
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap gap-2">
            {button}
            <Button variant="outline" disabled={needsParty} onClick={() => start("toan_bo")}>
              <LayersIcon data-icon="inline-start" />
              Rà soát toàn bộ
            </Button>
          </div>
          <p className="max-w-prose text-xs text-muted-foreground">
            Phiên bản {baseVersionNo} đã được rà soát: chỉ hỏi lại các Điều đã sửa hoặc thêm; phần không đổi
            giữ đề xuất và quyết định của lần đó.
          </p>
        </div>
      ) : (
        button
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
