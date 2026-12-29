import type { Metadata } from "next";
import Link from "next/link";

import { AuditLog, AuditPager } from "@/components/audit-log";
import { NoAccess } from "@/components/no-access";
import { Button, buttonVariants } from "@/components/ui/button";
import { ROLE_LABELS } from "@/lib/api/labels";
import { ALL_GROUPS, apiGroup, DEFAULT_GROUP, GROUP_LABELS, parseFilters, type AuditGroup } from "@/lib/audit";
import { requireAccess, serverApi } from "@/lib/server/session";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Nhật ký" };

const PAGE_SIZE = 50;

const SELECT_CLASS =
  "h-8 rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none transition-colors focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

/** Toàn bộ nhật ký (việc 4.4) — chỉ trưởng phòng; backend cũng chặn (403). */
export default async function AuditPage({ searchParams }: Props) {
  const { allowed } = await requireAccess("/audit");
  if (!allowed) return <NoAccess what="nhật ký" />;
  const filters = parseFilters(await searchParams);

  const api = await serverApi();
  const [log, users] = await Promise.all([
    api.GET("/audit", {
      params: {
        query: { group: apiGroup(filters.group), actor_id: filters.actorId, before: filters.before, limit: PAGE_SIZE },
      },
      cache: "no-store",
    }),
    api.GET("/users", { cache: "no-store" }),
  ]);
  if (!log.data) throw new Error(`GET /audit trả mã ${log.response.status}`);
  if (!users.data) throw new Error(`GET /users trả mã ${users.response.status}`);
  const group = filters.group ?? DEFAULT_GROUP;
  const filtered = group !== DEFAULT_GROUP || filters.actorId !== undefined;

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Nhật ký</h1>
        <p className="text-sm text-muted-foreground">
          Ai làm gì, lúc nào: tải lên, rà soát, quyết định, trình, duyệt, đăng nhập. Mới nhất trước; nhật ký
          chỉ thêm, không ai sửa hay xóa được — kể cả khi hợp đồng đã bị xóa. Mặc định hiện việc với hợp
          đồng; chọn nhóm “Đăng nhập, tài khoản” hoặc “Tất cả” để xem phần còn lại.
        </p>
      </div>

      {/* GET form: bộ lọc nằm trên địa chỉ trang, gửi lại / đánh dấu trang được */}
      <form method="get" action="/audit" className="flex flex-wrap items-end gap-3" aria-label="Lọc nhật ký">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          Nhóm
          <select name="group" defaultValue={group} className={SELECT_CLASS}>
            {(Object.keys(GROUP_LABELS) as AuditGroup[]).map((value) => (
              <option key={value} value={value}>
                {GROUP_LABELS[value]}
              </option>
            ))}
            <option value={ALL_GROUPS}>Tất cả</option>
          </select>
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          Người làm
          <select name="actor" defaultValue={filters.actorId ?? ""} className={SELECT_CLASS}>
            <option value="">Tất cả</option>
            {users.data.map((user) => (
              <option key={user.id} value={user.id}>
                {user.full_name} ({ROLE_LABELS[user.role].toLocaleLowerCase("vi-VN")})
              </option>
            ))}
          </select>
        </label>
        <Button type="submit" variant="outline">
          Lọc
        </Button>
        {filtered ? (
          <Link href="/audit" className={cn(buttonVariants({ variant: "ghost" }))}>
            Bỏ lọc
          </Link>
        ) : null}
      </form>

      <AuditLog entries={log.data.entries} showContract />
      <AuditPager path="/audit" filters={filters} nextBefore={log.data.next_before} />
    </>
  );
}
