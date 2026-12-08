"use client";

import { AlertCircleIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useActionState, useRef } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { api } from "@/lib/api/client";
import { loginErrorMessage, NETWORK_ERROR } from "@/lib/auth/login-error";

type State = { error: string | null; email: string; signedIn: boolean };

const INITIAL: State = { error: null, email: "", signedIn: false };

/**
 * Form gửi thẳng từ trình duyệt tới `/api/auth/login` (không qua Server Action): backend đặt cookie
 * phiên cho trình duyệt, và đếm lần đăng nhập sai theo IP thật của người dùng — qua Server Action
 * thì mọi người dùng chung IP của máy chủ Next.js.
 */
export function LoginForm({ next }: { next: string }) {
  const router = useRouter();
  const passwordRef = useRef<HTMLInputElement>(null);

  const [state, formAction, pending] = useActionState<State, FormData>(
    async (_previous, formData) => {
      const email = String(formData.get("email") ?? "").trim();
      const password = String(formData.get("password") ?? "");
      try {
        const { error, response } = await api.POST("/auth/login", { body: { email, password } });
        if (response.ok) {
          router.replace(next);
          router.refresh();
          return { error: null, email, signedIn: true };
        }
        // Email được giữ lại; đưa con trỏ về ô mật khẩu để nhập lại ngay.
        passwordRef.current?.focus();
        return { error: loginErrorMessage(response.status, error), email, signedIn: false };
      } catch {
        return { error: NETWORK_ERROR, email, signedIn: false };
      }
    },
    INITIAL,
  );

  // Đăng nhập xong vẫn khóa nút tới khi trang mới mở, tránh bấm hai lần.
  const busy = pending || state.signedIn;
  const invalid = state.error ? true : undefined;

  return (
    <form action={formAction}>
      <FieldGroup>
        {state.error ? (
          <Alert variant="destructive">
            <AlertCircleIcon />
            <AlertDescription>{state.error}</AlertDescription>
          </Alert>
        ) : null}
        <Field data-invalid={invalid}>
          <FieldLabel htmlFor="email">Email</FieldLabel>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="username"
            inputMode="email"
            spellCheck={false}
            autoCapitalize="none"
            required
            // React đặt lại form sau mỗi lần gửi; giữ email đã nhập khi đăng nhập sai.
            defaultValue={state.email}
            aria-invalid={invalid}
            placeholder="ten@x.example"
          />
        </Field>
        <Field data-invalid={invalid}>
          <FieldLabel htmlFor="password">Mật khẩu</FieldLabel>
          <Input
            ref={passwordRef}
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            aria-invalid={invalid}
          />
        </Field>
        <Button type="submit" size="lg" disabled={busy}>
          {busy ? <Spinner data-icon="inline-start" /> : null}
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </Button>
      </FieldGroup>
    </form>
  );
}
