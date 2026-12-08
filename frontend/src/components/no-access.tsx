import { LockIcon } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { HOME_PATH } from "@/lib/auth/paths";

/** Trang dành cho vai trò khác. Backend cũng chặn (403), đây chỉ là lời giải thích cho người dùng. */
export function NoAccess({ what }: { what: string }) {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <LockIcon />
        </EmptyMedia>
        <EmptyTitle>Không có quyền xem {what}</EmptyTitle>
        <EmptyDescription>
          Trang này dành cho trưởng phòng. Cần xem thì nhờ trưởng phòng hoặc quản trị hỗ trợ.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button render={<Link href={HOME_PATH} />} nativeButton={false} variant="outline">
          Về danh sách hợp đồng
        </Button>
      </EmptyContent>
    </Empty>
  );
}
