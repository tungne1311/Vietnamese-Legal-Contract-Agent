"use client";

import { AlertCircleIcon, EyeIcon, EyeOffIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useActionState, useEffect, useRef, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group";
import { Spinner } from "@/components/ui/spinner";
import { api } from "@/lib/api/client";
import { loginErrorMessage, NETWORK_ERROR } from "@/lib/auth/login-error";

type State = { error: string | null; email: string; signedIn: boolean };

const INITIAL: State = { error: null, email: "", signedIn: false };

/**
 * Form gửi từ trình duyệt tới `/api/auth/login` (không qua Server Action): backend đặt cookie phiên
 * cho trình duyệt, và giao diện báo backend IP thật của người dùng để chặn đăng nhập sai theo IP.
 */
export function LoginForm({ next }: { next: string }) {
  const router = useRouter();
  const passwordRef = useRef<HTMLInputElement>(null);
  const [showPassword, setShowPassword] = useState(false);

  // Đánh thức API ngay khi trang mở: trên Cloud Run, API tự tắt sau ~15 phút không dùng và khởi động
  // lại mất ~40 giây. Gọi /health (công khai, không chạm cơ sở dữ liệu) để máy khởi động trong lúc
  // người dùng gõ email, mật khẩu — bấm "Đăng nhập" thì máy đã gần sẵn sàng. Không chờ kết quả.
  useEffect(() => {
    api.GET("/health", { cache: "no-store" }).catch(() => {});
  }, []);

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
            className="h-10"
          />
        </Field>
        <Field data-invalid={invalid}>
          <FieldLabel htmlFor="password">Mật khẩu</FieldLabel>
          <InputGroup className="h-10">
            <InputGroupInput
              ref={passwordRef}
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              aria-invalid={invalid}
            />
            <InputGroupAddon align="inline-end">
              <InputGroupButton
                size="icon-xs"
                aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((shown) => !shown)}
              >
                {showPassword ? <EyeOffIcon /> : <EyeIcon />}
              </InputGroupButton>
            </InputGroupAddon>
          </InputGroup>
        </Field>
        <Button type="submit" size="lg" className="h-10" disabled={busy}>
          {busy ? <Spinner data-icon="inline-start" /> : null}
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </Button>
      </FieldGroup>
    </form>
  );
}
