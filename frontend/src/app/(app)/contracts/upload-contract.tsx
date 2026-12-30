"use client";

import { AlertCircleIcon, CheckCircle2Icon, FileUpIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api, API_BASE, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import { ACCEPTED_FILES, checkFile } from "@/lib/contracts";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import { compareHref } from "@/lib/versions";

import { OcrConsent } from "./ocr-consent";

type Uploaded = Schemas["ContractDetail"];

type State =
  | { step: "idle" }
  | { step: "sending"; fileName: string; size: number; percent: number }
  | { step: "reading"; fileName: string; size: number }
  | { step: "done"; contract: Uploaded }
  | { step: "error"; message: string };

type Result = { status: number; body: unknown };

/**
 * Gửi file bằng XMLHttpRequest vì `fetch` không báo được tiến độ tải lên. Đi qua `/api/contracts`
 * như mọi request khác (cookie phiên tự đi kèm).
 */
function send(
  url: string,
  file: File,
  onProgress: (percent: number) => void,
  xhrRef: { current: XMLHttpRequest | null },
) {
  return new Promise<Result>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhrRef.current = xhr;
    xhr.open("POST", url);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.upload.onload = () => onProgress(100);
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = xhr.responseText;
      }
      resolve({ status: xhr.status, body });
    };
    xhr.onerror = () => reject(new Error("network"));
    xhr.onabort = () => reject(new DOMException("aborted", "AbortError"));
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

/**
 * Tải hợp đồng mới lên; có `contractId` thì tải **bản sửa** của hợp đồng đó thành phiên bản mới
 * (việc 5.1) rồi mở trang so sánh với bản trước.
 */
export function UploadContract({ contractId }: { contractId?: number } = {}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const xhrRef = useRef<XMLHttpRequest | null>(null);
  const [state, setState] = useState<State>({ step: "idle" });
  const [dragging, setDragging] = useState(false);
  const busy = state.step === "sending" || state.step === "reading";

  async function upload(file: File) {
    const problem = checkFile(file);
    if (problem) {
      setState({ step: "error", message: problem });
      return;
    }
    const info = { fileName: file.name, size: file.size };
    setState({ step: "sending", ...info, percent: 0 });
    const url = contractId ? `${API_BASE}/contracts/${contractId}/versions` : `${API_BASE}/contracts`;
    try {
      const { status, body } = await send(
        url,
        file,
        (percent) =>
          setState(percent < 100 ? { step: "sending", ...info, percent } : { step: "reading", ...info }),
        xhrRef,
      );
      if (status === 401) {
        router.replace(loginPath(contractId ? `/contracts/${contractId}` : "/contracts"));
        return;
      }
      if (status !== 201) {
        setState({ step: "error", message: errorMessage(status, body) });
        return;
      }
      const contract = body as Uploaded;
      const added = contract.versions.at(-1);
      if (contractId && added?.read_status === "da_doc") {
        // Bản sửa đã đọc xong: xem ngay khác gì bản trước
        router.push(compareHref(contractId, added.version_no));
        return;
      }
      setState({ step: "done", contract });
      router.refresh();
    } catch (error) {
      setState(
        error instanceof DOMException && error.name === "AbortError"
          ? { step: "idle" }
          : { step: "error", message: "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại." },
      );
    } finally {
      xhrRef.current = null;
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  /** Bản scan vừa đọc xong (đồng ý OCR ở khung kết quả): lấy lại hợp đồng — tên, số Điều, cảnh báo. */
  async function scanRead(id: number) {
    const { data } = await api.GET("/contracts/{contract_id}", { params: { path: { contract_id: id } } });
    if (!data) return;
    const added = data.versions.at(-1);
    if (contractId && added?.read_status === "da_doc") {
      router.push(compareHref(contractId, added.version_no)); // như bản sửa .docx: xem ngay khác gì
      return;
    }
    setState({ step: "done", contract: data });
  }

  function pick(files: FileList | null) {
    const file = files?.[0];
    if (file && !busy) void upload(file);
  }

  return (
    <section aria-label={contractId ? "Tải phiên bản mới lên" : "Tải hợp đồng lên"} className="flex flex-col gap-3">
      <div
        onDragOver={(event) => {
          event.preventDefault();
          if (!busy) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          pick(event.dataTransfer.files);
        }}
        className={cn(
          "flex flex-col gap-4 rounded-xl border border-dashed bg-card p-5 transition-colors sm:flex-row sm:items-center",
          dragging && "border-primary bg-accent",
        )}
      >
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
          <FileUpIcon aria-hidden="true" />
        </div>

        {busy ? (
          <div className="flex min-w-0 flex-1 flex-col gap-2" aria-live="polite">
            <p className="truncate text-sm font-medium">
              {state.fileName}{" "}
              <span className="font-normal text-muted-foreground">({formatBytes(state.size)})</span>
            </p>
            <Progress value={state.step === "sending" ? state.percent : null} aria-label="Tiến độ tải lên" />
            <p className="text-sm text-muted-foreground tabular-nums">
              {state.step === "sending"
                ? `Đang tải lên… ${state.percent}%`
                : "Đang đọc hợp đồng: tách các bên, Điều, khoản…"}
            </p>
          </div>
        ) : (
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <p className="text-sm font-medium">
              {contractId
                ? "Kéo thả bản sửa của hợp đồng này vào đây, hoặc chọn file"
                : "Kéo thả hợp đồng vào đây, hoặc chọn file"}
            </p>
            <p className="text-sm text-muted-foreground">
              {contractId
                ? "Ví dụ bản đối tác gửi lại. Hệ thống so với phiên bản hiện tại; sau đó rà soát lại bản mới. "
                : null}
              .docx hoặc .pdf, tối đa 20&nbsp;MB. Bản scan chỉ được gửi đi nhận dạng chữ khi bạn đồng ý.
            </p>
          </div>
        )}

        <input
          ref={inputRef}
          id="contract-file"
          type="file"
          accept={ACCEPTED_FILES}
          className="sr-only"
          tabIndex={-1}
          aria-label="Chọn file hợp đồng"
          onChange={(event) => pick(event.currentTarget.files)}
        />
        {busy ? (
          state.step === "sending" ? (
            <Button variant="outline" onClick={() => xhrRef.current?.abort()}>
              Hủy
            </Button>
          ) : null
        ) : (
          <Button onClick={() => inputRef.current?.click()}>Chọn file</Button>
        )}
      </div>

      {state.step === "error" ? (
        <Alert variant="destructive">
          <AlertCircleIcon />
          <AlertTitle>Chưa tải lên được</AlertTitle>
          <AlertDescription>{state.message}</AlertDescription>
        </Alert>
      ) : null}

      {state.step === "done" ? (
        <UploadResult
          contract={state.contract}
          newVersion={contractId !== undefined}
          onScanRead={() => scanRead(state.contract.id)}
        />
      ) : null}
    </section>
  );
}

function UploadResult({
  contract,
  newVersion,
  onScanRead,
}: {
  contract: Uploaded;
  newVersion: boolean;
  onScanRead: () => Promise<void>;
}) {
  const version = contract.versions.at(-1);
  if (!version) return null;
  const scan = version.read_status === "can_dong_y_ocr";
  return (
    <Alert>
      <CheckCircle2Icon />
      <AlertTitle className="truncate">
        {newVersion ? `Đã tải lên phiên bản ${version.version_no}` : `Đã tải lên “${contract.title}”`}
      </AlertTitle>
      <AlertDescription>
        {scan ? (
          <div className="flex flex-col items-start gap-2">
            <span>Đây là bản scan: cần đồng ý gửi đi nhận dạng chữ thì mới rà soát được.</span>
            <OcrConsent
              contractId={contract.id}
              versionNo={version.version_no}
              notice={version.ocr_notice}
              defaultOpen
              onRead={onScanRead}
            />
          </div>
        ) : (
          <span>
            Đã đọc {version.article_count ?? 0} Điều
            {version.x_party ? `; Tập đoàn X là Bên ${version.x_party}` : ""}.
            {version.warnings.length > 0 ? ` Lưu ý: ${version.warnings.join("; ")}.` : ""}
          </span>
        )}
      </AlertDescription>
    </Alert>
  );
}
