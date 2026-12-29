import assert from "node:assert/strict";
import { test } from "node:test";

import {
  canUploadVersion,
  collapseLines,
  comparePair,
  compareHref,
  findingLabel,
  groupSections,
  sectionHeading,
  sectionNotes,
  unchangedLabel,
  type LineChange,
  type Section,
} from "./versions.ts";

function section(overrides: Partial<Section>): Section {
  return {
    kind: "dieu",
    status: "giu_nguyen",
    base_number: "1",
    number: "1",
    base_title: "Hàng hóa",
    title: "Hàng hóa",
    renumbered: false,
    similarity: 1,
    lines: [],
    ...overrides,
  };
}

const keep = (text: string): LineChange => ({ kind: "giu", before: text, after: text });

test("tải bản sửa được trừ khi đang chờ duyệt hoặc đang rà soát", () => {
  assert.equal(canUploadVersion("dang_ra_soat", false), true);
  assert.equal(canUploadVersion("tra_lai", false), true);
  assert.equal(canUploadVersion("da_duyet", false), true); // mở lại vòng rà soát mới
  assert.equal(canUploadVersion("da_trinh", false), false);
  assert.equal(canUploadVersion("dang_ra_soat", true), false);
});

test("đường và tham số trang so sánh", () => {
  assert.equal(compareHref(7, 3), "/contracts/7/compare?phien_ban=3");
  assert.equal(compareHref(7, 3, 1), "/contracts/7/compare?phien_ban=3&so_voi=1");
  const versions = [
    { version_no: 1, read_status: "da_doc" },
    { version_no: 2, read_status: "da_doc" },
    { version_no: 3, read_status: "can_dong_y_ocr" },
  ] as const;
  assert.deepEqual(comparePair({}, versions), { version: 2, base: null, showAll: false });
  assert.deepEqual(comparePair({ phien_ban: "3", so_voi: "1", tat_ca: "1" }, versions), { version: 3, base: 1, showAll: true });
  assert.deepEqual(comparePair({ phien_ban: "abc", so_voi: "-1" }, versions), { version: 2, base: null, showAll: false });
  assert.deepEqual(comparePair({}, []), { version: null, base: null, showAll: false });
});

test("tiêu đề và ghi chú của từng phần", () => {
  assert.equal(sectionHeading(section({ number: "3", title: "Giá" })), "Điều 3. Giá");
  assert.equal(sectionHeading(section({ status: "bo", number: null, title: null, base_number: "4", base_title: "Bảo hành" })), "Điều 4. Bảo hành");
  assert.equal(sectionHeading(section({ kind: "phu_luc", number: "PL2", title: null, base_title: null })), "Phụ lục 2");
  assert.equal(sectionHeading(section({ kind: "mo_dau" })), "Phần mở đầu và thông tin các bên");
  assert.deepEqual(sectionNotes(section({ renumbered: true, base_number: "2", number: "3" })), ["trước là Điều 2"]);
  assert.deepEqual(sectionNotes(section({ status: "sua", base_title: "Phạt vi phạm", title: "Phạt hợp đồng" })), ["tên cũ: Phạt vi phạm"]);
  assert.deepEqual(sectionNotes(section({ kind: "phu_luc", renumbered: true, base_number: "PL1", number: "PL2" })), ["trước là phụ lục 1"]);
});

test("chỉ giữ đoạn giữ nguyên quanh chỗ sửa", () => {
  const edit: LineChange = { kind: "sua", before: "30 ngày", after: "60 ngày" };
  const lines = [keep("a"), keep("b"), keep("c"), edit, keep("d"), keep("e")];
  const items = collapseLines(lines);
  assert.deepEqual(
    items.map((item) => (item.kind === "gap" ? `gap ${item.lines.length}` : item.line.after)),
    ["gap 2", "c", "60 ngày", "d", "e"], // "e" chỉ còn một đoạn lẻ: hiện luôn
  );
  assert.deepEqual(collapseLines([keep("a"), keep("b")]).map((item) => item.kind), ["gap"]);
});

test("gộp các phần giữ nguyên liền nhau", () => {
  const sections = [
    section({ kind: "mo_dau", number: null, base_number: null }),
    section({ number: "1" }),
    section({ number: "2", status: "sua" }),
    section({ number: "3" }),
    section({ number: "4", renumbered: true, base_number: "3" }),
    section({ number: "6" }),
    section({ kind: "phu_luc", number: "PL1", title: "PHỤ LỤC 01: PHẠM VI CÔNG VIỆC" }),
  ];
  const groups = groupSections(sections);
  assert.deepEqual(
    groups.map((item) => (item.kind === "unchanged" ? unchangedLabel(item.sections) : `sửa ${item.section.number}`)),
    ["Phần mở đầu và thông tin các bên, Điều 1", "sửa 2", "Điều 3–4, Điều 6, Phụ lục 1"],
  );
  assert.equal(groupSections(sections, true).length, sections.length);
});

test("tên rủi ro trong phần so sánh", () => {
  const brief = { id: 1, item: "CH-13", clause_type_label: "Phạt vi phạm", article: "4", outcome: "finding", severity: "cao" } as const;
  assert.equal(findingLabel(brief), "Phạt vi phạm (CH-13) · Điều 4");
  assert.equal(findingLabel({ ...brief, article: "PL1" }), "Phạt vi phạm (CH-13) · Phụ lục 1");
  assert.equal(findingLabel({ ...brief, article: null, clause_type_label: null }), "CH-13 · thiếu điều khoản");
});
