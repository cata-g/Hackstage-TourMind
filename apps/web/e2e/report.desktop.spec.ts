import { expect, test } from "@playwright/test";
import { BAND_HALF_WIDTH, bandHalfWidth, meanBandHalfWidth, type TimelinePoint } from "../src/app/(dashboard)/report/chart";
import {
  CLUJ_GAPS, CLUJ_MEANS, CLUJ_TITLES, IDS, LIVE_OFFSETS, LIVE_SEGMENTS, clujTimeline, mockReport,
} from "./report-fixtures";

test.describe("Show Report (T20 §1–2)", () => {
  test("TC-SR-05 the Cluj curve: 14 continuous segments with the D04 gaps, 14 named song bands", async ({ page }) => {
    await mockReport(page);
    await page.goto("/report");
    await expect(page.getByTestId("demo-data-badge").first()).toBeVisible();
    await expect(page.getByTestId("report-summary")).toContainText("1.200 de bilete");
    const segments = page.getByTestId("curve-segment");
    await expect(segments).toHaveCount(14);
    const spans = await segments.evaluateAll((els) => els.map((e) => [Number(e.getAttribute("data-start")), Number(e.getAttribute("data-end"))]));
    // every gap of D04 §4 sits right after a segment (or before the first): the line breaks there, it never drops to zero
    const gapsAfterSegments = [0, ...spans.slice(0, -1).map(([, end]) => end + 10)];
    expect(gapsAfterSegments).toEqual(CLUJ_GAPS);
    expect(spans[spans.length - 1][1]).toBe(4770);
    const points = await segments.evaluateAll((els) => els.flatMap((e) => e.getAttribute("points")!.split(" ")));
    expect(points.length).toBe(382); // one point per window with a source, none for the 96 without
    const bands = page.getByTestId("song-band");
    await expect(bands).toHaveCount(14);
    expect(await bands.evaluateAll((els) => els.map((e) => e.getAttribute("data-title")))).toEqual(CLUJ_TITLES);
    await expect(bands.filter({ hasText: "Ultimul tren" })).toHaveCount(1);
  });

  test("TC-SR-06 the band widens as confidence drops, and is wider on Liniște than on Ecou", () => {
    expect(bandHalfWidth("high")).toBeLessThan(bandHalfWidth("medium")!);
    expect(bandHalfWidth("medium")).toBeLessThan(bandHalfWidth("low")!);
    expect(bandHalfWidth("none")).toBeNull();
    expect(Object.keys(BAND_HALF_WIDTH)).toEqual(["high", "medium", "low"]);
    const timeline = clujTimeline() as TimelinePoint[];
    const liniste = meanBandHalfWidth(timeline, 1995, 2240)!; // 3 participants: low confidence
    const ecou = meanBandHalfWidth(timeline, 2670, 2940)!;    // 33 participants
    expect(liniste).toBeGreaterThan(ecou);
  });

  test("TC-SR-07 14 bars in setlist order with the D04 values, the mean line at 0,62, no grey bar", async ({ page }) => {
    await mockReport(page);
    await page.goto("/report");
    const bars = page.locator("[data-testid^='song-bar-']");
    await expect(bars).toHaveCount(14);
    expect(await bars.evaluateAll((els) => els.map((e) => e.getAttribute("data-title")))).toEqual(CLUJ_TITLES);
    expect(await bars.evaluateAll((els) => els.map((e) => Number(e.getAttribute("data-value"))))).toEqual(CLUJ_MEANS);
    await expect(page.getByTestId("song-bar-9")).toContainText("0,88");
    await expect(page.getByTestId("mean-line")).toHaveAttribute("data-value", "0.62");
    await expect(page.getByTestId("mean-line")).toContainText("media serii 0,62");
    await expect(page.locator("[data-testid^='song-bar-'][data-insufficient='true']")).toHaveCount(0);
    await expect(page.getByTestId("top-songs")).toContainText("Acasă");
    await expect(page.getByTestId("weakest-consecutive")).toBeVisible();
    await expect(page.getByTestId("issues")).toContainText("15:40");
    await expect(page.getByTestId("moment-of-night")).toContainText("Refrenul piesei «Ecou», minutul 45");
  });

  test("TC-SR-08 click on the minute-45 peak as tour manager: demonstrative data have no clips, no errors", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    await mockReport(page);
    await page.goto("/report");
    const peak = page.getByTestId("peak-1");
    await expect(peak).toHaveAttribute("data-t", "2710");
    await expect(peak).toContainText("Ecou · min 45");
    await peak.click();
    await expect(page.getByTestId("moment-modal")).toBeVisible();
    await expect(page.getByTestId("moment-message")).toHaveText("Datele demonstrative nu au clipuri");
    await expect(page.getByTestId("moment-clip")).toHaveCount(0);
    expect(errors).toEqual([]);
  });

  test("TC-SR-10 the live curve breaks exactly where there are no clips with sound; live-2 is grey", async ({ page }) => {
    await mockReport(page);
    await page.goto("/report");
    await page.getByTestId("concert-select").selectOption(IDS.live);
    const segments = page.getByTestId("curve-segment");
    await expect(segments).toHaveCount(2);
    expect(await segments.evaluateAll((els) => els.map((e) => [Number(e.getAttribute("data-start")), Number(e.getAttribute("data-end"))])))
      .toEqual(LIVE_SEGMENTS);
    const live2 = page.getByTestId("song-bar-2");
    await expect(live2).toHaveAttribute("data-insufficient", "true");
    await expect(live2).toContainText("date insuficiente");
    await expect(page.getByTestId("song-bar-1")).toHaveAttribute("data-insufficient", "false");
    await expect(page.getByTestId("demo-data-badge")).toHaveCount(0);
    await expect(page.getByTestId("not-enough")).toBeVisible();
  });

  test("TC-SR-11 click on the highest live peak: every clip starts within 1 s of the peak", async ({ page }) => {
    await mockReport(page);
    await page.goto("/report");
    await page.getByTestId("concert-select").selectOption(IDS.live);
    await page.getByTestId("peak-1").click();
    const clips = page.getByTestId("moment-clip");
    await expect(clips).toHaveCount(2);
    const peakT = Number(await page.getByTestId("peak-1").getAttribute("data-t"));
    for (const clip of await clips.all()) {
      const mediaId = (await clip.getAttribute("data-media-id"))!;
      const start = Number((await clip.locator("video").getAttribute("src"))!.split("#t=")[1]);
      expect(Math.abs(LIVE_OFFSETS[mediaId] + start - peakT)).toBeLessThanOrEqual(1);
      expect(Number(await clip.getAttribute("data-start-s"))).toBeCloseTo(start, 1);
    }
  });

  test("TC-SR-14 „Generează raportul” is inactive while the concert is today, active once it is over", async ({ page }) => {
    const state = await mockReport(page, "tour_manager", { liveStatus: "today" });
    await page.goto("/report");
    await page.getByTestId("concert-select").selectOption(IDS.live);
    const button = page.getByTestId("generate-report");
    await expect(button).toBeDisabled();
    await expect(page.getByTestId("generate-hint")).toContainText("Concertul s-a încheiat");
    state.liveStatus = "done"; // the tour manager pressed „Concertul s-a încheiat” in Tour Memory
    await page.reload();
    await page.getByTestId("concert-select").selectOption(IDS.live);
    await expect(button).toBeEnabled();
    await expect(page.getByTestId("generate-hint")).toHaveCount(0);
    await button.click();
    await expect.poll(() => state.posts).toEqual([IDS.live]);
  });

  test("the label sees the peaks but opens no clips, and gets no generate button", async ({ page }) => {
    const state = await mockReport(page, "label");
    await page.goto("/report");
    await expect(page.getByTestId("peak-1")).toBeVisible();
    await expect(page.getByTestId("peak-1")).not.toHaveAttribute("role", "button");
    await page.getByTestId("peak-1").click();
    await expect(page.getByTestId("moment-modal")).toHaveCount(0);
    await expect(page.getByTestId("generate-report")).toHaveCount(0);
    expect(state.moments).toEqual([]); // not even the moment-of-the-night clip is asked for
  });
});
