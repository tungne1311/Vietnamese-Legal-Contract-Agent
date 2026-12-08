import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { ClauseExample } from "@/components/clause-example";
import { safeNextPath } from "@/lib/auth/paths";
import { getCurrentUser } from "@/lib/server/session";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Đăng nhập" };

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
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      <aside className="hidden flex-col justify-between gap-10 border-r bg-muted px-12 py-10 lg:flex">
        <div className="flex flex-col gap-1">
          <p className="text-base font-semibold">Rà soát hợp đồng</p>
          <p className="text-sm text-muted-foreground">Phòng Pháp chế, Tập đoàn X</p>
        </div>

        <div className="flex max-w-xl flex-col gap-6">
          <p className="text-2xl leading-snug font-semibold text-balance">
            {/* Khoảng trắng không ngắt dòng: "Tập đoàn X" luôn nằm trên một dòng */}
            Đọc hợp đồng mua bán, dịch vụ, lao động; chỉ ra điều khoản bất lợi cho Tập&nbsp;đoàn&nbsp;X
            và đề xuất câu sửa kèm căn cứ luật.
          </p>
          <ClauseExample />
        </div>

        <p className="max-w-xl text-sm text-muted-foreground">
          Kết quả là gợi ý để chuyên viên pháp chế xem xét, không phải ý kiến pháp lý.
        </p>
      </aside>

      <main className="flex items-center justify-center px-4 py-12 sm:px-8">
        <div className="flex w-full max-w-sm flex-col gap-8">
          <div className="flex flex-col gap-2">
            <p className="text-sm font-semibold lg:hidden">Rà soát hợp đồng</p>
            <h1 className="text-2xl font-semibold">Đăng nhập</h1>
            <p className="text-sm text-muted-foreground">
              Dùng email công ty và mật khẩu được cấp. Quên mật khẩu thì nhờ quản trị đặt lại.
            </p>
          </div>
          <LoginForm next={nextPath} />
        </div>
      </main>
    </div>
  );
}
