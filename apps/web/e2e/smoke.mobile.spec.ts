import { expect, test } from "@playwright/test";

test.describe("WEB-SMOKE public pages (phone)", () => {
  test("WEB-SMOKE /c/[code] renders without the dashboard header", async ({ page }) => {
    await page.goto("/c/ecou-demo");
    await expect(page.getByTestId("concert-code")).toHaveText("ecou-demo");
    await expect(page.getByTestId("app-header")).toHaveCount(0);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0); // fits the phone, no horizontal scroll
  });

  test("WEB-SMOKE /f/[token] does not show the token", async ({ page }) => {
    const token = "secret-fan-token-123";
    await page.goto(`/f/${token}`);
    await expect(page.getByRole("heading", { level: 1, name: "Clipul tău" })).toBeVisible();
    await expect(page.locator("body")).not.toContainText(token);
  });

  test("WEB-SMOKE /d/[token] renders the read-only day sheet page", async ({ page }) => {
    await page.goto("/d/abc");
    await expect(page.getByRole("heading", { level: 1, name: "Programul zilei" })).toBeVisible();
  });
});
