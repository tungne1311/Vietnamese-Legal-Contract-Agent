import type { Metadata } from "next";

import { requireAccess, serverApi } from "@/lib/server/session";

import { DraftComposer } from "./draft-composer";

export const metadata: Metadata = { title: "Soạn dự thảo" };

/**
 * Soạn dự thảo từ hợp đồng mẫu của X (việc 6.4) — docs/drafting.md. Người soạn mô tả bằng lời (máy
 * điền sẵn phiếu) hoặc điền thẳng phiếu; thông tin chưa có thì dự thảo giữ ô [●]. Dự thảo được tự rà
 * soát và lưu thành hợp đồng mới, rà soát đầy đủ bằng nút "Rà soát" như mọi hợp đồng.
 */
export default async function DraftsPage() {
  await requireAccess("/drafts");
  const api = await serverApi();
  const forms = await api.GET("/drafts/forms", { cache: "no-store" });
  if (!forms.data) throw new Error(`GET /drafts/forms trả mã ${forms.response.status}`);

  return (
    <>
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold">Soạn dự thảo</h1>
        <p className="max-w-3xl text-sm text-muted-foreground">
          Ghép dự thảo từ hợp đồng mẫu của Tập đoàn X: thông tin bạn đưa được điền vào đúng ô trống của mẫu, câu chữ
          khác của mẫu giữ nguyên. Thông tin chưa có thì dự thảo để ô [●], không tự điền. Có thể thêm các điều khoản ưa
          dùng đã duyệt. Dự thảo được tự rà soát rồi lưu thành một hợp đồng mới để rà soát, trình duyệt như mọi hợp
          đồng.
        </p>
      </div>
      <DraftComposer forms={forms.data.forms} intakeEnabled={forms.data.intake_enabled} />
    </>
  );
}
