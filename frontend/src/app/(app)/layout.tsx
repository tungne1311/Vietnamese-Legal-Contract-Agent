import { AppHeader } from "@/components/app-header";
import { requireUser } from "@/lib/server/session";

/**
 * Khung chung của mọi trang sau đăng nhập. Layout không dựng lại khi chuyển trang, nên mỗi trang
 * vẫn tự gọi requireUser / requireAccess (Next.js khuyên kiểm tra quyền sát dữ liệu, không chỉ ở
 * layout). Gọi nhiều lần trong một lần dựng chỉ hỏi backend một lần (React `cache`).
 */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-background px-3 py-2 text-sm font-medium focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:ring-3 focus:ring-ring/50"
      >
        Bỏ qua, tới nội dung chính
      </a>
      <AppHeader user={{ fullName: user.full_name, email: user.email, role: user.role }} />
      <main id="main" className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-8 sm:px-6">
        {children}
      </main>
    </div>
  );
}
