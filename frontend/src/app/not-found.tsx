import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { HOME_PATH } from "@/lib/auth/paths";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh items-center justify-center px-4">
      <Empty>
        <EmptyHeader>
          <EmptyTitle>
            <h1>Không tìm thấy trang</h1>
          </EmptyTitle>
          <EmptyDescription>Đường dẫn sai hoặc trang đã bị xóa.</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button render={<Link href={HOME_PATH} />} nativeButton={false} variant="outline">
            Về danh sách hợp đồng
          </Button>
        </EmptyContent>
      </Empty>
    </main>
  );
}
