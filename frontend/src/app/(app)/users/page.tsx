import type { Metadata } from "next";

import { NoAccess } from "@/components/no-access";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ROLE_LABELS } from "@/lib/api/labels";
import { formatDateTime } from "@/lib/format";
import { requireAccess, serverApi } from "@/lib/server/session";

export const metadata: Metadata = { title: "Tài khoản" };

export default async function UsersPage() {
  const { allowed } = await requireAccess("/users");
  if (!allowed) return <NoAccess what="danh sách tài khoản" />;

  const { data, response } = await (await serverApi()).GET("/users", { cache: "no-store" });
  if (!data) throw new Error(`GET /users trả mã ${response.status}`);

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Tài khoản</h1>
        <p className="text-sm text-muted-foreground">
          Tài khoản do quản trị tạo bằng dòng lệnh; không có trang tự đăng ký.
        </p>
      </div>
      <div className="rounded-lg border bg-card">
        <Table>
          <TableCaption className="sr-only">Danh sách tài khoản</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Họ tên</TableHead>
              <TableHead>Email</TableHead>
              <TableHead>Vai trò</TableHead>
              <TableHead>Trạng thái</TableHead>
              <TableHead>Đăng nhập gần nhất</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.map((user) => (
              <TableRow key={user.id}>
                <TableCell className="font-medium">{user.full_name}</TableCell>
                <TableCell>{user.email}</TableCell>
                <TableCell>{ROLE_LABELS[user.role]}</TableCell>
                <TableCell>
                  {user.is_active ? (
                    <Badge variant="secondary">Đang hoạt động</Badge>
                  ) : (
                    <Badge variant="outline">Ngừng</Badge>
                  )}
                </TableCell>
                <TableCell className="text-muted-foreground tabular-nums">
                  {user.last_login_at ? formatDateTime(user.last_login_at) : "Chưa đăng nhập"}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}
