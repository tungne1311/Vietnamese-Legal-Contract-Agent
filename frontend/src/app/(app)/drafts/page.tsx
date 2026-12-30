import { AlertCircleIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { continuableDraft, CONTINUE_PARAM, parseContinue } from "@/lib/drafts";
import { requireAccess, serverApi } from "@/lib/server/session";
import { canUploadVersion } from "@/lib/versions";

import { DraftComposer, type Continuing } from "./draft-composer";

export const metadata: Metadata = { title: "Soạn dự thảo" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

/**
 * Soạn dự thảo từ hợp đồng mẫu của X (việc 6.4) — docs/drafting.md. Người soạn mô tả bằng lời (máy
 * điền sẵn phiếu) hoặc điền thẳng phiếu; thông tin chưa có thì dự thảo giữ ô [●]. Dự thảo được tự rà
 * soát và lưu thành hợp đồng mới, rà soát đầy đủ bằng nút "Rà soát" như mọi hợp đồng.
 *
 * `?soan_tiep=<mã hợp đồng>` (việc 6.5): mở lại phiếu của dự thảo đó để điền nốt — lưu thành phiên
 * bản mới của chính hợp đồng đó. Backend kiểm tra lại mọi điều kiện.
 */
export default async function DraftsPage({ searchParams }: Props) {
  const { user } = await requireAccess("/drafts");
  const contractId = parseContinue((await searchParams)[CONTINUE_PARAM]);
  const api = await serverApi();
  const [forms, contract] = await Promise.all([
    api.GET("/drafts/forms", { cache: "no-store" }),
    contractId === null
      ? null
      : api.GET("/contracts/{contract_id}", { params: { path: { contract_id: contractId } }, cache: "no-store" }),
  ]);
  if (!forms.data) throw new Error(`GET /drafts/forms trả mã ${forms.response.status}`);

  let continuing: Continuing | null = null;
  let refused: string | null = null;
  if (contract) {
    if (contract.response.status === 404) refused = "Không có hợp đồng này, hoặc bạn không mở được.";
    else if (!contract.data) throw new Error(`GET /contracts/${contractId} trả mã ${contract.response.status}`);
    else {
      const draft = continuableDraft(contract.data.versions);
      const runs = draft
        ? await api.GET("/contracts/{contract_id}/versions/{version_no}/reviews", {
            params: { path: { contract_id: contract.data.id, version_no: draft.version_no } },
            cache: "no-store",
          })
        : null;
      if (runs && !runs.data) throw new Error(`GET reviews trả mã ${runs.response.status}`);
      const running = runs?.data?.[0]?.status === "dang_chay";
      if (contract.data.created_by !== user.id) refused = "Chỉ chuyên viên phụ trách hợp đồng mới soạn tiếp được.";
      else if (!draft)
        refused =
          "Phiên bản mới nhất không phải dự thảo soạn từ phiếu — bản đó có thể đã sửa tay. Sửa tiếp trong file Word rồi tải lên phiên bản mới.";
      else if (!canUploadVersion(contract.data.status, running))
        refused = running
          ? "Hợp đồng đang được rà soát — đợi rà soát xong rồi soạn tiếp."
          : "Hợp đồng đang chờ trưởng phòng duyệt — chưa soạn tiếp được.";
      else
        continuing = {
          contractId: contract.data.id,
          title: contract.data.title,
          versionNo: draft.version_no,
          info: draft.draft,
        };
    }
  }

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">{continuing ? "Soạn tiếp dự thảo" : "Soạn dự thảo"}</h1>
        <p className="max-w-3xl text-sm text-muted-foreground">
          {continuing ? (
            <>
              Phiếu của{" "}
              <Link href={`/contracts/${continuing.contractId}`} className="text-link hover:underline">
                {continuing.title}
              </Link>{" "}
              (phiên bản {continuing.versionNo}) như lần soạn trước. Điền nốt thông tin còn thiếu hoặc sửa thông tin đã
              điền: dự thảo được ghép lại từ mẫu và lưu thành phiên bản {continuing.versionNo + 1}, so được với phiên
              bản trước.
            </>
          ) : (
            "Ghép dự thảo từ hợp đồng mẫu của Tập đoàn X: thông tin bạn đưa được điền vào đúng ô trống của mẫu, câu chữ khác của mẫu giữ nguyên. Thông tin chưa có thì dự thảo để ô [●], không tự điền. Có thể thêm các điều khoản ưa dùng đã duyệt. Dự thảo được tự rà soát rồi lưu thành một hợp đồng mới để rà soát, trình duyệt như mọi hợp đồng."
          )}
        </p>
      </div>
      {refused ? (
        <Alert variant="destructive" className="max-w-3xl">
          <AlertCircleIcon />
          <AlertTitle>Không soạn tiếp được</AlertTitle>
          <AlertDescription>
            <span>
              {refused}{" "}
              {contract?.data ? (
                <Link href={`/contracts/${contract.data.id}`} className="text-link hover:underline">
                  Về trang hợp đồng
                </Link>
              ) : (
                <Link href="/drafts" className="text-link hover:underline">
                  Soạn dự thảo mới
                </Link>
              )}
            </span>
          </AlertDescription>
        </Alert>
      ) : (
        <DraftComposer
          key={continuing?.contractId ?? "moi"}
          forms={forms.data.forms}
          intakeEnabled={forms.data.intake_enabled}
          continuing={continuing}
        />
      )}
    </>
  );
}
