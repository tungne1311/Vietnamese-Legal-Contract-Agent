import assert from "node:assert/strict";
import { test } from "node:test";

import {
  applyIntake,
  draftRequest,
  draftSummary,
  EMPTY_STATE,
  missingRequired,
  placeholder,
  rangeNote,
  selfCheckSummary,
  setBlank,
  setValue,
  type DraftField,
  type DraftForm,
  type DraftInfo,
} from "./drafts.ts";

const field = (key: string, extra: Partial<DraftField> = {}): DraftField => ({
  key,
  label: key.toUpperCase(),
  kind: "text",
  required: false,
  hint: null,
  unit: null,
  min: null,
  max: null,
  options: [],
  example: null,
  ...extra,
});

const FORM: DraftForm = {
  contract_type: "dich_vu",
  name: "Hợp đồng dịch vụ",
  template: "MAU-DV",
  x_role: "X là bên mua hàng hoặc bên sử dụng dịch vụ (bên trả tiền)",
  blanks: 39,
  fields: [field("doi_tac", { required: true }), field("gia_tri", { kind: "money", required: true }), field("dia_diem")],
  preferred: [],
};

test("thiếu thông tin bắt buộc: hỏi lại, trừ khi chọn để trống", () => {
  assert.deepEqual(
    missingRequired(FORM, EMPTY_STATE).map((f) => f.key),
    ["doi_tac", "gia_tri"],
  );
  let state = setValue(EMPTY_STATE, "doi_tac", "  Công ty Sạch Việt ");
  state = setBlank(state, "gia_tri", true);
  assert.deepEqual(missingRequired(FORM, state), []);
  assert.deepEqual(missingRequired(FORM, setValue(EMPTY_STATE, "doi_tac", "   ")).map((f) => f.key), ["doi_tac", "gia_tri"]);
  // gõ giá trị vào ô đã chọn để trống: thôi để trống
  assert.deepEqual(setValue(state, "gia_tri", "600 triệu").blank, []);
});

test("điền từ mô tả chỉ vào ô còn trống, đánh dấu “từ mô tả” cho tới khi người soạn sửa", () => {
  const typed = setValue(EMPTY_STATE, "doi_tac", "Công ty A");
  const { state, added, kept } = applyIntake(FORM, setBlank(typed, "gia_tri", true), {
    values: { doi_tac: "Công ty B", gia_tri: "600 triệu", khong_co: "x" },
  });
  assert.deepEqual(added, ["gia_tri"]);
  assert.deepEqual(kept, ["doi_tac"]);
  assert.deepEqual(state.values, { doi_tac: "Công ty A", gia_tri: "600 triệu" });
  assert.deepEqual(state.blank, []);
  assert.deepEqual(state.fromRequest, ["gia_tri"]);
  assert.deepEqual(setValue(state, "gia_tri", "700 triệu").fromRequest, []);
  // cùng giá trị thì không báo "giữ giá trị bạn đã gõ"
  assert.deepEqual(applyIntake(FORM, typed, { values: { doi_tac: " Công ty A " } }).kept, []);
});

test("thân request: chỉ ô có giá trị, để trống chỉ với ô chưa có giá trị", () => {
  let state = setValue(EMPTY_STATE, "doi_tac", " Công ty A ");
  state = setValue(state, "dia_diem", "  ");
  state = setBlank(state, "gia_tri", true);
  state = { ...state, fromRequest: ["doi_tac", "dia_diem"] };
  assert.deepEqual(draftRequest(FORM, state, [3, 5], "  "), {
    contract_type: "dich_vu",
    values: { doi_tac: "Công ty A" },
    leave_blank: ["gia_tri"],
    preferred_ids: [3, 5],
    from_request: ["doi_tac"],
    title: null,
  });
  assert.equal(draftRequest(FORM, state, [], " Dự thảo A ").title, "Dự thảo A");
});

test("gợi ý cách viết và giới hạn của từng thông tin", () => {
  assert.equal(placeholder(field("x", { kind: "money" })), "vd 600 triệu, 1,2 tỷ, 600.000.000");
  assert.equal(placeholder(field("x", { kind: "count", unit: "ngày", example: "30" })), "số ngày, vd 30");
  assert.equal(placeholder(field("x", { example: "Giám đốc" })), "vd Giám đốc");
  assert.equal(rangeNote(field("x", { kind: "percent", min: 3, max: 10 })), "từ 3 đến 10%");
  assert.equal(rangeNote(field("x", { kind: "count", min: 1, max: 180, unit: "ngày" })), "tối đa 180 ngày");
  assert.equal(rangeNote(field("x", { kind: "money", min: 1 })), null);
});

const INFO: DraftInfo = {
  contract_type: "dich_vu",
  template: "MAU-DV",
  filled: ["doi_tac", "gia_tri", "ngay_ky"],
  from_request: ["gia_tri"],
  left_blank: ["dich_vu"],
  unused: [],
  blanks_before: 39,
  blanks_after: 20,
  preferred: [
    { id: 4, article: "12" },
    { id: 7, article: "12" },
  ],
  skipped: [],
  self_check: { findings: [], needs_review: [] },
};

test("tóm tắt dự thảo và kết quả tự rà soát", () => {
  assert.equal(
    draftSummary(INFO),
    "Điền 3 thông tin (1 từ mô tả), còn 20 ô [●] (trong đó 1 thông tin bắt buộc chọn để trống); thêm 2 điều khoản ưa dùng (Điều 12).",
  );
  assert.equal(
    draftSummary({ ...INFO, from_request: [], left_blank: [], preferred: [] }),
    "Điền 3 thông tin, còn 20 ô [●].",
  );
  assert.match(selfCheckSummary(INFO.self_check), /không thiếu điều khoản/);
  assert.equal(
    selfCheckSummary({ findings: ["CH-02"], needs_review: ["DV-01", "DV-04"] }),
    "Tự rà soát (không dùng AI): 1 rủi ro (CH-02), 2 cần xem xét (DV-01, DV-04).",
  );
});
