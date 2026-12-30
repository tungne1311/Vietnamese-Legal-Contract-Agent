import assert from "node:assert/strict";
import { test } from "node:test";

import {
  actorLabel,
  apiGroup,
  auditHref,
  contractLabel,
  emptyAuditMessage,
  parseFilters,
  subjectLabel,
} from "./audit.ts";

test("người làm: tài khoản, quản trị, hệ thống, không rõ", () => {
  assert.equal(actorLabel({ actor_kind: "nguoi_dung", actor_id: 3, actor_name: "Trần Thị B" }), "Trần Thị B");
  assert.equal(actorLabel({ actor_kind: "nguoi_dung", actor_id: 3, actor_name: null }), "Tài khoản #3");
  assert.equal(actorLabel({ actor_kind: "quan_tri", actor_id: null, actor_name: null }), "Quản trị (dòng lệnh)");
  assert.equal(actorLabel({ actor_kind: "he_thong", actor_id: null, actor_name: null }), "Hệ thống");
  assert.equal(actorLabel({ actor_kind: "khong_ro", actor_id: null, actor_name: null }), "Không rõ");
});

test("hợp đồng đã xóa vẫn hiện số", () => {
  assert.equal(contractLabel({ contract_id: 5, contract_title: "Hợp đồng dịch vụ" }), "Hợp đồng dịch vụ");
  assert.equal(contractLabel({ contract_id: 5, contract_title: null }), "Hợp đồng #5 (đã xóa)");
  assert.equal(contractLabel({ contract_id: null, contract_title: null }), null);
});

test("tài khoản được nói tới chỉ hiện khi khác người làm", () => {
  assert.equal(subjectLabel({ user_id: 4, user_name: "Lê C", actor_id: null }), "Lê C");
  assert.equal(subjectLabel({ user_id: 4, user_name: "Lê C", actor_id: 4 }), null);
  assert.equal(subjectLabel({ user_id: null, user_name: null, actor_id: 1 }), null);
});

test("bộ lọc trên địa chỉ trang", () => {
  assert.deepEqual(parseFilters({ group: "hop_dong", actor: "3", before: "120" }), {
    group: "hop_dong",
    actorId: 3,
    before: 120,
  });
  // giá trị lạ bị bỏ qua thay vì gửi sang API rồi nhận 422
  assert.deepEqual(parseFilters({ group: "khac", actor: "-1", before: "1e3" }), {
    group: undefined,
    actorId: undefined,
    before: undefined,
  });
  assert.deepEqual(parseFilters({ group: ["tai_khoan", "hop_dong"], actor: "0" }), {
    group: "tai_khoan",
    actorId: undefined,
    before: undefined,
  });

  assert.equal(parseFilters({ group: "tat_ca" }).group, "tat_ca");
  assert.equal(parseFilters({ group: "kho_dieu_khoan" }).group, "kho_dieu_khoan");
  assert.equal(parseFilters({ group: "ghi_chu_checklist" }).group, "ghi_chu_checklist");
  assert.equal(parseFilters({ group: "toString" }).group, undefined); // không nhận tên thuộc tính có sẵn
  // chưa chọn nhóm: việc với hợp đồng; "Tất cả": không lọc theo nhóm
  assert.equal(apiGroup(undefined), "hop_dong");
  assert.equal(apiGroup("tai_khoan"), "tai_khoan");
  assert.equal(apiGroup("tat_ca"), undefined);

  assert.equal(auditHref("/audit", {}), "/audit");
  assert.equal(auditHref("/audit", { group: "tat_ca" }), "/audit?group=tat_ca");
  assert.equal(auditHref("/audit", { group: "tai_khoan", actorId: 2, before: 50 }), "/audit?group=tai_khoan&actor=2&before=50");
  assert.equal(auditHref("/contracts/7/audit", { before: 9 }), "/contracts/7/audit?before=9");
});

test("nhật ký trống: nói rõ là trống theo bộ lọc nào", () => {
  assert.equal(emptyAuditMessage("hop_dong", false, false).title, "Chưa có việc nào trong nhóm “Hợp đồng”");
  assert.match(emptyAuditMessage("hop_dong", false, false).description, /“Tất cả”/);
  assert.equal(emptyAuditMessage("tai_khoan", true, false).title, "Chưa có việc nào của người này trong nhóm “Đăng nhập, tài khoản”");
  assert.equal(emptyAuditMessage("tat_ca", false, false).title, "Chưa có dòng nào");
  assert.equal(emptyAuditMessage("tat_ca", true, false).title, "Người này chưa làm việc gì");
  assert.equal(emptyAuditMessage("hop_dong", false, true).title, "Hết nhật ký"); // trang sau cùng
});
