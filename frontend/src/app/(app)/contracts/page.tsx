import { FileTextIcon } from "lucide-react";
import type { Metadata } from "next";

import { AutoRefresh } from "@/components/auto-refresh";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { hasWorkInProgress } from "@/lib/contracts";
import { requireAccess, serverApi } from "@/lib/server/session";

import { ContractTable } from "./contract-table";
import { UploadContract } from "./upload-contract";

export const metadata: Metadata = { title: "Hợp đồng" };

// Hiện tối đa ngần này hợp đồng (mới cập nhật trước). Phân trang khi một phòng có nhiều hơn.
const PAGE_SIZE = 100;

export default async function ContractsPage() {
  const { user } = await requireAccess("/contracts");
  const manager = user.role === "truong_phong";

  const { data, response } = await (await serverApi()).GET("/contracts", {
    params: { query: { limit: PAGE_SIZE } },
    cache: "no-store",
  });
  if (!data) throw new Error(`GET /contracts trả mã ${response.status}`);

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Hợp đồng</h1>
        <p className="text-sm text-muted-foreground">
          {manager
            ? "Hợp đồng của mọi chuyên viên trong phòng, mới cập nhật trước."
            : "Hợp đồng bạn đã tải lên, mới cập nhật trước."}
        </p>
      </div>

      <UploadContract />

      {data.length > 0 ? (
        <ContractTable contracts={data} showOwner={manager} />
      ) : (
        <Empty className="border">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileTextIcon />
            </EmptyMedia>
            <EmptyTitle>Chưa có hợp đồng nào</EmptyTitle>
            <EmptyDescription>
              {manager
                ? "Hợp đồng chuyên viên tải lên sẽ hiện ở đây."
                : "Tải hợp đồng đầu tiên lên ở ô phía trên để bắt đầu rà soát."}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}

      <AutoRefresh active={hasWorkInProgress(data)} />
    </>
  );
}
