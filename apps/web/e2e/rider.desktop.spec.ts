import { expect, test } from "@playwright/test";
import { CLUJ, mockRider } from "./rider-fixtures";

// T21 §2–3 (#38): the audit page for Cluj, the stage plot, the email. The Cluj answer comes from the real rules.
test.describe("Rider Auditor (T21 §2–3)", () => {
  test("TC-RID-11 the Cluj audit: summary on top, checks grouped red → yellow → green", async ({ page }) => {
    const state = await mockRider(page, "tour_manager", { audited: false });
    await page.goto("/rider");
    await expect(page.getByTestId("rider-summary")).toContainText("24 de cerințe; canalele 1–16, din tabelul de pe pagina 3");
    await expect(page.getByTestId("empty-state")).toContainText("Nicio verificare pentru Cluj-Napoca");
    await page.getByTestId("audit-start").click();
    await expect(page.getByTestId("audit-summary")).toHaveText("2 probleme grave, 2 de confirmat, 20 în regulă");
    expect(state.posts).toBe(1);
    const rows = page.getByTestId("check-row");
    await expect(rows).toHaveCount(24);
    const statuses = await rows.evaluateAll((els) => els.map((e) => e.getAttribute("data-status")));
    expect(statuses).toEqual([...Array(2).fill("red"), ...Array(2).fill("yellow"), ...Array(20).fill("green")]);
    await expect(page.getByTestId("checks-red")).toContainText("sala are 4, rider-ul cere 5");
    await expect(page.getByTestId("checks-red")).toContainText("sala are 2 circuite de 32 A, rider-ul cere 3");
    await expect(page.getByTestId("checks-yellow")).toContainText("echivalent, de confirmat: sala are Shure Beta 58A");
    await expect(page.getByTestId("checks-yellow")).toContainText("lipsesc 2, se pot aduce de trupă");
  });

  test("TC-RID-13 the Cluj stage plot: the TC-RID-12 colours, a click on mon5 shows the monitors check", async ({ page }) => {
    await mockRider(page);
    await page.goto("/rider");
    const plot = page.getByTestId("stage-plot");
    await expect(plot).toBeVisible();
    const status = async (id: string) => page.getByTestId(`plot-${id}`).getAttribute("data-status");
    for (const id of ["mon5", "power-sl"]) expect(await status(id)).toBe("red");
    for (const id of ["vox", "bass", "keys", "playback"]) expect(await status(id)).toBe("yellow");
    for (const id of ["mon1", "mon2", "mon3", "mon4", "drums", "guitar", "bv"]) expect(await status(id)).toBe("green");
    const red = await page.locator("[data-testid^='plot-'][data-status='red']").evaluateAll((els) => els.map((e) => e.getAttribute("data-testid")));
    expect(red.sort()).toEqual(["plot-mon5", "plot-power-sl"]);
    await expect(page.getByTestId("plot-mon5")).toHaveAttribute("aria-label", "Monitor 5: problemă gravă");
    await page.getByTestId("plot-mon5").locator("circle").first().click(); // its hit target
    const selection = page.getByTestId("plot-selection");
    await expect(selection).toContainText("Monitor 5");
    await expect(selection).toContainText("5 × Wedge");
    await expect(selection).toContainText("sala are 4, rider-ul cere 5");
    const wedge = CLUJ.checks.find((c) => c.item_normalized === "wedge")!;
    await expect(page.locator(`[data-check-id='${wedge.id}']`)).toHaveClass(/highlight/);
  });

  test("TC-RID-15 Copy and Open in email for Cluj; past 1.800 characters only Copy is left", async ({ page, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const state = await mockRider(page);
    await page.goto("/rider");
    await expect(page.getByTestId("email-subject")).toHaveText("Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice");
    await expect(page.getByTestId("email-to")).toHaveText("productie@exemplu.ro");
    await expect(page.getByTestId("email-body")).toHaveValue(CLUJ.email.body);

    await page.getByTestId("email-copy").click();
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(CLUJ.email.body);
    await expect.poll(() => state.patches).toContainEqual({ status: "copied" });
    await expect(page.getByTestId("email-status")).toHaveText("copiat");

    const href = (await page.getByTestId("email-mailto").getAttribute("href"))!;
    expect(href.startsWith("mailto:productie@exemplu.ro?")).toBe(true);
    const params = new URLSearchParams(href.slice(href.indexOf("?") + 1));
    expect(params.get("subject")).toBe(CLUJ.email.subject);
    expect(params.get("body")).toBe(CLUJ.email.body);
    expect(href.length).toBeLessThanOrEqual(1800);
    // the email client is not opened in the test; the click still records the status
    await page.evaluate(() => document.addEventListener("click", (e) => {
      if ((e.target as Element).closest("a[href^='mailto:']")) e.preventDefault();
    }, true));
    await page.getByTestId("email-mailto").click();
    await expect.poll(() => state.patches).toContainEqual({ status: "opened_mailto" });
    await expect(page.getByTestId("email-status")).toHaveText("deschis în email");

    const long = `${CLUJ.email.body}\n\n${"Detalii suplimentare despre montaj și program. ".repeat(40)}`;
    await page.getByTestId("email-body").fill(long);
    await expect(page.getByTestId("email-mailto")).toHaveCount(0);
    await expect(page.getByTestId("email-too-long")).toHaveText("Textul e prea lung pentru deschiderea directă");
    await expect(page.getByTestId("email-copy")).toBeVisible();
    await page.getByTestId("email-copy").click();
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(long);
    await expect.poll(() => state.patches.some((p) => p.body === long)).toBe(true);
  });

  test("crew and artist see the same page, without editing", async ({ page }) => {
    await mockRider(page, "crew");
    await page.goto("/rider");
    await expect(page.getByTestId("audit-summary")).toHaveText("2 probleme grave, 2 de confirmat, 20 în regulă");
    await expect(page.getByTestId("audit-start")).toHaveCount(0);
    await expect(page.getByTestId("rider-upload")).toHaveCount(0);
    await expect(page.getByTestId("email-body")).toHaveAttribute("readonly", "");
    await expect(page.getByTestId("email-mailto")).toHaveCount(0);
  });

  test("the label does not see the rider", async ({ page }) => {
    await mockRider(page, "label");
    await page.goto("/rider");
    await expect(page.getByTestId("empty-state")).toContainText("Rider Auditor e pentru tour manager, artist și echipă");
  });
});
