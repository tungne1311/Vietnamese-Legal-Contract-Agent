"use client";

import { cn } from "@/lib/utils";
import Link from "next/link";
import { usePathname } from "next/navigation";

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** `also`: trang con của mục (vd "Kho điều khoản" thuộc "Bộ nhớ") cũng làm mục sáng lên. */
export function MainNav({ items }: { items: { href: string; label: string; also?: string[] }[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Điều hướng chính">
      <ul className="flex items-center gap-1">
        {items.map(({ href, label, also = [] }) => {
          const active = [href, ...also].some((path) => isActive(pathname, path));
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "inline-flex h-8 items-center rounded-md px-2.5 text-sm whitespace-nowrap text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
                  active && "bg-accent font-medium text-accent-foreground hover:bg-accent hover:text-accent-foreground",
                )}
              >
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
