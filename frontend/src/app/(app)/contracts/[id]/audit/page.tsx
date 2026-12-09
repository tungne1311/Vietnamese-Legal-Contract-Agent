import { ArrowLeftIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { AuditLog, AuditPager } from "@/components/audit-log";
import { parseFilters } from "@/lib/audit";
import { requireAccess, serverApi } from "@/lib/server/session";

export const metadata: Metadata = { title: "Nhật ký hợp đồng" };

const PAGE_SIZE = 50;

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

/** Nhật ký một hợp đồng (việc 4.4): ai thấy hợp đồng thì xem được — backend kiểm tra lại. */
export default async function ContractAuditPage({ params, searchParams }: Props) {
  const { id } = await params;
  const contractId = Number(id);
  if (!Number.isSafeInteger(contractId) || contractId <= 0) notFound();
  await requireAccess(`/contracts/${contractId}/audit`);
  const { before } = parseFilters(await searchParams);

  const api = await serverApi();
  const path = { contract_id: contractId };
  const [contract, log] = await Promise.all([
    api.GET("/contracts/{contract_id}", { params: { path }, cache: "no-store" }),
    api.GET("/contracts/{contract_id}/audit", {
      params: { path, query: { before, limit: PAGE_SIZE } },
      cache: "no-store",
    }),
  ]);
  if (contract.response.status === 404) notFound(); // không có, hoặc hợp đồng của chuyên viên khác
  if (!contract.data) throw new Error(`GET /contracts/${contractId} trả mã ${contract.response.status}`);
  if (!log.data) throw new Error(`GET /contracts/${contractId}/audit trả mã ${log.response.status}`);

  return (
    <>
      <div className="flex flex-col gap-2">
        <Link
          href={`/contracts/${contractId}`}
          className="inline-flex w-fit items-center gap-1 rounded-sm text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <ArrowLeftIcon className="size-4" aria-hidden="true" />
          Về hợp đồng
        </Link>
        <h1 className="text-2xl font-semibold text-balance">Nhật ký: {contract.data.title}</h1>
        <p className="text-sm text-muted-foreground">
          Ai làm gì với hợp đồng này, lúc nào — mới nhất trước. Nhật ký chỉ thêm, không ai sửa hay xóa
          được.
        </p>
      </div>
      <AuditLog entries={log.data.entries} showContract={false} />
      <AuditPager path={`/contracts/${contractId}/audit`} filters={{ before }} nextBefore={log.data.next_before} />
    </>
  );
}
