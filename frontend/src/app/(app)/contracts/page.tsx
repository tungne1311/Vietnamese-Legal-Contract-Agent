import { FileTextIcon } from "lucide-react";
import type { Metadata } from "next";

import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { requireAccess } from "@/lib/server/session";

export const metadata: Metadata = { title: "Hợp đồng" };

// Việc 3.2 thay phần này bằng danh sách hợp đồng và ô tải hợp đồng lên.
export default async function ContractsPage() {
  const { user } = await requireAccess("/contracts");
  const manager = user.role === "truong_phong";
  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Hợp đồng</h1>
        <p className="text-sm text-muted-foreground">
          {manager
            ? "Hợp đồng của mọi chuyên viên trong phòng."
            : "Hợp đồng bạn đã tải lên để rà soát."}
        </p>
      </div>
      <Empty className="border">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <FileTextIcon />
          </EmptyMedia>
          <EmptyTitle>Danh sách hợp đồng đang được xây dựng</EmptyTitle>
          <EmptyDescription>
            Tải hợp đồng lên và xem trạng thái rà soát sẽ có ở đây trong bản tiếp theo.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    </>
  );
}
