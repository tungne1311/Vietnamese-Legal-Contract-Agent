import assert from "node:assert/strict";
import { test } from "node:test";

import { formSummary, libraryCounts } from "./memory.ts";

const clause = (
  status: "cho_duyet" | "da_duyet" | "tu_choi" | "ngung_dung",
  contract_type: "dich_vu" | "lao_dong" = "dich_vu",
) => ({
  status,
  contract_type,
  contract_type_label: contract_type === "dich_vu" ? "Hợp đồng dịch vụ" : "Hợp đồng lao động",
});

test("đếm kho theo trạng thái, đang dùng theo loại hợp đồng", () => {
  const counts = libraryCounts([
    clause("da_duyet", "lao_dong"),
    clause("da_duyet"),
    clause("da_duyet"),
    clause("cho_duyet"),
    clause("ngung_dung"),
    clause("tu_choi"),
  ]);
  assert.deepEqual(
    { waiting: counts.waiting, inUse: counts.inUse, retired: counts.retired, rejected: counts.rejected },
    { waiting: 1, inUse: 3, retired: 1, rejected: 1 },
  );
  assert.deepEqual(counts.byType, [
    { contractType: "dich_vu", label: "Hợp đồng dịch vụ", count: 2 },
    { contractType: "lao_dong", label: "Hợp đồng lao động", count: 1 },
  ]);
  assert.deepEqual(libraryCounts([]).byType, []);
});

test("tóm tắt phiếu soạn dự thảo", () => {
  const form = { blanks: 39, fields: [{ required: true }, { required: false }, { required: true }] };
  assert.equal(formSummary(form as never), "3 thông tin (2 bắt buộc) · 39 ô trống [●] trong mẫu");
});
