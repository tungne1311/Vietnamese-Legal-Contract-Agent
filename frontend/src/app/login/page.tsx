import type { Metadata, Viewport } from "next";
import Image from "next/image";
import { redirect } from "next/navigation";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { safeNextPath } from "@/lib/auth/paths";
import { getCurrentUser } from "@/lib/server/session";

import assistant from "./legal-assistant.webp";
import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Đăng nhập" };

// Trang đăng nhập luôn tối (class `dark`), kể cả khi máy đặt giao diện sáng.
export const viewport: Viewport = { themeColor: "#0d111c" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next } = await searchParams;
  const nextPath = safeNextPath(typeof next === "string" ? next : null);

  // Đã đăng nhập thì vào thẳng. Backend không trả lời được thì vẫn hiện form (gửi form sẽ báo lỗi).
  const user = await getCurrentUser().catch(() => null);
  if (user) redirect(nextPath);

  return (
    <div className="dark relative isolate flex min-h-dvh flex-col overflow-hidden bg-background text-foreground">
      <Backdrop />

      <main className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-8 px-4 py-10 sm:px-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16 lg:py-16">
        <section className="flex flex-col items-center gap-2 text-center lg:gap-4">
          <div className="flex flex-col gap-1">
            <p className="text-lg font-semibold text-balance lg:text-2xl">Trợ lý rà soát hợp đồng</p>
            <p className="text-sm text-muted-foreground text-balance">
              Tự động phát hiện rủi ro và đề xuất điều khoản
            </p>
          </div>
          {/* Hình minh họa, không mang thông tin → alt rỗng */}
          <Image
            src={assistant}
            alt=""
            preload
            sizes="(min-width: 1024px) 576px, 176px"
            // Ảnh có quầng sáng trong suốt quanh robot → kéo lên sát tiêu đề như bản thiết kế
            className="w-44 lg:-mt-12 lg:w-full lg:max-w-[36rem]"
          />
        </section>

        <Card className="w-full max-w-md justify-self-center bg-card/80 shadow-2xl backdrop-blur-xl lg:justify-self-end [--card-spacing:--spacing(6)]">
          <CardHeader>
            <CardTitle className="text-2xl font-semibold">
              <h1>Đăng nhập</h1>
            </CardTitle>
            <CardDescription>Dùng email công ty và mật khẩu được cấp</CardDescription>
          </CardHeader>
          <CardContent>
            <LoginForm next={nextPath} />
          </CardContent>
        </Card>
      </main>

      <footer className="mx-auto w-full max-w-6xl px-4 pb-8 text-sm text-muted-foreground sm:px-8">
        Kết quả mang tính chất tham khảo cho chuyên viên pháp chế.
      </footer>
    </div>
  );
}

/** Quầng sáng xanh ở góc trên, tím ở góc dưới và ngôi sao trang trí — chỉ để trang trí. */
function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10">
      <div className="absolute -top-1/3 right-[-10%] size-[44rem] rounded-full bg-primary/15 blur-3xl" />
      <div className="absolute -bottom-1/3 left-[-15%] size-[40rem] rounded-full bg-[oklch(0.5_0.2_295)]/10 blur-3xl" />
      <svg
        viewBox="0 0 24 24"
        className="absolute right-[7%] bottom-[14%] hidden size-12 fill-muted-foreground/40 lg:block"
      >
        <path d="M12 0c.6 6.5 5.5 11.4 12 12-6.5.6-11.4 5.5-12 12-.6-6.5-5.5-11.4-12-12C6.5 11.4 11.4 6.5 12 0Z" />
      </svg>
    </div>
  );
}
