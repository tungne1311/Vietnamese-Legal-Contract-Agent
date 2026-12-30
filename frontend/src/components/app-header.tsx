import Link from "next/link";

import { MainNav } from "@/components/main-nav";
import { UserMenu, type UserMenuProps } from "@/components/user-menu";
import { HOME_PATH } from "@/lib/auth/paths";
import { navItemsFor } from "@/lib/auth/roles";

export function AppHeader({ user }: { user: UserMenuProps }) {
  // Chỉ chuyển dữ liệu cần hiển thị sang Client Components (href, nhãn), không chuyển cả bảng quyền.
  const items = navItemsFor(user.role).map(({ href, label, also }) => ({ href, label, also }));
  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      {/* Điện thoại: tên ứng dụng + tài khoản ở hàng trên, điều hướng ở hàng dưới. */}
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 sm:h-14 sm:flex-nowrap sm:gap-8 sm:px-6 sm:py-0">
        <Link
          href={HOME_PATH}
          className="shrink-0 rounded-sm text-sm font-semibold outline-none transition-colors hover:text-primary focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Rà soát hợp đồng
        </Link>
        <div className="order-last -mx-2.5 w-full sm:order-none sm:mx-0 sm:w-auto">
          <MainNav items={items} />
        </div>
        <div className="ml-auto">
          <UserMenu {...user} />
        </div>
      </div>
    </header>
  );
}
