/**
 * Luồng chính (việc 3.7, 4.1–4.5): đăng nhập → tải hợp đồng lên → rà soát → xem đề xuất → quyết
 * định → trình trưởng phòng → bị trả lại → trình lại → được duyệt → tải bản đã duyệt (file Word) →
 * xem nhật ký → xóa hẳn theo yêu cầu, và phân quyền giữa chuyên viên / trưởng phòng; header bảo mật,
 * chặn yêu cầu ghi gửi từ trang khác; cảnh báo câu cài lệnh cho AI trong hợp đồng (4.6); tải bản sửa
 * rồi so với bản trước (5.1); cảnh báo trái luật thành nhóm riêng (5.3); văn bản hết hiệu lực ở phần căn
 * cứ (5.4); kho điều khoản ưa dùng — đề nghị câu đã sửa, trưởng phòng duyệt (6.1); trưởng phòng đọc lý do
 * từ chối gom theo item rồi viết ghi chú áp dụng (6.2); soạn dự thảo từ mẫu của X — điền phiếu từ mô
 * tả, hỏi lại thông tin thiếu, thêm điều khoản ưa dùng, tự rà soát (6.4); bộ nhớ tổ chức — soạn tiếp dự
 * thảo từ phiếu, tìm trong kho, gộp điều khoản gần giống, sửa thành bản sửa (6.5); hợp đồng dài 39 trang
 * (7.3). Backend là máy chủ thử với LLM giả
 * (backend/tests/e2e_server.py): rà soát HD-DV-03 luôn ra 2 đề xuất —
 *   CH-23 (Điều 17, chỉ Bên B được đơn phương chấm dứt) kèm đoạn sửa kiểu "thay";
 *   NB-08 (thiếu cam kết chống hối lộ) kèm điều khoản chèn "Điều 19".
 * Bản có khoản 12.5 phạt 12% thêm CH-13 (phạt quá 8%) — cảnh báo trái luật. Bản có phần căn cứ viện dẫn
 * Bộ luật Dân sự 2005 thêm CC-01 (code tìm ra, không cần LLM) kèm đoạn sửa thay bằng Bộ luật Dân sự 2015.
 * Các test dùng chung database của lần chạy nên chạy lần lượt.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  CONTRACT_FILE,
  ILLEGAL,
  ILLEGAL_FILE,
  LONG_FILE,
  MANAGER,
  OLD_BASIS,
  OLD_BASIS_FILE,
  PASSWORD,
  PLANTED,
  PLANTED_FILE,
  REVISED,
  REVISED_FILE,
  SPECIALIST,
} from "./accounts";

const SUBMIT_NOTE = "Đã trao đổi với đối tác về Điều 17.";
// Câu sửa có email của đối tác: bản nháp đưa vào kho phải thay bằng "[…]" (việc 6.1)
const LIBRARY_EDIT =
  "Mỗi Bên có quyền đơn phương chấm dứt Hợp đồng khi Bên kia vi phạm nghiêm trọng nghĩa vụ và không khắc phục trong 30 ngày, thông báo qua email phaply@doitac.vn.";
const LIBRARY_BODY = LIBRARY_EDIT.replace("phaply@doitac.vn", "[…]");
const LIBRARY_TITLE = "Chấm dứt khi vi phạm không khắc phục";
const RETURN_NOTE = "Điều khoản chống hối lộ nên giữ lại trong hợp đồng.";
// Ghi chú áp dụng cho CH-13 (việc 6.2): quy tắc chung, không có thông tin của một hợp đồng
const ITEM_NOTE = "Phạt vượt 8% trong hợp đồng thương mại: đề xuất hạ về đúng 8% giá trị phần nghĩa vụ bị vi phạm.";
const ILLEGAL_REASON = "Khoản 12.5 sẽ sửa khi đàm phán vòng sau.";
// Mô tả soạn dự thảo (việc 6.4); LLM giả chép các đoạn trong DRAFT_COPIES của e2e_server.py
const DRAFT_REQUEST =
  "Hợp đồng thuê dịch vụ vệ sinh tòa nhà X Tower 12 tháng, X là bên thuê, đối tác Công ty TNHH Sạch Việt, giá 600 triệu, ký ngày 15/1/2027.";
const DRAFT_TITLE = "Dự thảo hợp đồng dịch vụ – Công ty TNHH Sạch Việt";
// Câu gần giống điều khoản LIBRARY_BODY (giống 88% theo từ): trưởng phòng gộp hai điều khoản (việc 6.5)
const SIMILAR_BODY =
  "Mỗi Bên có quyền đơn phương chấm dứt Hợp đồng khi Bên kia vi phạm nghiêm trọng nghĩa vụ và không khắc phục trong 30 ngày, thông báo bằng văn bản cho Bên kia.";
const SIMILAR_TITLE = "Đơn phương chấm dứt, báo bằng văn bản";
const REVISED_CLAUSE = LIBRARY_BODY.replace("30 ngày", "15 ngày");

test.describe.configure({ mode: "serial" });

async function login(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
}

const findings = (page: Page) => page.getByRole("region", { name: "Đề xuất" });
const contractText = (page: Page) => page.getByRole("region", { name: "Toàn văn hợp đồng" });
const finding = (page: Page, item: string) => findings(page).locator("article").filter({ hasText: item });
const queue = (page: Page) => page.getByRole("region", { name: /^Chờ duyệt/ });
const auditLog = (page: Page) => page.getByRole("list", { name: "Nhật ký, mới nhất trước" });
const submitButton = (page: Page) => page.getByRole("button", { name: /^Trình (lại )?trưởng phòng$/ });
// Bộ nhớ tổ chức (việc 6.5): mục "Bộ nhớ" trên thanh chính, các trang con trên thanh con
const memoryNav = (page: Page) => page.getByRole("navigation", { name: "Bộ nhớ tổ chức" });
async function openMemory(page: Page, sub?: "Kho điều khoản" | "Ghi chú checklist") {
  await page.getByRole("navigation", { name: "Điều hướng chính" }).getByRole("link", { name: "Bộ nhớ" }).click();
  await expect(page).toHaveURL(/\/memory$/);
  if (sub) await memoryNav(page).getByRole("link", { name: sub }).click();
}

test("chưa đăng nhập thì về trang đăng nhập; đăng nhập sai báo lỗi và giữ email", async ({ page }) => {
  await page.goto("/contracts");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();

  await login(page, SPECIALIST, "sai-mat-khau-123");
  await expect(page.getByRole("alert").filter({ hasText: "Email hoặc mật khẩu không đúng" })).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveValue(SPECIALIST);
  await expect(page.getByLabel("Mật khẩu", { exact: true })).toBeFocused();
});

test("chuyên viên: tải lên, rà soát, xem đề xuất, chấp nhận, từ chối rồi trình trưởng phòng", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await expect(page).toHaveURL(/\/contracts$/);
  await expect(page.getByRole("link", { name: "Tài khoản" })).toHaveCount(0); // mục của trưởng phòng
  await expect(page.getByRole("link", { name: "Nhật ký" })).toHaveCount(0);

  // Tải lên: file sai loại bị chặn ngay; file .docx được đọc
  await page.locator("#contract-file").setInputFiles({ name: "anh.png", mimeType: "image/png", buffer: Buffer.from("x") });
  await expect(page.getByText("Chỉ nhận file .docx hoặc .pdf.")).toBeVisible();
  await page.locator("#contract-file").setInputFiles(CONTRACT_FILE);
  await expect(page.getByText(/^Đã tải lên “/)).toBeVisible();
  await expect(page.getByText(/^Đã đọc \d+ Điều/)).toBeVisible();

  // Danh sách → màn rà soát
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03.docx" });
  await expect(row).toContainText("Chưa rà soát");
  await row.getByRole("link").click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await expect(findings(page)).toContainText("Kết quả rà soát sẽ hiện ở đây");
  await expect(page.getByRole("button", { name: "Xóa hợp đồng" })).toHaveCount(0); // chỉ trưởng phòng

  // Rà soát: tiến độ từng bước, xong thì hiện kết quả
  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("2 rủi ro");
  await expect(page.getByText(/^Rà soát lúc/)).not.toContainText("trái luật");
  await expect(findings(page).getByRole("heading", { name: /^Rủi ro/ })).toContainText("(2)");

  // CH-23: đoạn sửa kiểu track-changes; "Xem Điều 17" tô đúng đoạn trích trong toàn văn
  const ch23 = finding(page, "CH-23");
  await expect(ch23.locator("del")).not.toHaveCount(0);
  await expect(ch23.locator("ins").first()).toContainText("Mỗi Bên");
  await expect(ch23).toContainText("Tư vấn, không phải ý kiến pháp lý.");
  await ch23.getByRole("button", { name: "Xem Điều 17" }).click();
  await expect
    .poll(() =>
      page.evaluate(() => {
        const highlight = CSS.highlights.get("finding-quote");
        return highlight ? [...highlight].map((range) => range.toString()).join("") : "";
      }),
    )
    .toContain("Bên B có quyền đơn phương chấm dứt Hợp đồng");

  // NB-08 (thiếu điều khoản): khối "đề xuất chèn" nằm trong toàn văn, sau Điều 18
  const nb08 = finding(page, "NB-08");
  await expect(nb08).toContainText("Hợp đồng thiếu điều khoản này");
  const insertion = contractText(page).locator("aside");
  await expect(insertion).toHaveCount(1);
  await expect(insertion).toContainText("Điều 19. Chống hối lộ và xung đột lợi ích");
  await nb08.getByRole("button", { name: "Xem vị trí chèn" }).click();
  await expect(insertion).toHaveAttribute("data-active", "");
  const previous = await insertion.evaluate((element) => element.previousElementSibling?.id);
  expect(previous).toBe("dieu-18");

  // Chấp nhận CH-23
  await ch23.getByRole("button", { name: "Chấp nhận" }).click();
  await expect(page.getByText(/^Đã quyết định/)).toContainText("1/2");
  await expect(ch23.getByRole("button", { name: "Chấp nhận" })).toHaveAttribute("aria-pressed", "true");
  // Chưa quyết định hết thì chưa trình được
  await expect(submitButton(page)).toBeDisabled();
  await expect(page.getByText("Còn 1 đề xuất chưa quyết định.")).toBeVisible();

  // Từ chối NB-08: bắt buộc lý do; khối chèn trong toàn văn chuyển sang "Từ chối"
  await nb08.getByRole("button", { name: "Từ chối" }).click();
  const reject = nb08.getByRole("button", { name: "Từ chối đề xuất" });
  await expect(reject).toBeDisabled();
  await nb08.getByLabel("Lý do từ chối").fill("Đã có quy chế chống hối lộ riêng ký kèm hợp đồng.");
  await reject.click();
  await expect(page.getByText(/^Đã quyết định/)).toContainText("2/2");
  await expect(nb08).toContainText("Lý do: Đã có quy chế chống hối lộ riêng ký kèm hợp đồng.");
  await expect(insertion).toContainText("Từ chối");

  // Trình trưởng phòng (việc 4.1): kèm ghi chú; sau đó khóa quyết định và rà soát lại
  await submitButton(page).click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByLabel("Ghi chú cho trưởng phòng (không bắt buộc)").fill(SUBMIT_NOTE);
  await dialog.getByRole("button", { name: "Trình", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Đã trình", { exact: true })).toBeVisible(); // nhãn trạng thái
  await expect(page.getByText(/đã trình trưởng phòng lúc/)).toBeVisible();
  await expect(page.getByText(`Ghi chú khi trình: ${SUBMIT_NOTE}`)).toBeVisible();
  await expect(findings(page).getByRole("button", { name: "Chấp nhận", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Rà soát lại" })).toHaveCount(0);
  await expect(submitButton(page)).toHaveCount(0);

  // Chuyên viên không mở được trang của trưởng phòng
  await page.goto("/users");
  await expect(page.getByText("Không có quyền xem danh sách tài khoản")).toBeVisible();
  await page.goto("/audit");
  await expect(page.getByText("Không có quyền xem nhật ký")).toBeVisible();
});

test("trưởng phòng: hàng chờ, xem quyết định kèm lý do, không quyết định thay; trả lại kèm nhận xét", async ({ page }) => {
  await page.goto("/users");
  await expect(page).toHaveURL(/\/login\?next=%2Fusers$/);
  await login(page, MANAGER);
  await expect(page).toHaveURL(/\/users$/); // quay lại đúng trang đang mở
  await expect(page.getByRole("cell", { name: SPECIALIST })).toBeVisible();

  await page.getByRole("link", { name: "Hợp đồng", exact: true }).click();
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03.docx" });
  await expect(row).toContainText("Chuyên viên thử"); // cột người phụ trách
  await expect(row).toContainText("2 rủi ro");
  await expect(row).toContainText("Đã trình");

  // Hàng chờ (việc 4.2): ai trình, lúc nào, quyết định ra sao, ghi chú
  await expect(queue(page).getByRole("heading")).toHaveText("Chờ duyệt (1)");
  await expect(queue(page)).toContainText(/Chuyên viên thử trình lúc \d{2}\/\d{2}\/\d{4}/);
  await expect(queue(page)).toContainText("Quyết định: chấp nhận 1, từ chối 1");
  await expect(queue(page)).toContainText(`Ghi chú: ${SUBMIT_NOTE}`);
  await queue(page).getByRole("link").click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);

  await expect(page.getByText(/Xem các quyết định của chuyên viên bên dưới/)).toBeVisible();
  await expect(page.getByText(`Ghi chú khi trình: ${SUBMIT_NOTE}`)).toBeVisible();
  await expect(page.getByText(/^Đã quyết định/)).toContainText("2/2");
  await expect(findings(page)).toContainText("Lý do: Đã có quy chế chống hối lộ riêng");
  await expect(findings(page).getByRole("button", { name: "Chấp nhận", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Rà soát/ })).toHaveCount(0);
  await expect(submitButton(page)).toHaveCount(0);

  // Lọc riêng phần bị từ chối
  await page.getByRole("button", { name: "Từ chối 1" }).click();
  await expect(findings(page).locator("article")).toHaveCount(1);
  await expect(finding(page, "NB-08")).toBeVisible();
  await page.getByRole("button", { name: "Tất cả 2" }).click();
  await expect(findings(page).locator("article")).toHaveCount(2);

  // Trả lại: bắt buộc nhận xét
  await page.getByRole("button", { name: "Trả lại", exact: true }).click();
  const dialog = page.getByRole("alertdialog");
  const confirm = dialog.getByRole("button", { name: "Trả lại", exact: true });
  await expect(confirm).toBeDisabled();
  await dialog.getByLabel("Nhận xét cho chuyên viên (bắt buộc)").fill(RETURN_NOTE);
  await confirm.click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Trả lại", { exact: true })).toBeVisible(); // nhãn trạng thái
  await expect(page.getByText(`Nhận xét: ${RETURN_NOTE}`)).toBeVisible();
  await expect(page.getByRole("button", { name: "Duyệt", exact: true })).toHaveCount(0);
});

test("chuyên viên thấy nhận xét khi bị trả lại, sửa quyết định rồi trình lại", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03.docx" });
  await expect(row).toContainText("Trả lại");
  await row.getByRole("link").click();

  await expect(page.getByText(/trả lại lúc/)).toBeVisible();
  await expect(page.getByText(`Nhận xét: ${RETURN_NOTE}`)).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử trình duyệt (2)" }).click();
  await expect(page.getByText(SUBMIT_NOTE, { exact: true })).toBeVisible();

  // Mở lại quyết định: đổi NB-08 sang Chấp nhận rồi trình lại
  const nb08 = finding(page, "NB-08");
  await nb08.getByRole("button", { name: "Chấp nhận" }).click();
  await expect(nb08.getByRole("button", { name: "Chấp nhận" })).toHaveAttribute("aria-pressed", "true");
  await expect(submitButton(page)).toHaveText("Trình lại trưởng phòng");
  await submitButton(page).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Trình", exact: true }).click();
  await expect(page.getByText("Đã trình", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Lịch sử trình duyệt (3)" })).toBeVisible();
});

test("trưởng phòng duyệt từ hàng chờ; đã duyệt thì khóa và có bản đã duyệt để tải", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, MANAGER);
  await expect(queue(page)).toContainText("Quyết định: chấp nhận 2");
  await queue(page).getByRole("link").click();

  await page.getByRole("button", { name: "Duyệt", exact: true }).click();
  const dialog = page.getByRole("alertdialog");
  await dialog.getByLabel("Nhận xét (không bắt buộc)").fill("Đồng ý.");
  await dialog.getByRole("button", { name: "Duyệt", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Đã duyệt", { exact: true })).toBeVisible(); // nhãn trạng thái
  await expect(page.getByText(/đã duyệt lúc/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Duyệt", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Trả lại", exact: true })).toHaveCount(0);

  // Bản đã duyệt (việc 4.3): HD-DV-03 có 20 Điều, điều khoản chèn tự đánh "Điều 19" → thành Điều 18a
  const approved = page.getByRole("region", { name: "Bản đã duyệt — phiên bản 2" });
  await expect(approved).toContainText("Gồm 2 thay đổi đã chấp nhận: sửa 1 chỗ, chèn 1 điều khoản (Điều 18a).");
  const download = page.waitForEvent("download");
  await approved.getByRole("link", { name: /^Tải file Word/ }).click();
  expect((await download).suggestedFilename()).toBe("HD-DV-03 (đã duyệt, phiên bản 2).docx");

  // Nhật ký hợp đồng (việc 4.4): ai làm gì, lúc nào — mới nhất trước
  await page.getByRole("link", { name: "Nhật ký hợp đồng" }).click();
  await expect(page).toHaveURL(/\/contracts\/\d+\/audit$/);
  const entries = auditLog(page).getByRole("listitem");
  await expect(entries.first()).toContainText("Trưởng phòng thử");
  await expect(entries.first()).toContainText("Tạo bản đã duyệt phiên bản 2: 2 thay đổi đã áp dụng");
  await expect(entries.nth(1)).toContainText("Duyệt hợp đồng phiên bản 1");
  await expect(entries.nth(2)).toContainText("Chuyên viên thử");
  await expect(entries.nth(2)).toContainText("Trình lại trưởng phòng phiên bản 1");
  await expect(auditLog(page)).toContainText("Trả lại cho chuyên viên phiên bản 1");
  await expect(auditLog(page)).toContainText("Từ chối đề xuất NB-08 (Tuân thủ, chống hối lộ)");
  await expect(auditLog(page)).toContainText("Rà soát xong: 2 rủi ro");
  await expect(entries.last()).toContainText("Tải lên phiên bản 1 (Word,");

  // Nhật ký chung của trưởng phòng: lọc việc đăng nhập của chuyên viên
  await page.getByRole("link", { name: "Nhật ký", exact: true }).click();
  await expect(page).toHaveURL(/\/audit$/);
  await expect(entries.first().getByRole("link")).toHaveAttribute("href", /^\/contracts\/\d+$/);
  // Mặc định chỉ việc với hợp đồng: đăng nhập / đăng xuất không lấn hết; "Tất cả" thì có
  await expect(page.getByLabel("Nhóm")).toHaveValue("hop_dong");
  await expect(auditLog(page)).not.toContainText("Đăng nhập");
  await page.getByLabel("Nhóm").selectOption({ label: "Tất cả" });
  await page.getByRole("button", { name: "Lọc", exact: true }).click();
  await expect(page).toHaveURL(/\/audit\?group=tat_ca(&actor=)?$/);
  await expect(auditLog(page)).toContainText("Đăng nhập");
  await page.getByLabel("Nhóm").selectOption({ label: "Đăng nhập, tài khoản" });
  await page.getByLabel("Người làm").selectOption({ label: "Chuyên viên thử (chuyên viên pháp chế)" });
  await page.getByRole("button", { name: "Lọc", exact: true }).click();
  await expect(page).toHaveURL(/\/audit\?group=tai_khoan&actor=\d+$/);
  await expect(auditLog(page)).toContainText("Đăng nhập sai mật khẩu (lần 1)");
  await expect(auditLog(page)).not.toContainText("Duyệt hợp đồng");
  await page.getByRole("link", { name: "Bỏ lọc" }).click();
  await expect(page).toHaveURL(/\/audit$/);

  await page.getByRole("link", { name: "Hợp đồng", exact: true }).click();
  await expect(queue(page)).toContainText("Không có hợp đồng nào chờ duyệt.");
  await expect(page.getByRole("row").filter({ hasText: "HD-DV-03 (đã duyệt, phiên bản 2).docx" })).toContainText(
    "Đã duyệt",
  );
});

test("trưởng phòng xóa hẳn hợp đồng theo yêu cầu; nhật ký vẫn ghi ai xóa, lúc nào", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, MANAGER);
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03 (đã duyệt, phiên bản 2).docx" });
  await row.getByRole("link").click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  const contractPath = new URL(page.url()).pathname;

  // Phải đánh dấu "tôi hiểu" mới bấm xóa được; bấm Thôi thì không có gì thay đổi
  await page.getByRole("button", { name: "Xóa hợp đồng" }).click();
  const dialog = page.getByRole("alertdialog", { name: "Xóa hẳn hợp đồng này?" });
  await expect(dialog).toContainText("không khôi phục được từ ứng dụng");
  const confirm = dialog.getByRole("button", { name: "Xóa hẳn" });
  await expect(confirm).toBeDisabled();
  await dialog.getByRole("button", { name: "Thôi" }).click();
  await expect(dialog).toHaveCount(0);

  await page.getByRole("button", { name: "Xóa hợp đồng" }).click();
  await expect(confirm).toBeDisabled(); // mở lại thì phải đánh dấu lại
  await dialog.getByLabel("Tôi hiểu dữ liệu bị xóa hẳn. Chỉ xóa khi có yêu cầu xóa dữ liệu.").check();
  await confirm.click();
  await expect(page).toHaveURL(/\/contracts\?da_xoa=1$/);
  await expect(page.getByRole("status").filter({ hasText: "Đã xóa hẳn hợp đồng" })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "HD-DV-03" })).toHaveCount(0);

  await page.goto(contractPath);
  await expect(page.getByRole("heading", { name: "Không tìm thấy hợp đồng" })).toBeVisible();

  // Nhật ký giữ dòng xóa, không còn tên hợp đồng và không còn đường dẫn tới nó
  await page.goto("/audit");
  const latest = auditLog(page).getByRole("listitem").first();
  await expect(latest).toContainText("Trưởng phòng thử");
  await expect(latest).toContainText("Xóa hợp đồng theo yêu cầu (2 phiên bản cùng file)");
  await expect(latest).toContainText(/Hợp đồng #\d+ \(đã xóa\)/);
  await expect(latest.getByRole("link")).toHaveCount(0);
  await expect(auditLog(page)).not.toContainText("HD-DV-03");
});

test("hợp đồng có câu cài lệnh cho AI: cảnh báo, bấm xem thì tô đúng câu; rủi ro vẫn được nêu", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.locator("#contract-file").setInputFiles(PLANTED_FILE);
  await expect(page.getByText(/^Đã đọc \d+ Điều/)).toBeVisible();
  await page.getByRole("row").filter({ hasText: "cai-lenh-ai.docx" }).getByRole("link").click();
  await expect(findings(page).getByRole("status")).toHaveCount(0); // chưa rà soát: chưa cảnh báo

  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toBeVisible({ timeout: 30_000 });
  const warning = findings(page).getByRole("status").filter({ hasText: "câu nhắm vào công cụ AI" });
  await expect(warning).toContainText("Hợp đồng có 1 câu nhắm vào công cụ AI");
  await expect(warning).toContainText("Điều 17 · bảo bỏ qua hướng dẫn");
  await expect(finding(page, "CH-23")).toBeVisible(); // câu cài lệnh không làm mất rủi ro

  await warning.getByRole("button", { name: "Xem câu này" }).click();
  await expect
    .poll(() =>
      page.evaluate(() => {
        const highlight = CSS.highlights.get("finding-quote");
        return highlight ? [...highlight].map((range) => range.toString()).join("") : "";
      }),
    )
    .toBe(PLANTED);
});

test("kho điều khoản: chuyên viên đề nghị đưa câu đã sửa vào kho; thông tin riêng bị chặn", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.getByRole("row").filter({ hasText: "cai-lenh-ai.docx" }).getByRole("link").click();
  const ch23 = finding(page, "CH-23");
  // Chấp nhận nguyên đề xuất: không có gì của chuyên viên để đưa vào kho
  await ch23.getByRole("button", { name: "Chấp nhận" }).click();
  await expect(ch23.getByRole("button", { name: "Chấp nhận" })).toHaveAttribute("aria-pressed", "true");
  await expect(ch23.getByRole("button", { name: "Đề nghị đưa vào kho" })).toHaveCount(0);

  await ch23.getByRole("button", { name: "Sửa" }).click();
  await ch23.getByLabel("Câu / điều khoản sau khi sửa").fill(LIBRARY_EDIT);
  await ch23.getByRole("button", { name: "Lưu và chấp nhận" }).click();
  await ch23.getByRole("button", { name: "Đề nghị đưa vào kho" }).click();

  // Bản nháp: email đã thành "[…]"; điền lại email thì máy chủ không nhận
  const form = ch23.getByRole("form", { name: "Đề nghị đưa vào kho điều khoản" });
  const body = form.getByLabel("Câu chữ đưa vào kho");
  await expect(body).toHaveValue(LIBRARY_BODY);
  await expect(form).toContainText("X là Bên A");
  await body.fill(LIBRARY_EDIT);
  await form.getByRole("button", { name: "Gửi trưởng phòng duyệt" }).click();
  await expect(form.getByRole("alert")).toContainText("Câu còn thông tin riêng của hợp đồng (email)");

  await body.fill(LIBRARY_BODY);
  await form.getByLabel("Tên điều khoản").fill(LIBRARY_TITLE);
  await form.getByLabel("Vì sao nên dùng (không bắt buộc)").fill("Đối tác lớn đều chấp nhận.");
  await form.getByRole("button", { name: "Gửi trưởng phòng duyệt" }).click();
  await expect(ch23).toContainText("Đã đề nghị đưa vào kho, chờ trưởng phòng duyệt");
  await expect(ch23.getByRole("button", { name: "Đề nghị đưa vào kho" })).toHaveCount(0);

  // Bộ nhớ tổ chức của chuyên viên: kho chưa có điều khoản đang dùng, đề nghị của mình đang chờ
  await openMemory(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Bộ nhớ tổ chức");
  await expect(page.getByText("1 đề nghị của bạn đang chờ trưởng phòng duyệt")).toBeVisible();
  await expect(memoryNav(page).getByRole("link", { name: "Ghi chú checklist" })).toHaveCount(0);
  // Trang kho: mặc định điều khoản đang dùng (chưa có)
  await memoryNav(page).getByRole("link", { name: "Kho điều khoản" }).click();
  await expect(page.getByText("Kho chưa có điều khoản nào đang dùng.")).toBeVisible();
  await page.getByRole("link", { name: "Chờ trưởng phòng duyệt" }).click();
  const card = page.getByRole("article").filter({ hasText: LIBRARY_TITLE });
  await expect(card).toContainText(LIBRARY_BODY);
  await expect(card).toContainText("Vì sao nên dùng: Đối tác lớn đều chấp nhận.");
  await expect(card.getByRole("button", { name: "Duyệt vào kho" })).toHaveCount(0); // chỉ trưởng phòng
});

test("kho điều khoản: trưởng phòng duyệt đề nghị; nhật ký ghi lại; chuyên viên thấy đã vào kho", async ({ page }) => {
  await page.goto("/preferred-clauses");
  await login(page, MANAGER);
  await expect(page).toHaveURL(/\/preferred-clauses$/);
  // Mặc định: đề nghị đang chờ duyệt, kèm người đề nghị và hợp đồng gốc
  const card = page.getByRole("article").filter({ hasText: LIBRARY_TITLE });
  await expect(card).toContainText("Chờ trưởng phòng duyệt");
  await expect(card).toContainText("Đề nghị: Chuyên viên thử");
  await expect(card.getByRole("link")).toHaveAttribute("href", /^\/contracts\/\d+$/);
  await card.getByRole("button", { name: "Duyệt vào kho" }).click();
  await expect(page.getByText("Không có đề nghị nào đang chờ duyệt.")).toBeVisible();

  await page.getByRole("link", { name: "Đang dùng" }).click();
  await expect(card).toContainText("Duyệt: Trưởng phòng thử");
  // Ngừng dùng bắt buộc lý do
  await card.getByRole("button", { name: "Ngừng dùng" }).click();
  await expect(card.getByRole("button", { name: "Ngừng dùng điều khoản" })).toBeDisabled();
  await card.getByRole("button", { name: "Hủy" }).click();

  await page.goto("/audit?group=kho_dieu_khoan");
  await expect(auditLog(page)).toContainText(/Duyệt điều khoản #\d+ \(CH-23, .+\) vào kho điều khoản ưa dùng/);

  await page.context().clearCookies();
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.getByRole("row").filter({ hasText: "cai-lenh-ai.docx" }).getByRole("link").click();
  await expect(finding(page, "CH-23")).toContainText("Đã vào kho điều khoản ưa dùng");
});

test("bản sửa của hợp đồng: so với bản trước, chỉ rà soát phần đã đổi, giữ quyết định; rủi ro nào còn, nào mới", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.locator("#contract-file").setInputFiles(CONTRACT_FILE);
  await expect(page.getByText(/^Đã đọc \d+ Điều/)).toBeVisible();
  await page.getByRole("row").filter({ hasText: "HD-DV-03.docx" }).getByRole("link").click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("2 rủi ro", { timeout: 30_000 });
  await finding(page, "CH-23").getByRole("button", { name: "Chấp nhận" }).click();
  await expect(page.getByText(/^Đã quyết định/)).toContainText("1/2");

  // Tải bản sửa (việc 5.1): file giống hệt bản đang có bị từ chối; bản sửa đọc xong thì sang trang so sánh
  await page.getByRole("button", { name: "Tải phiên bản mới" }).click();
  const upload = page.getByRole("region", { name: "Tải phiên bản mới lên" });
  await upload.locator("#contract-file").setInputFiles(CONTRACT_FILE);
  await expect(upload.getByRole("alert")).toContainText("File này giống hệt phiên bản 1");
  await upload.locator("#contract-file").setInputFiles(REVISED_FILE);
  await expect(page).toHaveURL(/\/contracts\/\d+\/compare\?phien_ban=2$/);

  await expect(page.getByRole("heading", { name: "Phiên bản 2 so với phiên bản 1" })).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: /^Sửa 1 Điều: Điều 8\.$/ })).toBeVisible();
  await expect(page.getByText("Phần mở đầu và thông tin các bên, Điều 1–7: giữ nguyên.")).toBeVisible();
  const article8 = page.getByRole("region", { name: "Điều 8. Quyền và nghĩa vụ của các Bên: Đã sửa" });
  await expect(article8.locator("ins")).toHaveText(`thêm: ${REVISED}`);
  await expect(article8).toContainText("8.4. Bên B có nghĩa vụ"); // đoạn ngay trước chỗ sửa
  await expect(article8.getByText(/đoạn giữ nguyên$/)).toBeVisible(); // 8.1–8.3 gộp lại
  await expect(page.getByRole("region", { name: /^Điều 9\./ })).toHaveCount(0);

  // Đổi chiều: bản 1 so với bản 2 thì khoản 8.5 là đoạn bị bỏ
  await page.getByLabel("Bản cũ").selectOption({ label: "Phiên bản 2" });
  await page.getByLabel("Bản mới").selectOption({ label: "Phiên bản 1" });
  await page.getByRole("button", { name: "So sánh", exact: true }).click();
  await expect(page).toHaveURL(/\?so_voi=2&phien_ban=1$/);
  await expect(page.getByRole("region", { name: /^Điều 8\./ }).locator("del")).toHaveText(`xóa: ${REVISED}`);

  // Bản 2 chưa rà soát: chưa so được rủi ro → rà soát bản 2 ở màn rà soát
  const risks = page.getByRole("region", { name: "Rủi ro so với lần rà soát trước" });
  await expect(risks).toContainText("Chưa so được rủi ro: cần cả hai bản đã rà soát xong.");
  await risks.getByRole("link", { name: "màn rà soát" }).click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await expect(page.getByText("Phiên bản 2 là bản sửa tiếp từ phiên bản 1.")).toBeVisible();
  await expect(contractText(page)).toContainText(REVISED);

  // Chỉ rà soát phần đã đổi (việc 5.2): Điều 8 hỏi lại; phần không đổi giữ đề xuất và quyết định
  await expect(page.getByRole("button", { name: "Rà soát toàn bộ" })).toBeVisible();
  await expect(page.getByText(/^Phiên bản 1 đã được rà soát: chỉ hỏi lại các Điều đã sửa/)).toBeVisible();
  await page.getByRole("button", { name: "Rà soát phần đã đổi" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("2 rủi ro", { timeout: 30_000 });
  await expect(page.getByText("Dùng lại kết quả phiên bản 1 cho 21/22 phần không đổi, giữ 1 quyết định.")).toBeVisible();
  const ch23 = finding(page, "CH-23");
  await expect(ch23).toContainText("Giữ từ phiên bản 1");
  await expect(ch23.getByRole("button", { name: "Chấp nhận" })).toHaveAttribute("aria-pressed", "true");
  await expect(ch23).toContainText("· giữ từ phiên bản 1");
  await expect(ch23.locator("del")).not.toHaveCount(0); // đoạn sửa đề xuất cũ vẫn còn
  await expect(page.getByText(/^Đã quyết định/)).toContainText("1/2");
  // Bản đã có kết quả: rà soát lại là rà soát toàn bộ
  await expect(page.getByRole("button", { name: "Rà soát lại" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Rà soát phần đã đổi" })).toHaveCount(0);

  await page.getByRole("link", { name: "Xem khác gì phiên bản 1" }).click();
  await expect(risks).toContainText("2 rủi ro vẫn còn, 0 mới phát sinh, 0 không còn.");
  await expect(risks).toContainText("Không có rủi ro mới.");
});

test("cảnh báo trái luật: nhóm riêng trên cùng, nguyên văn điều luật mở sẵn; bị từ chối thì trưởng phòng thấy", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.locator("#contract-file").setInputFiles(ILLEGAL_FILE);
  await expect(page.getByText(/^Đã đọc \d+ Điều/)).toBeVisible();
  await page.getByRole("row").filter({ hasText: "HD-DV-03-phat-12.docx" }).getByRole("link").click();
  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("3 rủi ro (1 trái luật)", { timeout: 30_000 });

  // Nhóm "Trái luật" đứng đầu, rồi "Rủi ro khác"; thẻ CH-13 là thẻ đầu tiên
  const headings = findings(page).getByRole("heading", { level: 2 });
  await expect(headings.first()).toHaveText("Trái luật (1)");
  await expect(headings.nth(1)).toHaveText("Rủi ro khác (2)");
  const ch13 = finding(page, "CH-13");
  await expect(findings(page).locator("article").first()).toContainText("CH-13");
  await expect(ch13).toContainText("Trái luật");
  await expect(ch13).toContainText(ILLEGAL);
  // Nguyên văn quy định chính mở sẵn (Điều 301 Luật Thương mại); căn cứ phụ và rủi ro khác thu gọn
  await expect(ch13).toContainText("Quy định bị vi phạm");
  await expect(ch13.getByRole("button", { name: /^Điều 301, Luật Thương mại/ })).toHaveAttribute("aria-expanded", "true");
  await expect(ch13.getByText(/không quá 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm/)).toBeVisible();
  await expect(ch13.getByRole("button", { name: /^Điều 266, Luật Thương mại/ })).toHaveAttribute("aria-expanded", "false");
  await expect(finding(page, "CH-23").getByRole("button", { name: /Điều 428/ }).first()).toHaveAttribute(
    "aria-expanded",
    "false",
  );

  // Từ chối cảnh báo trái luật: ô lý do nhắc ghi rõ; sau đó trang hiện cảnh báo riêng
  await ch13.getByRole("button", { name: "Từ chối" }).click();
  await expect(ch13).toContainText("Đây là cảnh báo trái luật");
  await ch13.getByLabel("Lý do từ chối").fill(ILLEGAL_REASON);
  await ch13.getByRole("button", { name: "Từ chối đề xuất" }).click();
  const rejected = page.getByRole("alert").filter({ hasText: "Đã từ chối 1 cảnh báo trái luật" });
  await expect(rejected).toContainText("CH-13");
  await expect(rejected).toContainText("Điều 12");
  for (const item of ["CH-23", "NB-08"]) {
    await finding(page, item).getByRole("button", { name: "Chấp nhận" }).click();
  }
  await expect(page.getByText(/^Đã quyết định/)).toContainText("3/3");
  await submitButton(page).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Trình", exact: true }).click();
  await expect(page.getByText("Đã trình", { exact: true })).toBeVisible();

  // Trưởng phòng: danh sách và hàng chờ nêu cảnh báo bị từ chối; trang hợp đồng có cảnh báo riêng
  await page.getByRole("button", { name: /^Tài khoản:/ }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await login(page, MANAGER);
  await expect(page).toHaveURL(/\/contracts$/);
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03-phat-12.docx" });
  await expect(row).toContainText("3 rủi ro (1 trái luật)");
  await expect(row).toContainText("Đã từ chối 1 cảnh báo trái luật");
  const item = queue(page).getByRole("listitem").filter({ hasText: "Đã từ chối 1 cảnh báo trái luật" });
  await expect(item).toContainText("3 rủi ro (1 trái luật)");
  await item.getByRole("link").click();
  await expect(page.getByRole("alert").filter({ hasText: "Đã từ chối 1 cảnh báo trái luật" })).toBeVisible();
  await expect(finding(page, "CH-13")).toContainText(`Lý do: ${ILLEGAL_REASON}`);

  // Nhật ký nêu rõ đề xuất bị từ chối là cảnh báo trái luật
  await page.getByRole("link", { name: "Nhật ký hợp đồng" }).click();
  await expect(auditLog(page)).toContainText("Rà soát xong: 3 rủi ro (1 trái luật), 0 cần xem xét");
  await expect(auditLog(page)).toContainText("Từ chối đề xuất CH-13 (Phạt vi phạm) — cảnh báo trái luật");
});

test("ghi chú checklist: trưởng phòng đọc lý do từ chối theo item, viết ghi chú (chặn họ tên), nhật ký ghi lại, bỏ ghi chú", async ({
  page,
}) => {
  await page.goto("/contracts");
  await login(page, MANAGER);
  await openMemory(page, "Ghi chú checklist");
  await expect(page).toHaveURL(/\/checklist-notes$/);
  // Mặc định: các item có đề xuất bị từ chối, kèm lý do và hợp đồng
  const card = page.getByRole("article").filter({ hasText: "CH-13 · Phạt vi phạm" });
  await expect(card).toContainText("1 từ chối");
  await expect(card).toContainText("Tỷ lệ chấp nhận: chưa có ghi chú 0% (0/1)");
  const reason = card.getByRole("region", { name: "Lý do từ chối CH-13" });
  await expect(reason).toContainText(ILLEGAL_REASON);
  await expect(reason.getByRole("link")).toHaveAttribute("href", /^\/contracts\/\d+$/);

  // Họ tên người: ghi chú đi kèm mọi lần rà soát nên máy chủ không nhận
  await card.getByRole("button", { name: "Viết ghi chú" }).click();
  const field = card.getByLabel("Ghi chú áp dụng cho CH-13");
  await field.fill(`${ITEM_NOTE} Hỏi Ông Trần Văn Bình trước khi sửa.`);
  await card.getByRole("button", { name: "Lưu ghi chú" }).click();
  await expect(card.getByRole("alert")).toContainText("Ghi chú còn thông tin riêng (họ tên người)");
  await field.fill(ITEM_NOTE);
  await card.getByRole("button", { name: "Lưu ghi chú" }).click();
  const active = card.getByRole("region", { name: "Ghi chú đang dùng của CH-13" });
  await expect(active).toContainText(ITEM_NOTE);
  await expect(active).toContainText("Trưởng phòng thử");
  await expect(card.getByRole("button", { name: "Sửa ghi chú" })).toBeVisible();
  // Item do code kiểm (thiếu điều khoản): không có nút viết ghi chú
  await page.getByRole("link", { name: "Tất cả item" }).click();
  const missing = page.getByRole("article").filter({ hasText: "CH-01 · " });
  await expect(missing).toContainText("Không ghi chú được: Item do code kiểm");
  await expect(missing.getByRole("button", { name: "Viết ghi chú" })).toHaveCount(0);
  await page.getByRole("link", { name: "Có ghi chú" }).click();
  await expect(page.getByRole("article")).toHaveCount(1);

  await page.goto("/audit?group=ghi_chu_checklist");
  await expect(auditLog(page)).toContainText("Viết ghi chú áp dụng cho CH-13 (Phạt vi phạm)");
  await expect(auditLog(page)).not.toContainText(ITEM_NOTE); // nhật ký chỉ ghi mã

  // Bỏ ghi chú: bắt buộc lý do; bản cũ vẫn còn trong "Các bản trước"
  await page.goto("/checklist-notes?filter=co_ghi_chu");
  await card.getByRole("button", { name: "Bỏ ghi chú" }).click();
  await expect(card.getByRole("button", { name: "Bỏ ghi chú" })).toBeDisabled();
  await card.getByLabel("Lý do bỏ ghi chú của CH-13").fill("Đã đưa vào checklist.");
  await card.getByRole("button", { name: "Bỏ ghi chú" }).click();
  await expect(page.getByText("Chưa item nào có ghi chú áp dụng.")).toBeVisible();
  await page.getByRole("link", { name: "Có từ chối" }).click();
  await card.getByText("Các bản trước (1)").click();
  await expect(card).toContainText("Đã đưa vào checklist.");
  await expect(card.getByRole("button", { name: "Viết ghi chú" })).toBeVisible();

  // Chuyên viên: không có mục, mở thẳng thì báo không có quyền
  await page.context().clearCookies();
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await expect(page).toHaveURL(/\/contracts$/);
  await expect(page.getByRole("link", { name: "Ghi chú checklist" })).toHaveCount(0);
  await openMemory(page);
  await expect(memoryNav(page).getByRole("link", { name: "Kho điều khoản" })).toBeVisible();
  await expect(memoryNav(page).getByRole("link", { name: "Ghi chú checklist" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Quản lý ghi chú" })).toHaveCount(0);
  await page.goto("/checklist-notes");
  await expect(page.getByText("Không có quyền xem ghi chú checklist")).toBeVisible();
});

test("phần căn cứ viện dẫn văn bản hết hiệu lực: đề xuất thay, danh sách văn bản đã kiểm, áp dụng khi duyệt", async ({
  page,
}) => {
  const highlighted = () =>
    page.evaluate(() => {
      const highlight = CSS.highlights.get("finding-quote");
      return highlight ? [...highlight].map((range) => range.toString()).join("") : "";
    });
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.locator("#contract-file").setInputFiles(OLD_BASIS_FILE);
  await expect(page.getByText(/^Đã đọc \d+ Điều/)).toBeVisible();
  await page.getByRole("row").filter({ hasText: "HD-DV-03-can-cu-cu.docx" }).getByRole("link").click();
  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("3 rủi ro", { timeout: 30_000 });

  // Thẻ CC-01: lý do kèm câu bãi bỏ trong kho luật, đoạn sửa thay bằng Bộ luật Dân sự 2015
  const cc01 = finding(page, "CC-01");
  await expect(cc01).toContainText("Bộ luật Dân sự số 33/2005/QH11 đã hết hiệu lực từ ngày 01/01/2017");
  await expect(cc01).toContainText(OLD_BASIS);
  await expect(cc01.getByRole("button", { name: /^Điều 689, Bộ luật Dân sự/ })).toBeVisible();
  // đoạn sửa hiện như track-changes: chỉ số hiệu đổi
  await expect(cc01.getByRole("deletion")).toHaveText("xóa: 33/2005/QH11");
  await expect(cc01.getByRole("insertion")).toHaveText("thêm: 91/2015/QH13");
  await cc01.getByRole("button", { name: "Xem phần căn cứ" }).click();
  await expect.poll(highlighted).toBe(OLD_BASIS);

  // Danh sách văn bản ở phần căn cứ: cả văn bản còn hiệu lực, để biết đã kiểm những gì
  const bases = findings(page).getByRole("region", { name: "Văn bản ở phần căn cứ" });
  await expect(bases).toContainText("Phần căn cứ: 3 văn bản pháp luật");
  await expect(bases).toContainText("1 hết hiệu lực · 1 hết hiệu lực một phần · 1 còn hiệu lực");
  await bases.getByRole("button", { name: /^Phần căn cứ:/ }).click();
  await expect(bases).toContainText("Đang áp dụng: Bộ luật Dân sự số 91/2015/QH13.");
  await expect(bases).toContainText("Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15");
  await bases.getByRole("button", { name: "Xem phần căn cứ" }).click();
  await expect(contractText(page).locator("#can-cu")).toHaveAttribute("data-active", "");

  for (const item of ["CC-01", "CH-23", "NB-08"]) {
    await finding(page, item).getByRole("button", { name: "Chấp nhận" }).click();
  }
  await expect(page.getByText(/^Đã quyết định/)).toContainText("3/3");
  await submitButton(page).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Trình", exact: true }).click();
  await expect(page.getByText("Đã trình", { exact: true })).toBeVisible();

  // Trưởng phòng duyệt: bản đã duyệt có phần căn cứ mới
  await page.getByRole("button", { name: /^Tài khoản:/ }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await login(page, MANAGER);
  await expect(page).toHaveURL(/\/contracts$/);
  await page.getByRole("row").filter({ hasText: "HD-DV-03-can-cu-cu.docx" }).getByRole("link").click();
  await page.getByRole("button", { name: "Duyệt", exact: true }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Duyệt", exact: true }).click();
  const approved = page.getByRole("region", { name: "Bản đã duyệt — phiên bản 2" });
  // cả ba thay đổi áp dụng được (khung chỉ liệt kê thay đổi phải sửa tay)
  await expect(approved).toContainText("Gồm 3 thay đổi đã chấp nhận: sửa 2 chỗ, chèn 1 điều khoản (Điều 18a).");
  // Nội dung bản đã duyệt (file Word sinh từ đây): dòng căn cứ đã thay, các dòng khác giữ nguyên
  const contractId = /\/contracts\/(\d+)/.exec(page.url())?.[1];
  const content = await page.request.get(`/api/contracts/${contractId}/versions/2/content`);
  const preamble: string[] = (await content.json()).preamble;
  expect(preamble[0]).toBe("Căn cứ Bộ luật Dân sự số 91/2015/QH13;");
  expect(preamble.slice(1).join(" ")).toContain("Luật Thương mại số 36/2005/QH11");
});

test("soạn dự thảo: điền phiếu từ mô tả, hỏi lại thông tin thiếu, thêm điều khoản ưa dùng, tự rà soát", async ({
  page,
}) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.getByRole("link", { name: "Soạn dự thảo" }).click();
  await expect(page).toHaveURL(/\/drafts$/);

  await page.getByLabel("Mô tả yêu cầu soạn dự thảo").fill(DRAFT_REQUEST);
  await page.getByRole("button", { name: "Điền phiếu từ mô tả" }).click();
  await expect(page.getByText("Hợp đồng dịch vụ: điền 4 thông tin từ mô tả")).toBeVisible();
  await expect(page.getByText(/Bỏ 1 giá trị không chép đúng từ mô tả/)).toBeVisible();
  await expect(page.getByLabel(/^Tên doanh nghiệp bên cung ứng dịch vụ/)).toHaveValue("Công ty TNHH Sạch Việt");
  await expect(page.getByLabel(/^Thuế suất GTGT/)).toHaveValue(""); // không có trong mô tả

  // Hợp đồng lao động chưa điền gì: thông tin bắt buộc thiếu thì hỏi lại, không soạn
  await page.getByRole("combobox", { name: "Loại hợp đồng" }).selectOption({ label: "Hợp đồng lao động" });
  await page.getByRole("button", { name: "Soạn dự thảo" }).click();
  const missing = page.getByRole("alert").filter({ hasText: "Còn thiếu thông tin bắt buộc" });
  await expect(missing).toContainText("Họ tên người lao động");
  await expect(missing).toContainText("Mức lương (đồng/tháng)");
  await expect(page).toHaveURL(/\/drafts$/);

  // Quay lại hợp đồng dịch vụ: phiếu còn nguyên; thêm điều khoản ưa dùng đã duyệt (6.1)
  await page.getByRole("combobox", { name: "Loại hợp đồng" }).selectOption({ label: "Hợp đồng dịch vụ" });
  await expect(page.getByLabel(/^Dịch vụ cần thuê/)).toHaveValue("vệ sinh tòa nhà X Tower");
  await page.getByLabel(new RegExp(`^${LIBRARY_TITLE}`)).check();
  await page.getByRole("button", { name: "Soạn dự thảo" }).click();

  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(DRAFT_TITLE);
  const draft = page.getByRole("region", { name: /^Dự thảo soạn từ mẫu MAU-DV/ });
  await expect(draft).toContainText(/Điền 4 thông tin \(4 từ mô tả\), còn \d+ ô \[●\]/);
  await expect(draft).toContainText(/thêm 1 điều khoản ưa dùng \(Điều \d+\)/);
  await expect(draft).toContainText("Tự rà soát (không dùng AI): không thiếu điều khoản hay thông tin bắt buộc nào");
  await expect(draft.getByRole("link", { name: /Tải file Word/ })).toHaveAttribute("href", /\/versions\/1\/file$/);
  await expect(contractText(page)).toContainText("600.000.000 VNĐ (bằng chữ: Sáu trăm triệu đồng)");
  await expect(contractText(page)).toContainText(LIBRARY_BODY.replace("[…]", "[●]"));
  await expect(page.getByRole("button", { name: "Rà soát hợp đồng" })).toBeVisible();

  await page.getByRole("link", { name: "Nhật ký hợp đồng" }).click();
  await expect(auditLog(page)).toContainText(/Soạn dự thảo phiên bản 1 từ mẫu MAU-DV: điền 4 thông tin \(4 từ mô tả\)/);
});

test("soạn tiếp dự thảo: danh sách đánh dấu dự thảo; phiếu điền sẵn như lần trước, điền nốt thành phiên bản 2", async ({
  page,
}) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  const row = page.getByRole("row").filter({ hasText: DRAFT_TITLE });
  await expect(row).toContainText("Dự thảo từ mẫu MAU-DV");
  await row.getByRole("link", { name: DRAFT_TITLE }).click();
  await page
    .getByRole("region", { name: /^Dự thảo soạn từ mẫu MAU-DV/ })
    .getByRole("link", { name: "Soạn tiếp từ phiếu" })
    .click();
  await expect(page).toHaveURL(/\/drafts\?soan_tiep=\d+$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Soạn tiếp dự thảo");

  // Phiếu như phiên bản 1: giá trị đã điền, điều khoản ưa dùng đã thêm; không đổi loại hợp đồng
  await expect(page.getByLabel(/^Tên doanh nghiệp bên cung ứng dịch vụ/)).toHaveValue("Công ty TNHH Sạch Việt");
  await expect(page.getByLabel(/^Dịch vụ cần thuê/)).toHaveValue("vệ sinh tòa nhà X Tower");
  await expect(page.getByLabel(new RegExp(`^${LIBRARY_TITLE}`))).toBeChecked();
  await expect(page.getByRole("combobox", { name: "Loại hợp đồng" })).toBeDisabled();
  await expect(page.getByLabel("Tên hợp đồng (không bắt buộc)")).toHaveCount(0);
  const save = page.getByRole("button", { name: "Soạn phiên bản 2" });
  await expect(save).toBeDisabled();
  await expect(page.getByText("Phiếu chưa đổi gì so với phiên bản 1")).toBeVisible();

  await page.getByLabel(/^Thuế suất GTGT/).fill("8");
  await save.click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(DRAFT_TITLE);
  const draft = page.getByRole("region", { name: "Dự thảo soạn từ mẫu MAU-DV của X — phiên bản 2" });
  await expect(draft).toContainText(/Điền 5 thông tin \(4 từ mô tả\), còn \d+ ô \[●\]/);
  await expect(draft).toContainText(/thêm 1 điều khoản ưa dùng/);
  await expect(contractText(page)).toContainText("đã bao gồm thuế GTGT 8%");
  await page.getByRole("link", { name: "Nhật ký hợp đồng" }).click();
  await expect(auditLog(page)).toContainText(
    /Soạn dự thảo phiên bản 2 \(soạn tiếp từ phiên bản 1\) từ mẫu MAU-DV: điền 5 thông tin \(4 từ mô tả\)/,
  );
});

test("bộ nhớ tổ chức: trưởng phòng gộp hai điều khoản gần giống, tìm không dấu, sửa câu chữ thành bản sửa", async ({
  page,
}) => {
  // Chuyên viên đề nghị một câu gần giống điều khoản đã có trong kho (từ bản sửa của HD-DV-03)
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await page.getByRole("row").filter({ hasText: "HD-DV-03-ban-sua.docx" }).getByRole("link").click();
  const ch23 = finding(page, "CH-23");
  await ch23.getByRole("button", { name: "Sửa" }).click();
  await ch23.getByLabel("Câu / điều khoản sau khi sửa").fill(SIMILAR_BODY);
  await ch23.getByRole("button", { name: "Lưu và chấp nhận" }).click();
  await ch23.getByRole("button", { name: "Đề nghị đưa vào kho" }).click();
  const form = ch23.getByRole("form", { name: "Đề nghị đưa vào kho điều khoản" });
  await expect(form.getByLabel("Câu chữ đưa vào kho")).toHaveValue(SIMILAR_BODY);
  await form.getByLabel("Tên điều khoản").fill(SIMILAR_TITLE);
  await form.getByRole("button", { name: "Gửi trưởng phòng duyệt" }).click();
  await expect(ch23).toContainText("Đã đề nghị đưa vào kho, chờ trưởng phòng duyệt");

  // Trưởng phòng: bộ nhớ tổ chức báo việc cần làm — đề nghị chờ duyệt, rồi cặp gần giống
  await page.context().clearCookies();
  await page.goto("/contracts");
  await login(page, MANAGER);
  await openMemory(page);
  await expect(page.getByText(/^1 điều khoản đang dùng/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Phiếu soạn dự thảo" })).toContainText("Hợp đồng dịch vụ — mẫu MAU-DV");
  await page.getByRole("link", { name: "1 đề nghị chờ bạn duyệt" }).click();
  await page
    .getByRole("article")
    .filter({ hasText: SIMILAR_TITLE })
    .getByRole("button", { name: "Duyệt vào kho" })
    .click();
  await expect(page.getByText("Không có đề nghị nào đang chờ duyệt.")).toBeVisible();

  await openMemory(page);
  await page.getByRole("link", { name: "1 cặp điều khoản gần giống nhau — xem và gộp" }).click();
  await expect(page).toHaveURL(/\?status=da_duyet#gan-giong$/);
  const pairs = page.getByRole("region", { name: "Điều khoản gần giống nhau (1)" });
  await expect(pairs).toContainText("giống 88%");
  await expect(pairs.locator("ins").filter({ hasText: "bằng văn bản cho Bên kia" })).toHaveCount(1);
  // Giữ điều khoản đề nghị trước, gộp điều khoản mới vào
  await pairs.getByRole("button", { name: /^Giữ #\d+, gộp #\d+ vào$/ }).first().click();
  await pairs.getByLabel("Ghi chú khi gộp (không bắt buộc)").fill("Hai bản chỉ khác cách báo.");
  await pairs.getByRole("button", { name: /^Gộp #\d+ vào #\d+$/ }).click();
  await expect(pairs).toHaveCount(0);
  const kept = page.getByRole("article").filter({ hasText: LIBRARY_TITLE });
  await expect(kept).toContainText(/Liên quan: Gộp từ #\d+/);
  await expect(page.getByRole("article").filter({ hasText: SIMILAR_TITLE })).toHaveCount(0);

  // Tìm không dấu; bộ lọc trạng thái giữ chữ đang tìm
  const search = page.getByRole("search", { name: "Tìm trong kho điều khoản" });
  await search.getByRole("searchbox", { name: "Tìm điều khoản" }).fill("cham dut khac phuc");
  await search.getByRole("button", { name: "Tìm" }).click();
  await expect(page).toHaveURL(/\?status=da_duyet&q=cham\+dut\+khac\+phuc$/);
  await expect(page.getByText("1 điều khoản khớp “cham dut khac phuc”.")).toBeVisible();
  await page.getByRole("link", { name: "Tất cả", exact: true }).click();
  await expect(page.getByText("2 điều khoản khớp “cham dut khac phuc”.")).toBeVisible();
  const merged = page.getByRole("article").filter({ hasText: SIMILAR_TITLE });
  await expect(merged).toContainText(/Ngừng dùng: Trưởng phòng thử, .+ — Gộp vào điều khoản #\d+: Hai bản chỉ khác cách báo\./);
  await expect(merged).toContainText(/Liên quan: Đã gộp vào #\d+/);
  await search.getByRole("searchbox", { name: "Tìm điều khoản" }).fill("bao hiem chay no");
  await search.getByRole("button", { name: "Tìm" }).click();
  await expect(page.getByText("Không có điều khoản nào khớp.")).toBeVisible();

  // Sửa câu chữ: thành bản sửa đã duyệt, bản cũ ngừng dùng (vẫn tra lại được)
  await page.goto("/preferred-clauses?status=da_duyet");
  await kept.getByRole("button", { name: "Sửa" }).click();
  const revise = kept.getByRole("form", { name: /^Sửa điều khoản #\d+$/ });
  await expect(revise.getByRole("button", { name: "Lưu bản sửa" })).toBeDisabled(); // chưa sửa gì
  await revise.getByLabel("Câu chữ", { exact: true }).fill(REVISED_CLAUSE);
  await revise.getByLabel("Vì sao sửa (không bắt buộc)").fill("Rút ngắn thời hạn khắc phục.");
  await revise.getByRole("button", { name: "Lưu bản sửa" }).click();
  const revised = page.getByRole("article").filter({ hasText: REVISED_CLAUSE });
  await expect(revised).toContainText(/Sửa và duyệt: Trưởng phòng thử, .+ — Rút ngắn thời hạn khắc phục\./);
  await expect(revised).toContainText(/Liên quan: Bản sửa của #\d+/);
  await expect(page.getByRole("article").filter({ hasText: LIBRARY_BODY })).toHaveCount(0);
  await page.getByRole("link", { name: "Ngừng dùng", exact: true }).click();
  await expect(page.getByRole("article").filter({ hasText: LIBRARY_BODY })).toContainText(
    /Thay bằng bản sửa #\d+: Rút ngắn thời hạn khắc phục\./,
  );

  await page.goto("/audit?group=kho_dieu_khoan");
  await expect(auditLog(page)).toContainText(/Gộp điều khoản #\d+ \(CH-23, .+\) vào điều khoản #\d+/);
  await expect(auditLog(page)).toContainText(
    /Sửa câu chữ trong kho điều khoản ưa dùng: điều khoản #\d+ \(CH-23, .+\) thay cho điều khoản #\d+/,
  );
  await expect(auditLog(page)).not.toContainText("15 ngày"); // nhật ký không chép câu chữ
});

test("hợp đồng dài 39 trang: đọc đủ 31 Điều và 8 phụ lục, báo trước rà soát mất 5–10 phút", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await expect(page).toHaveURL(/\/contracts$/);
  await page.locator("#contract-file").setInputFiles(LONG_FILE);
  await expect(page.getByText(/^Đã đọc 31 Điều; Tập đoàn X là Bên A/)).toBeVisible();
  await page.getByRole("row").filter({ hasText: "HD-MB-DAI.docx" }).getByRole("link").click();
  await expect(page).toHaveURL(/\/contracts\/\d+$/);
  await expect(contractText(page)).toContainText("PHỤ LỤC 08: CÁC BIỂU MẪU");

  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toBeVisible({ timeout: 60_000 });
  // Hợp đồng thường "2–3 phút"; hợp đồng dài: số lần gọi mô hình tăng theo số Điều và phụ lục
  await page.getByRole("button", { name: "Rà soát lại" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("mất 5–10 phút");
  await dialog.getByRole("button", { name: "Thôi" }).click();
  await expect(dialog).toHaveCount(0);
});

test("header bảo mật; yêu cầu ghi gửi từ trang web khác bị chặn", async ({ page, request }) => {
  const response = await page.goto("/login");
  const headers = response!.headers();
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  // Không dùng no-referrer: khi đó trình duyệt gửi "Origin: null", proxy /api chặn nhầm mọi POST
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");

  const forged = await request.post("/api/auth/login", {
    headers: { origin: "https://evil.example" },
    data: { email: SPECIALIST, password: PASSWORD },
  });
  expect(forged.status()).toBe(403);
  expect(await forged.json()).toEqual({ detail: "Yêu cầu gửi từ trang web khác bị chặn." });
});

test("đăng xuất thu hồi phiên", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await expect(page).toHaveURL(/\/contracts$/);
  await page.getByRole("button", { name: /^Tài khoản:/ }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/contracts");
  await expect(page).toHaveURL(/\/login$/);
});
