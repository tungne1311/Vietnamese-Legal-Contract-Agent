"use client";

import { AlertCircleIcon, CheckIcon, PencilIcon, XIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage, type Schemas } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import { draftText } from "@/lib/track-changes";

type Action = Schemas["DecisionRequest"]["action"];
type Mode = "idle" | "reject" | "edit";

/**
 * Chấp nhận / Từ chối (bắt buộc lý do) / Sửa rồi chấp nhận (bắt buộc câu sửa) — docs/decisions.md.
 * Đổi ý là thêm quyết định mới; bấm lại đúng quyết định hiện hành thì không ghi thêm.
 */
export function DecisionPanel({
  finding,
  illegal = false,
}: {
  finding: Schemas["FindingOut"];
  /** Cảnh báo trái luật (việc 5.3): từ chối thì lý do càng phải rõ — trưởng phòng thấy cảnh báo riêng. */
  illegal?: boolean;
}) {
  const router = useRouter();
  const current = finding.decision?.action ?? null;
  const [mode, setMode] = useState<Mode>("idle");
  const [reason, setReason] = useState("");
  const [edited, setEdited] = useState(() => draftText(finding));
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function decide(action: Action, body: { reason?: string; edited_text?: string } = {}) {
    setError(null);
    startTransition(async () => {
      try {
        const { error: problem, response } = await api.POST("/findings/{finding_id}/decisions", {
          params: { path: { finding_id: finding.id } },
          body: { action, reason: body.reason || null, edited_text: body.edited_text ?? null },
        });
        if (response.status === 401) {
          router.replace(loginPath(window.location.pathname));
          return;
        }
        if (!response.ok) {
          setError(errorMessage(response.status, problem));
          return;
        }
        setMode("idle");
        router.refresh();
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  const titleId = `finding-${finding.id}-title`;

  return (
    <div className="flex flex-col gap-3">
      {mode === "idle" ? (
        <div role="group" aria-labelledby={titleId} className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant={current === "chap_nhan" ? "default" : "outline"}
            aria-pressed={current === "chap_nhan"}
            disabled={pending}
            onClick={() => decide("chap_nhan")}
          >
            {pending ? <Spinner data-icon="inline-start" /> : <CheckIcon data-icon="inline-start" />}
            Chấp nhận
          </Button>
          <Button
            size="sm"
            variant={current === "tu_choi" ? "default" : "outline"}
            aria-pressed={current === "tu_choi"}
            disabled={pending}
            onClick={() => {
              setReason(finding.decision?.action === "tu_choi" ? (finding.decision.reason ?? "") : "");
              setMode("reject");
            }}
          >
            <XIcon data-icon="inline-start" />
            Từ chối
          </Button>
          <Button
            size="sm"
            variant={current === "sua_chap_nhan" ? "default" : "outline"}
            aria-pressed={current === "sua_chap_nhan"}
            disabled={pending}
            onClick={() => {
              setEdited(draftText(finding));
              setReason("");
              setMode("edit");
            }}
          >
            <PencilIcon data-icon="inline-start" />
            Sửa
          </Button>
        </div>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (mode === "reject") decide("tu_choi", { reason: reason.trim() });
            else decide("sua_chap_nhan", { edited_text: edited.trim(), reason: reason.trim() });
          }}
        >
          <FieldGroup className="gap-3">
            {mode === "edit" ? (
              <Field>
                <FieldLabel htmlFor={`edit-${finding.id}`}>
                  {finding.method === "missing" ? "Điều khoản sẽ chèn" : "Câu / điều khoản sau khi sửa"}
                </FieldLabel>
                <Textarea
                  id={`edit-${finding.id}`}
                  value={edited}
                  onChange={(event) => setEdited(event.target.value)}
                  required
                  rows={5}
                  className="font-serif"
                  placeholder={finding.method === "missing" && finding.fix ? `Soạn điều khoản sẽ chèn. Hướng sửa: ${finding.fix}` : undefined}
                  autoFocus
                />
              </Field>
            ) : null}
            <Field>
              <FieldLabel htmlFor={`reason-${finding.id}`}>
                {mode === "reject" ? "Lý do từ chối" : "Ghi chú (không bắt buộc)"}
              </FieldLabel>
              <Textarea
                id={`reason-${finding.id}`}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                required={mode === "reject"}
                rows={2}
                placeholder={
                  mode !== "reject"
                    ? undefined
                    : illegal
                      ? "vd: Điều khoản đã đúng mức luật định vì …"
                      : "vd: Đã thương lượng với đối tác, chấp nhận điều khoản này"
                }
                autoFocus={mode === "reject"}
              />
              {mode === "reject" ? (
                <FieldDescription>
                  {illegal
                    ? "Đây là cảnh báo trái luật: ghi rõ vì sao điều khoản không trái luật hoặc vì sao vẫn giữ. Trưởng phòng thấy cảnh báo riêng và lý do này khi duyệt."
                    : "Trưởng phòng xem được lý do này khi duyệt hợp đồng."}
                </FieldDescription>
              ) : null}
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button
                type="submit"
                size="sm"
                disabled={pending || (mode === "reject" ? !reason.trim() : !edited.trim())}
              >
                {pending ? <Spinner data-icon="inline-start" /> : null}
                {mode === "reject" ? "Từ chối đề xuất" : "Lưu và chấp nhận"}
              </Button>
              <Button type="button" size="sm" variant="ghost" disabled={pending} onClick={() => setMode("idle")}>
                Hủy
              </Button>
            </div>
          </FieldGroup>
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
