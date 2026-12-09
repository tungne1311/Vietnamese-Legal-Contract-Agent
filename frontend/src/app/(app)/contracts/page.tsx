import { CircleCheckIcon, FileTextIcon } from "lucide-react";
import type { Metadata } from "next";

import { AutoRefresh } from "@/components/auto-refresh";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { DELETED_PARAM, hasWorkInProgress } from "@/lib/contracts";
import { requireAccess, serverApi } from "@/lib/server/session";

import { ApprovalQueue } from "./approval-queue";
import { ContractTable } from "./contract-table";
import { UploadContract } from "./upload-contract";

export const metadata: Metadata = { title: "Hợp đồng" };

// Hiện tối đa ngần này hợp đồng (mới cập nhật trước). Phân trang khi một phòng có nhiều hơn.
const PAGE_SIZE = 100;
// Hàng chờ của trưởng phòng lấy riêng (lọc ở máy chủ), không phụ thuộc trang danh sách
const QUEUE_SIZE = 200;

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function ContractsPage({ searchParams }: Props) {
  const { user } = await requireAccess("/contracts");
  const deleted = (await searchParams)[DELETED_PARAM] !== undefined;
  const manager = user.role === "truong_phong";

  const api = await serverApi();
  const [list, queue] = await Promise.all([
    api.GET("/contracts", { params: { query: { limit: PAGE_SIZE } }, cache: "no-store" }),
    manager
      ? api.GET("/contracts", { params: { query: { status: "da_trinh", limit: QUEUE_SIZE } }, cache: "no-store" })
      : null,
  ]);
  const data = list.data;
  if (!data) throw new Error(`GET /contracts trả mã ${list.response.status}`);
  if (queue && !queue.data) throw new Error(`GET /contracts?status=da_trinh trả mã ${queue.response.status}`);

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

      {deleted ? (
        <Alert role="status">
          <CircleCheckIcon />
          <AlertTitle>Đã xóa hẳn hợp đồng</AlertTitle>
          <AlertDescription>
            Mọi phiên bản, file, kết quả rà soát và quyết định đã bị xóa. Nhật ký vẫn giữ dòng ghi ai xóa, lúc nào.
          </AlertDescription>
        </Alert>
      ) : null}

      {queue?.data ? <ApprovalQueue contracts={queue.data} /> : null}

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
