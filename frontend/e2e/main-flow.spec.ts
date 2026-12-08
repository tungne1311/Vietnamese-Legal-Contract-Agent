/**
 * Luồng chính (việc 3.7): đăng nhập → tải hợp đồng lên → rà soát → xem đề xuất → quyết định, và
 * phân quyền giữa chuyên viên / trưởng phòng. Backend là máy chủ thử với LLM giả
 * (backend/tests/e2e_server.py): rà soát HD-DV-03 luôn ra 2 đề xuất —
 *   CH-23 (Điều 17, chỉ Bên B được đơn phương chấm dứt) kèm đoạn sửa kiểu "thay";
 *   NB-08 (thiếu cam kết chống hối lộ) kèm điều khoản chèn "Điều 19".
 * Các test dùng chung database của lần chạy nên chạy lần lượt.
 */
import { expect, test, type Page } from "@playwright/test";

import { CONTRACT_FILE, MANAGER, PASSWORD, SPECIALIST } from "./accounts";

test.describe.configure({ mode: "serial" });

async function login(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
}

const findings = (page: Page) => page.getByRole("region", { name: "Đề xuất" });
const contractText = (page: Page) => page.getByRole("region", { name: "Toàn văn hợp đồng" });
const finding = (page: Page, item: string) => findings(page).locator("article").filter({ hasText: item });

test("chưa đăng nhập thì về trang đăng nhập; đăng nhập sai báo lỗi và giữ email", async ({ page }) => {
  await page.goto("/contracts");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();

  await login(page, SPECIALIST, "sai-mat-khau-123");
  await expect(page.getByRole("alert").filter({ hasText: "Email hoặc mật khẩu không đúng" })).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveValue(SPECIALIST);
  await expect(page.getByLabel("Mật khẩu", { exact: true })).toBeFocused();
});

test("chuyên viên: tải lên, rà soát, xem đề xuất, chấp nhận và từ chối", async ({ page }) => {
  await page.goto("/contracts");
  await login(page, SPECIALIST);
  await expect(page).toHaveURL(/\/contracts$/);
  await expect(page.getByRole("link", { name: "Tài khoản" })).toHaveCount(0); // mục của trưởng phòng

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

  // Rà soát: tiến độ từng bước, xong thì hiện kết quả
  await page.getByRole("button", { name: "Rà soát hợp đồng" }).click();
  await expect(page.getByText(/^Rà soát lúc/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/^Rà soát lúc/)).toContainText("2 rủi ro, 0 cần xem xét");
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

  // Từ chối NB-08: bắt buộc lý do; khối chèn trong toàn văn chuyển sang "Từ chối"
  await nb08.getByRole("button", { name: "Từ chối" }).click();
  const reject = nb08.getByRole("button", { name: "Từ chối đề xuất" });
  await expect(reject).toBeDisabled();
  await nb08.getByLabel("Lý do từ chối").fill("Đã có quy chế chống hối lộ riêng ký kèm hợp đồng.");
  await reject.click();
  await expect(page.getByText(/^Đã quyết định/)).toContainText("2/2");
  await expect(nb08).toContainText("Lý do: Đã có quy chế chống hối lộ riêng ký kèm hợp đồng.");
  await expect(insertion).toContainText("Từ chối");

  // Chuyên viên không mở được trang của trưởng phòng
  await page.goto("/users");
  await expect(page.getByText("Không có quyền xem danh sách tài khoản")).toBeVisible();
});

test("trưởng phòng xem quyết định kèm lý do nhưng không quyết định thay", async ({ page }) => {
  await page.goto("/users");
  await expect(page).toHaveURL(/\/login\?next=%2Fusers$/);
  await login(page, MANAGER);
  await expect(page).toHaveURL(/\/users$/); // quay lại đúng trang đang mở
  await expect(page.getByRole("cell", { name: SPECIALIST })).toBeVisible();

  await page.getByRole("link", { name: "Hợp đồng", exact: true }).click();
  const row = page.getByRole("row").filter({ hasText: "HD-DV-03.docx" });
  await expect(row).toContainText("Chuyên viên thử"); // cột người phụ trách
  await expect(row).toContainText("2 rủi ro");
  await row.getByRole("link").click();

  await expect(page.getByText(/^Đã quyết định/)).toContainText("2/2");
  await expect(findings(page)).toContainText("Lý do: Đã có quy chế chống hối lộ riêng");
  await expect(findings(page).getByRole("button", { name: "Chấp nhận" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Rà soát/ })).toHaveCount(0);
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
