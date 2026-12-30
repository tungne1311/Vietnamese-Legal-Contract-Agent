"use client";

import { AlertCircleIcon, FilePenLineIcon, InfoIcon, SparklesIcon, TriangleAlertIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { api, errorMessage } from "@/lib/api/client";
import { loginPath } from "@/lib/auth/paths";
import {
  applyIntake,
  continueHref,
  draftChanged,
  draftRequest,
  EMPTY_STATE,
  fieldLabels,
  missingRequired,
  placeholder,
  preferredFromDraft,
  rangeNote,
  REQUEST_CHARS,
  setBlank,
  setValue,
  stateFromDraft,
  type DraftClause,
  type DraftField,
  type DraftForm,
  type DraftInfo,
  type FormState,
  type Intake,
} from "@/lib/drafts";

const selectClass =
  "h-8 w-full max-w-md rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:bg-input/50 disabled:opacity-50 dark:bg-input/30 dark:disabled:bg-input/80";

type IntakeResult = { intake: Intake; added: string[]; kept: string[] };

/** Soạn tiếp một dự thảo (việc 6.5): hợp đồng, phiên bản mới nhất và phiếu của phiên bản đó. */
export type Continuing = { contractId: number; title: string; versionNo: number; info: DraftInfo };

/**
 * Phiếu soạn dự thảo (việc 6.4). Mô tả bằng lời là tùy chọn: máy đọc rồi điền sẵn phiếu (mỗi giá trị
 * là đoạn chép nguyên văn từ mô tả), người soạn xem lại. Thông tin bắt buộc còn thiếu thì hỏi lại —
 * điền, hoặc chọn để trống (dự thảo giữ ô [●]).
 *
 * `continuing` (việc 6.5): phiếu điền sẵn như phiên bản trước, không đổi loại hợp đồng, không đặt tên;
 * lưu thành phiên bản mới của hợp đồng đó.
 */
export function DraftComposer({
  forms,
  intakeEnabled,
  continuing = null,
}: {
  forms: readonly DraftForm[];
  intakeEnabled: boolean;
  continuing?: Continuing | null;
}) {
  const router = useRouter();
  const ids = useId();
  const [type, setType] = useState(continuing?.info.contract_type ?? forms[0]?.contract_type ?? "");
  const [states, setStates] = useState<Record<string, FormState>>(() => {
    const start = forms.find((f) => f.contract_type === continuing?.info.contract_type);
    return continuing && start ? { [start.contract_type]: stateFromDraft(start, continuing.info) } : {};
  });
  const [chosen, setChosen] = useState<Record<string, number[]>>(() => {
    const start = forms.find((f) => f.contract_type === continuing?.info.contract_type);
    return continuing && start ? { [start.contract_type]: preferredFromDraft(start, continuing.info) } : {};
  });
  const [title, setTitle] = useState("");
  const [request, setRequest] = useState("");
  const [intake, setIntake] = useState<IntakeResult | null>(null);
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reading, startReading] = useTransition();
  const [saving, startSaving] = useTransition();

  const form = forms.find((f) => f.contract_type === type);
  if (!form) return <p className="text-sm text-muted-foreground">Chưa có mẫu hợp đồng nào để soạn.</p>;
  const state = states[type] ?? EMPTY_STATE;
  const preferred = chosen[type] ?? [];
  const missing = missingRequired(form, state);
  const problems = intake?.intake.contract_type === type ? intake.intake.problems : {};
  const update = (next: FormState) => setStates((all) => ({ ...all, [type]: next }));
  const body = draftRequest(form, state, preferred, title, continuing?.contractId);
  // Soạn tiếp mà phiếu như phiên bản trước: máy chủ từ chối (409), nên không cho bấm
  const unchanged = continuing !== null && !draftChanged(continuing.info, body);
  const here = continuing ? continueHref(continuing.contractId) : "/drafts";

  async function guarded<T>(run: () => Promise<{ data?: T; error?: unknown; response: Response }>) {
    const { data, error: problem, response } = await run();
    if (response.status === 401) {
      router.replace(loginPath(here));
      return null;
    }
    if (!data) {
      setError(errorMessage(response.status, problem));
      return null;
    }
    return data;
  }

  function readRequest() {
    setError(null);
    startReading(async () => {
      try {
        const read = await guarded(() => api.POST("/drafts/intake", { body: { request } }));
        if (!read) return;
        // Soạn tiếp: loại hợp đồng giữ nguyên, mô tả chỉ điền thêm vào phiếu này
        const data = continuing ? { ...read, contract_type: type } : read;
        const target = forms.find((f) => f.contract_type === data.contract_type);
        if (!target) {
          setIntake({ intake: data, added: [], kept: [] });
          return;
        }
        const applied = applyIntake(target, states[target.contract_type] ?? EMPTY_STATE, data);
        setStates((all) => ({ ...all, [target.contract_type]: applied.state }));
        setType(target.contract_type);
        setIntake({ intake: data, added: applied.added, kept: applied.kept });
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  function submit() {
    setAsked(true);
    setError(null);
    if (!form || missing.length > 0 || unchanged) return;
    startSaving(async () => {
      try {
        const data = await guarded(() => api.POST("/drafts", { body }));
        if (data) router.push(`/contracts/${data.id}`);
      } catch {
        setError("Không kết nối được máy chủ. Thử lại sau ít phút.");
      }
    });
  }

  return (
    <div className="flex max-w-3xl flex-col gap-8">
      <section aria-labelledby={`${ids}-mo-ta`} className="flex flex-col gap-2">
        <h2 id={`${ids}-mo-ta`} className="text-base font-semibold">
          1. Mô tả yêu cầu <span className="font-normal text-muted-foreground">(không bắt buộc)</span>
        </h2>
        <Textarea
          aria-label="Mô tả yêu cầu soạn dự thảo"
          value={request}
          maxLength={REQUEST_CHARS}
          onChange={(event) => setRequest(event.target.value)}
          placeholder="vd Hợp đồng thuê dịch vụ vệ sinh tòa nhà X Tower 12 tháng, X là bên thuê, đối tác Công ty TNHH Sạch Việt, giá 600 triệu, ký ngày 15/1/2027"
          className="min-h-20"
          disabled={!intakeEnabled}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="outline"
            onClick={readRequest}
            disabled={!intakeEnabled || reading || request.trim().length < 5}
          >
            {reading ? <Spinner data-icon="inline-start" /> : <SparklesIcon data-icon="inline-start" />}
            Điền phiếu từ mô tả
          </Button>
          <p className="max-w-prose text-xs text-muted-foreground">
            {intakeEnabled
              ? "Mô tả được gửi tới Claude (Anthropic) sau khi thay họ tên, email, số điện thoại, dãy số dài bằng ký hiệu; tên công ty, địa chỉ vẫn được gửi. Mỗi lần đọc có một khoản phí nhỏ. Máy chỉ chép nguyên văn từ mô tả vào phiếu — bạn xem lại trước khi soạn."
              : "Máy chủ chưa cấu hình AI: điền thẳng vào phiếu bên dưới."}
          </p>
        </div>
        {intake ? <IntakeNote result={intake} forms={forms} /> : null}
      </section>

      <section aria-labelledby={`${ids}-loai`} className="flex flex-col gap-2">
        <h2 id={`${ids}-loai`} className="text-base font-semibold">
          2. Loại hợp đồng
        </h2>
        <select
          aria-label="Loại hợp đồng"
          value={type}
          onChange={(event) => setType(event.target.value)}
          className={selectClass}
          disabled={continuing !== null}
        >
          {forms.map((f) => (
            <option key={f.contract_type} value={f.contract_type}>
              {f.name}
            </option>
          ))}
        </select>
        <p className="text-sm text-muted-foreground">
          Theo mẫu {form.template} của X ({form.blanks} ô trống). {form.x_role}.
          {continuing ? " Soạn tiếp không đổi được loại hợp đồng — cần loại khác thì soạn dự thảo mới." : ""}
        </p>
      </section>

      <FieldSet>
        <FieldLegend className="text-base font-semibold">3. Thông tin điền vào mẫu</FieldLegend>
        <FieldDescription>
          Viết như thường viết: “600 triệu”, “1,2 tỷ”, “15/1/2027”. Ô để trống thì dự thảo giữ [●]. Ô có dấu * là thông
          tin bắt buộc: điền, hoặc chọn “Để trống, điền sau”.
        </FieldDescription>
        <FieldGroup className="gap-5">
          {form.fields.map((field) => (
            <DraftInput
              key={`${type}-${field.key}`}
              field={field}
              id={`${ids}-${field.key}`}
              state={state}
              problem={problems[field.key]}
              missing={asked && missing.includes(field)}
              onChange={update}
            />
          ))}
        </FieldGroup>
      </FieldSet>

      {form.preferred.length > 0 ? (
        <FieldSet>
          <FieldLegend className="text-base font-semibold">4. Điều khoản ưa dùng đã duyệt</FieldLegend>
          <FieldDescription>
            Thêm vào cuối Điều cùng loại của mẫu, đánh số tiếp. Thông tin riêng đã bỏ ([…]) thành ô [●].
          </FieldDescription>
          <ul className="flex flex-col gap-3">
            {form.preferred.map((clause) => (
              <PreferredChoice
                key={clause.id}
                clause={clause}
                id={`${ids}-dk-${clause.id}`}
                checked={preferred.includes(clause.id)}
                onChange={(on) =>
                  setChosen((all) => ({
                    ...all,
                    [type]: on ? [...preferred, clause.id] : preferred.filter((id) => id !== clause.id),
                  }))
                }
              />
            ))}
          </ul>
        </FieldSet>
      ) : null}

      <section aria-labelledby={`${ids}-soan`} className="flex flex-col gap-3">
        <h2 id={`${ids}-soan`} className="text-base font-semibold">
          {form.preferred.length > 0 ? "5" : "4"}. Soạn
        </h2>
        {continuing ? null : (
          <Field>
            <FieldLabel htmlFor={`${ids}-title`}>Tên hợp đồng (không bắt buộc)</FieldLabel>
            <Input
              id={`${ids}-title`}
              value={title}
              maxLength={300}
              onChange={(event) => setTitle(event.target.value)}
              placeholder={`Dự thảo ${form.name.toLowerCase()} – tên đối tác`}
            />
          </Field>
        )}
        {asked && missing.length > 0 ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertTitle>Còn thiếu thông tin bắt buộc</AlertTitle>
            <AlertDescription>
              {fieldLabels(
                form,
                missing.map((field) => field.key),
              ).join("; ")}{" "}
              — điền vào, hoặc chọn “Để trống, điền sau”.
            </AlertDescription>
          </Alert>
        ) : null}
        {error ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={submit} disabled={saving || unchanged} aria-describedby={`${ids}-soan-note`}>
            {saving ? <Spinner data-icon="inline-start" /> : <FilePenLineIcon data-icon="inline-start" />}
            {continuing ? `Soạn phiên bản ${continuing.versionNo + 1}` : "Soạn dự thảo"}
          </Button>
          <p id={`${ids}-soan-note`} className="max-w-prose text-xs text-muted-foreground">
            {unchanged && continuing
              ? `Phiếu chưa đổi gì so với phiên bản ${continuing.versionNo} — điền thêm hoặc sửa một thông tin trước.`
              : continuing
                ? `Máy ghép lại dự thảo từ mẫu với phiếu này, xuất file Word và tự rà soát (không dùng AI), lưu thành phiên bản ${continuing.versionNo + 1} của hợp đồng; phiên bản trước giữ nguyên. Rà soát lại bằng nút “Rà soát”.`
                : "Máy ghép dự thảo, xuất file Word và tự rà soát (không dùng AI), rồi mở trang hợp đồng mới. Rà soát đầy đủ bằng AI: nút “Rà soát” ở trang đó."}
          </p>
        </div>
      </section>
    </div>
  );
}

function IntakeNote({ result, forms }: { result: IntakeResult; forms: readonly DraftForm[] }) {
  const { intake, added, kept } = result;
  const form = forms.find((f) => f.contract_type === intake.contract_type);
  if (!form) {
    return (
      <Alert>
        <InfoIcon />
        <AlertTitle>Không nhận ra loại hợp đồng X có mẫu</AlertTitle>
        <AlertDescription>Chọn loại hợp đồng và điền phiếu bên dưới.</AlertDescription>
      </Alert>
    );
  }
  const problems = Object.keys(intake.problems);
  return (
    <div className="flex flex-col gap-2">
      <Alert>
        <SparklesIcon />
        <AlertTitle>
          {form.name}: điền {added.length} thông tin từ mô tả
        </AlertTitle>
        <AlertDescription>
          <span>
            {added.length > 0 ? `${fieldLabels(form, added).join("; ")}. ` : ""}
            Các ô này có nhãn “Từ mô tả” — kiểm lại trước khi soạn.
            {kept.length > 0 ? ` Giữ giá trị bạn đã gõ ở: ${fieldLabels(form, kept).join("; ")}.` : ""}
            {problems.length > 0 ? ` Chưa đọc được: ${fieldLabels(form, problems).join("; ")} — sửa lại ô đó.` : ""}
            {intake.dropped > 0 ? ` Bỏ ${intake.dropped} giá trị không chép đúng từ mô tả.` : ""}
          </span>
        </AlertDescription>
      </Alert>
      {intake.x_note ? (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertDescription>{intake.x_note}</AlertDescription>
        </Alert>
      ) : null}
    </div>
  );
}

function DraftInput({
  field,
  id,
  state,
  problem,
  missing,
  onChange,
}: {
  field: DraftField;
  id: string;
  state: FormState;
  problem: string | undefined;
  missing: boolean;
  onChange: (next: FormState) => void;
}) {
  const value = state.values[field.key] ?? "";
  const blank = state.blank.includes(field.key);
  const range = rangeNote(field);
  const notes = [field.hint, range].filter(Boolean).join(" · ");
  const fromRequest = state.fromRequest.includes(field.key);
  return (
    <Field data-invalid={missing || problem ? true : undefined}>
      <FieldLabel htmlFor={id} className="flex flex-wrap items-center gap-2">
        <span>
          {field.label}
          {field.required ? (
            <span className="text-destructive" aria-label="bắt buộc">
              {" "}
              *
            </span>
          ) : null}
        </span>
        {fromRequest ? <Badge variant="secondary">Từ mô tả</Badge> : null}
      </FieldLabel>
      {field.kind === "choice" ? (
        <ToggleGroup
          id={id}
          variant="outline"
          value={value ? [value] : []}
          onValueChange={(next) => onChange(setValue(state, field.key, (next[0] as string | undefined) ?? ""))}
          aria-label={field.label}
        >
          {field.options.map((option) => (
            <ToggleGroupItem key={option.value} value={option.value}>
              {option.label}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      ) : (
        <Input
          id={id}
          value={value}
          maxLength={300}
          aria-invalid={missing || problem ? true : undefined}
          disabled={blank}
          placeholder={placeholder(field)}
          onChange={(event) => onChange(setValue(state, field.key, event.target.value))}
        />
      )}
      {notes ? <FieldDescription>{notes}</FieldDescription> : null}
      {problem ? <p className="text-sm text-destructive">Chưa đọc được: {problem}</p> : null}
      {field.required && !value.trim() ? (
        <label className="flex w-fit items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={blank}
            onChange={(event) => onChange(setBlank(state, field.key, event.target.checked))}
            className="size-4 shrink-0 accent-primary"
          />
          Để trống, điền sau (dự thảo giữ ô [●])
        </label>
      ) : null}
    </Field>
  );
}

function PreferredChoice({
  clause,
  id,
  checked,
  onChange,
}: {
  clause: DraftClause;
  id: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const usable = clause.article !== null;
  return (
    <li className="flex items-start gap-2 rounded-lg border p-3">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={!usable}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-0.5 size-4 shrink-0 accent-primary"
      />
      <div className="flex min-w-0 flex-col gap-1">
        <label htmlFor={id} className="text-sm font-medium">
          {clause.title} <span className="font-normal text-muted-foreground">· {clause.clause_type_name}</span>
        </label>
        <p className="text-xs text-muted-foreground">
          {usable
            ? `Thêm vào Điều ${clause.article}${clause.article_title ? ` (${clause.article_title})` : ""}`
            : "Mẫu không có Điều cho loại điều khoản này — không thêm được"}
        </p>
        <details className="text-sm">
          <summary className="w-fit cursor-pointer text-link">Xem nguyên văn</summary>
          <p className="mt-1 whitespace-pre-line text-muted-foreground">{clause.body}</p>
        </details>
      </div>
    </li>
  );
}
