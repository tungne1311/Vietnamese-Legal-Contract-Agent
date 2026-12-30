import { SectionNav } from "@/components/section-nav";
import { MEMORY_PATH, sectionItemsFor, type Role } from "@/lib/auth/roles";

/** Thanh con của "Bộ nhớ tổ chức" (việc 6.5), theo vai trò: chuyên viên không có "Ghi chú checklist". */
export function MemoryNav({ role }: { role: Role }) {
  const items = sectionItemsFor(role, MEMORY_PATH).map(({ href, label }) => ({
    href,
    label: href === MEMORY_PATH ? "Tổng quan" : label,
  }));
  return <SectionNav label="Bộ nhớ tổ chức" items={items} />;
}
