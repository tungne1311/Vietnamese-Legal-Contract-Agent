"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { isActive } from "@/components/main-nav";
import { cn } from "@/lib/utils";

/**
 * Thanh con của một mục trên thanh điều hướng chính — "Bộ nhớ tổ chức" (việc 6.5): tổng quan, kho
 * điều khoản, ghi chú checklist. Mục đầu (trang tổng quan) chỉ sáng khi đúng trang đó.
 */
export function SectionNav({ label, items }: { label: string; items: { href: string; label: string }[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="-mx-1 flex flex-wrap gap-1 border-b pb-2">
      {items.map(({ href, label: text }, index) => {
        const active = index === 0 ? pathname === href : isActive(pathname, href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "inline-flex h-8 items-center rounded-md px-2.5 text-sm whitespace-nowrap text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
              active && "bg-accent font-medium text-accent-foreground hover:bg-accent hover:text-accent-foreground",
            )}
          >
            {text}
          </Link>
        );
      })}
    </nav>
  );
}
