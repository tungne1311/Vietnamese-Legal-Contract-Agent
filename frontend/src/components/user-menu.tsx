"use client";

import { LogOutIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Spinner } from "@/components/ui/spinner";
import { api } from "@/lib/api/client";
import { ROLE_LABELS } from "@/lib/api/labels";
import { LOGIN_PATH } from "@/lib/auth/paths";
import type { Role } from "@/lib/auth/roles";
import { initials } from "@/lib/format";

export type UserMenuProps = { fullName: string; email: string; role: Role };

export function UserMenu({ fullName, email, role }: UserMenuProps) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [failed, setFailed] = useState(false);

  function logout() {
    setFailed(false);
    startTransition(async () => {
      // Đăng xuất phải thu hồi được phiên ở server; lỗi mạng thì báo, không giả vờ đã đăng xuất.
      const ok = await api
        .POST("/auth/logout")
        .then(({ response }) => response.ok)
        .catch(() => false);
      if (!ok) {
        setFailed(true);
        return;
      }
      router.replace(LOGIN_PATH);
      router.refresh();
    });
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" className="h-9 gap-2 px-1.5 sm:pr-2.5" />}
        aria-label={`Tài khoản: ${fullName}`}
      >
        <Avatar className="size-7">
          <AvatarFallback className="text-xs">{initials(fullName)}</AvatarFallback>
        </Avatar>
        <span className="hidden max-w-40 truncate sm:inline md:max-w-72">{fullName}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex flex-col gap-0.5 py-1.5">
            <span className="truncate text-sm font-medium text-foreground">{fullName}</span>
            <span className="truncate">{email}</span>
            <span>{ROLE_LABELS[role]}</span>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem closeOnClick={false} disabled={pending} onClick={logout}>
            {pending ? <Spinner /> : <LogOutIcon />}
            {pending ? "Đang đăng xuất…" : "Đăng xuất"}
          </DropdownMenuItem>
          {failed ? (
            <p role="alert" className="px-1.5 py-1 text-xs text-destructive">
              Chưa đăng xuất được: không kết nối được máy chủ. Thử lại.
            </p>
          ) : null}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
