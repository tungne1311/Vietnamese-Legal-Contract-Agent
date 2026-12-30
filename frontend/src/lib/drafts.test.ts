import assert from "node:assert/strict";
import { test } from "node:test";

import {
  applyIntake,
  continuableDraft,
  continueHref,
  draftChanged,
  draftRequest,
  draftSummary,
  EMPTY_STATE,
  missingRequired,
  parseContinue,
  placeholder,
  preferredFromDraft,
  rangeNote,
  selfCheckSummary,
  setBlank,
  setValue,
  stateFromDraft,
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
  // Soạn tiếp: thêm mã hợp đồng, bỏ tên
  const next = draftRequest(FORM, state, [], " Dự thảo A ", 12);
  assert.equal(next.contract_id, 12);
  assert.equal(next.title, null);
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

const clause = (id: number, article: string | null) => ({
  id,
  title: `Điều khoản ${id}`,
  clause_type: "phat_vi_pham",
  clause_type_name: "Phạt vi phạm",
  article,
  article_title: null,
  body: "Bên B chịu phạt.",
});

test("soạn tiếp: chỉ phiên bản mới nhất, là dự thảo còn lưu phiếu", () => {
  const draft = { ...INFO, entered: { doi_tac: "Công ty A" } };
  const v1 = { version_no: 1, origin: "du_thao", draft } as const;
  assert.equal(continuableDraft([v1])?.version_no, 1);
  // bản tải lên / bản đã duyệt sau dự thảo: có thể đã sửa tay
  assert.equal(continuableDraft([v1, { version_no: 2, origin: "upload", draft: null }]), null);
  assert.equal(continuableDraft([{ version_no: 2, origin: "ap_dung", draft: null }, v1]), null);
  // dự thảo soạn trước việc 6.5: đã điền mà không lưu phiếu
  assert.equal(continuableDraft([{ ...v1, draft: INFO }]), null);
  // chưa điền gì thì cũng không có phiếu để mất
  assert.equal(continuableDraft([{ ...v1, draft: { ...INFO, filled: [] } }])?.version_no, 1);
  assert.equal(continuableDraft([]), null);
  assert.equal(continueHref(12), "/drafts?soan_tiep=12");
  assert.equal(parseContinue("12"), 12);
  assert.equal(parseContinue(["7", "8"]), 7);
  for (const bad of ["0", "-3", "1.5", "abc", "", undefined, "99999999999999999999"]) assert.equal(parseContinue(bad), null);
});

test("soạn tiếp: phiếu điền sẵn như phiên bản trước, phải đổi gì đó", () => {
  const info = {
    ...INFO,
    entered: { doi_tac: "Công ty A", gia_tri: "600 triệu", khong_con: "x" },
    from_request: ["gia_tri", "ngay_ky"],
    left_blank: ["dia_diem", "khac"],
  };
  const state = stateFromDraft(FORM, info);
  assert.deepEqual(state, {
    values: { doi_tac: "Công ty A", gia_tri: "600 triệu" },
    blank: ["dia_diem"],
    fromRequest: ["gia_tri"],
  });
  const form = { ...FORM, preferred: [clause(4, "12"), clause(9, null)] };
  // #7 đã ngừng dùng hoặc thay bằng bản sửa; #9 mẫu không có Điều nhận
  assert.deepEqual(preferredFromDraft(form, { ...INFO, preferred: [...INFO.preferred, { id: 9, article: "12" }] }), [4]);

  const before = { ...INFO, entered: { doi_tac: "Công ty A" }, left_blank: ["gia_tri"] };
  const body = { values: { doi_tac: "Công ty A" }, leave_blank: ["gia_tri"], preferred_ids: [7, 4] };
  assert.equal(draftChanged(before, body), false);
  assert.equal(draftChanged(before, { ...body, values: { doi_tac: "Công ty B" } }), true);
  assert.equal(draftChanged(before, { ...body, values: { ...body.values, gia_tri: "1 tỷ" }, leave_blank: [] }), true);
  assert.equal(draftChanged(before, { ...body, preferred_ids: [4] }), true);
});
