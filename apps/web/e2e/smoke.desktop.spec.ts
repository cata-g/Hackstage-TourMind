import { expect, test } from "@playwright/test";
import { ME, mockMe } from "./fixtures";

const FEATURES = [
  ["/memory", "Tour Memory"],
  ["/report", "Show Report"],
  ["/rider", "Rider"],
  ["/crew", "Echipa"],
  ["/radar", "Tour Radar"],
  ["/planner", "Tour Planner"],
] as const;

test.describe("WEB-SMOKE dashboard (1440 × 900)", () => {
  for (const [path, title] of FEATURES) {
    test(`WEB-SMOKE ${path} has the common header`, async ({ page }) => {
      await mockMe(page);
      await page.goto(path);
      const header = page.getByTestId("app-header");
      await expect(header).toBeVisible();
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(header.getByRole("link", { name: title })).toHaveAttribute("aria-current", "page");
      await expect(page.getByTestId("tour-select")).toHaveValue(ME.tours[0].tour_id);
      await expect(page.getByTestId("role-badge")).toHaveText("Tour manager");
      await expect(page.getByTestId("role-switcher-slot")).toBeAttached();
      if (!["/radar", "/memory", "/report", "/rider"].includes(path)) await expect(page.getByTestId("empty-state")).toBeVisible(); // radar: #46, memory: #25, report: #34, rider: #38
    });
  }

  test("WEB-SMOKE tour selector changes the role badge and is remembered", async ({ page }) => {
    await mockMe(page);
    await page.goto("/radar");
    await page.getByTestId("tour-select").selectOption(ME.tours[1].tour_id);
    await expect(page.getByTestId("role-badge")).toHaveText("Label");
    await page.goto("/report");
    await expect(page.getByTestId("tour-select")).toHaveValue(ME.tours[1].tour_id);
  });

  test("WEB-SMOKE without a session the header says so, no switcher outside demo mode", async ({ page }) => {
    await mockMe(page, 401, { detail: "autentificare necesară" });
    await page.goto("/radar");
    await expect(page.getByTestId("app-header")).toContainText("Neautentificat");
    await expect(page.getByTestId("role-switcher-slot")).toHaveCount(0);
  });

  test("WEB-SMOKE API down shows the error state with retry", async ({ page }) => {
    await mockMe(page, 502, "bad gateway");
    await page.goto("/crew");
    await expect(page.getByTestId("error-state")).toBeVisible();
    await expect(page.getByRole("button", { name: "Încearcă din nou" })).toBeVisible();
  });
});
