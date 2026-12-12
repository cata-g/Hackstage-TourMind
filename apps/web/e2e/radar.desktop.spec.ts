import { expect, test } from "@playwright/test";
import { IDS, mockRadar } from "./radar-fixtures";

test.describe("Tour Radar (T23 §2, §4)", () => {
  test("TC-TR-08 the map renders offline: 5 points, route by date, Cluj reaction, pace colours, break-even badge", async ({ page }) => {
    const { external } = await mockRadar(page, "tour_manager");
    await page.goto("/radar");
    const map = page.getByTestId("tour-map");
    await expect(map).toBeVisible();
    await expect(map.locator("[data-testid^='map-point-']")).toHaveCount(5);
    await expect(page.getByTestId("map-route")).toHaveAttribute("data-order",
      "ecou-demo,ecou-cluj,ecou-iasi,ecou-brasov,ecou-timisoara"); // the live concert first
    await expect(page.getByTestId("map-label-ecou-cluj")).toHaveText("Cluj · 0,62 · «Ecou»");
    await expect(page.getByTestId("map-point-ecou-iasi")).toHaveAttribute("data-status", "green");
    await expect(page.getByTestId("map-point-ecou-timisoara")).toHaveAttribute("data-status", "green");
    await expect(page.getByTestId("map-point-ecou-brasov")).toHaveAttribute("data-status", "red");
    await expect(page.getByTestId("break-even-badge-ecou-brasov")).toBeVisible();
    await expect(page.getByTestId("break-even-badge-ecou-iasi")).toHaveCount(0);
    // the city panel opens on the red city, with the alert and the chart
    await expect(page.getByTestId("break-even-alert")).toContainText("695");
    await expect(page.getByTestId("break-even-line")).toBeAttached();
    await expect(page.getByTestId("concert-row-ecou-brasov")).toContainText("risc de pierdere");
    expect(external).toEqual([]); // nothing was fetched from outside the web origin
  });

  test("TC-TR-09 the label sees Brașov red, without the break-even badge or any cost", async ({ page }) => {
    await mockRadar(page, "label");
    await page.goto("/radar");
    await expect(page.getByTestId("map-point-ecou-brasov")).toHaveAttribute("data-status", "red");
    await expect(page.locator("[data-testid^='break-even-badge-']")).toHaveCount(0);
    await expect(page.getByTestId("city-panel")).toBeVisible();
    await expect(page.getByTestId("break-even-alert")).toHaveCount(0);
    await expect(page.getByTestId("break-even-line")).toHaveCount(0);
    await expect(page.getByTestId("cost-form")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Aprobă" })).toHaveCount(0); // no decisions for the label
    await expect(page.getByTestId("setlist-card")).toBeVisible(); // the proposals are visible
  });

  test("TC-TR-17 three slow songs in a row by drag & drop: rule 4 warning, approval still possible", async ({ page }) => {
    const { decisions } = await mockRadar(page, "tour_manager");
    await page.goto("/radar");
    const card = page.getByTestId("setlist-card");
    await expect(card.getByTestId("setlist-basis")).toContainText("1 concert (Cluj, date demonstrative)");
    await expect(card.getByTestId("setlist-song-ecou")).toContainText("de pe 9 pe 7");
    await card.getByRole("button", { name: "Editează" }).click();
    // Scrisoare onto Fără hartă, then Liniște onto Fără hartă: Ploaie, Scrisoare, Liniște in a row
    await card.getByTestId("setlist-song-scrisoare").dragTo(card.getByTestId("setlist-song-fara-harta"));
    await card.getByTestId("setlist-song-liniste").dragTo(card.getByTestId("setlist-song-fara-harta"));
    const order = await card.locator("[data-testid^='setlist-song-']").evaluateAll(
      (items) => items.map((li) => li.getAttribute("data-testid")!.replace("setlist-song-", "")));
    expect(order.slice(3, 6)).toEqual(["ploaie", "scrisoare", "liniste"]);
    await expect(card.getByTestId("rule-warnings").locator("[data-rule='4']")).toBeVisible();
    const approve = card.getByRole("button", { name: "Aprobă cu modificări" });
    await expect(approve).toBeEnabled();
    await approve.click();
    await expect.poll(() => decisions.length).toBe(1);
    expect(decisions[0]).toMatchObject({ decision: "edit", edited_payload: { target_concert_id: IDS.brasov, setlist: order } });
  });

  test("reject needs a reason; Timișoara asks for the cost", async ({ page }) => {
    const { decisions } = await mockRadar(page, "tour_manager");
    await page.goto("/radar");
    const post = page.getByTestId("post-card");
    await expect(post.getByTestId("post-time")).toContainText("2 martie");
    await post.getByRole("button", { name: "Respinge" }).click();
    const confirm = post.getByRole("button", { name: "Confirmă respingerea" });
    await expect(confirm).toBeDisabled();
    await post.getByTestId(/reject-reason-/).fill("Prea devreme.");
    await confirm.click();
    await expect.poll(() => decisions.length).toBe(1);
    expect(decisions[0]).toEqual({ decision: "reject", comment: "Prea devreme." });
    await page.getByTestId("concert-row-ecou-timisoara").getByRole("button").click();
    await expect(page.getByTestId("cost-form")).toContainText("Adaugă costul total al concertului ca să vezi pragul");
  });
});
