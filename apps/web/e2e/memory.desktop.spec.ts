import { expect, test, type Page, type Route } from "@playwright/test";
import { ME } from "./fixtures";

// Tour Memory processing panel (10 §14, T10 TC-TMI-25): the API is mocked with the numbers of a concert built by hand
// in tests/api/test_tc_tmi_25_ingest_panel.py (7 files, 6 fans, 3 of 6 clips synced by sound, 38 s covered on live-1).
const TOUR = ME.tours[0].tour_id;
const LIVE = "00000000-0000-4000-8000-0000000000a1";
const CLUJ = "00000000-0000-4000-8000-0000000000a2";
const S1 = "00000000-0000-4000-8000-0000000000b1";
const S2 = "00000000-0000-4000-8000-0000000000b2";

const CONCERTS = { concerts: [
  { id: LIVE, code: "ecou-demo", city: "București", date: "2026-12-12", data_label: "real", played: true },
  { id: CLUJ, code: "ecou-cluj", city: "Cluj-Napoca", date: "2027-02-27", data_label: "demonstrativ", played: true },
] };

const PANEL_LIVE = {
  concert_id: LIVE, data_label: "real", status: "today", uploads_open: true,
  figures: { participants: 6, files: 7, clips: 6, clips_placed: 4, clips_synced: 3, synced_pct: 50.0, photos: 1,
    photos_placed: 1, errors_total: 2, errors: { sync_low_confidence: 1, corrupt_file: 1 },
    by_status: { placed: 5, unplaced: 1, failed: 1 } },
  coverage: [
    { song_id: S1, ref: "live-1", title: "Live 1", position: 1, start_t: 0, end_t: 70, duration_s: 70, participants: 5, covered_s: 38 },
    { song_id: S2, ref: "live-2", title: "Live 2", position: 2, start_t: 130, end_t: 190, duration_s: 60, participants: 0, covered_s: 0 },
  ],
};

const PANEL_CLUJ = {
  concert_id: CLUJ, data_label: "demonstrativ", status: "done", uploads_open: false,
  figures: { participants: 186, files: null, clips: 412, clips_placed: 389, clips_synced: 389, synced_pct: 94.4,
    photos: 960, photos_placed: null, errors_total: 0, errors: {}, by_status: {} },
  coverage: [],
};

const item = (n: number, over: Record<string, unknown> = {}) => ({
  id: `00000000-0000-4000-8000-00000000c0${n}`, type: "video", source: "fan", status: "placed", error: null,
  song_id: S1, song_title: "Live 1", concert_offset_s: n * 10, sync_confidence: 0.9, duration_s: 20, hidden: false,
  consent_promo: true, preview_url: null, ...over,
});

const MEDIA = [
  item(1, { preview_url: "/api/health" }), item(2, { consent_promo: false }),
  item(3, { type: "photo", status: "placed", sync_confidence: 0.7 }),
  item(4, { status: "unplaced", error: "sync_low_confidence", song_id: null, song_title: null, concert_offset_s: null, sync_confidence: null }),
  item(5, { status: "failed", error: "corrupt_file", song_id: null, song_title: null, concert_offset_s: null, sync_confidence: null }),
  item(6, { source: "pro" }), item(7),
];

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

async function mockMemory(page: Page, role: "tour_manager" | "artist" = "tour_manager",
                          opts: { recompute?: { status: number; body: unknown } } = {}) {
  const calls = { ingest: 0, media: [] as string[], patch: [] as unknown[], post: [] as string[], put: [] as unknown[],
    concert: [] as unknown[] };
  const me = { ...ME, tours: [{ ...ME.tours[0], role, member_role: role }] };
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, body: "" }));
  await page.route("**/api/me", (route) => json(route, me));
  await page.route("**/api/events*", (route) =>
    route.fulfill({ status: 200, contentType: "text/event-stream", body: ": connected\n\n" }));
  await page.route(`**/api/tours/${TOUR}/radar`, (route) => json(route, CONCERTS));
  await page.route("**/api/concerts/*/ingest", (route) => {
    calls.ingest += 1;
    json(route, route.request().url().includes(CLUJ) ? PANEL_CLUJ : PANEL_LIVE);
  });
  await page.route("**/api/concerts/*/media*", (route) => {
    const url = new URL(route.request().url());
    calls.media.push(url.search);
    const wanted = url.searchParams.get("status");
    const rows = (role === "artist" ? MEDIA.filter((m) => m.consent_promo) : MEDIA).filter((m) => !wanted || m.status === wanted);
    json(route, { concert_id: LIVE, count: rows.length, media: rows });
  });
  await page.route("**/api/media/*", (route) => {
    const body = route.request().postDataJSON();
    calls.patch.push(body);
    json(route, { id: route.request().url().split("/").pop(), hidden: body.hidden });
  });
  await page.route("**/api/concerts/*/recompute-reactions", (route) => {
    calls.post.push(route.request().url());
    const r = opts.recompute ?? { status: 202, body: { job_id: "j1" } };
    json(route, r.body, r.status);
  });
  await page.route(`**/api/concerts/${LIVE}`, (route) => {
    const body = route.request().postDataJSON();
    calls.concert.push(body);
    json(route, { concert_id: LIVE, uploads_open: body.uploads_open ?? PANEL_LIVE.uploads_open, status: body.status ?? PANEL_LIVE.status });
  });
  await page.route("**/api/concerts/*/performed", (route) => {
    calls.put.push(route.request().postDataJSON());
    json(route, { performed: [], recompute_job_id: "j2" });
  });
  return calls;
}

test.describe("Tour Memory · panoul de procesare (T10 §5)", () => {
  test("TC-TMI-25 the figures, the per-song coverage and the media table match the database numbers", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    await expect(page.getByTestId("fig-participants")).toHaveText("6");
    await expect(page.getByTestId("fig-files")).toHaveText("7");
    await expect(page.getByTestId("fig-synced")).toHaveText("50%");
    await expect(page.getByTestId("fig-photos")).toHaveText("1");
    await expect(page.getByTestId("fig-errors")).toHaveText("2");
    await expect(page.getByTestId("fig-errors")).toContainText("2"); // the breakdown sits next to the number
    await expect(page.getByText("1 × piesă nerecunoscută")).toBeVisible();
    await expect(page.getByText("1 × fișier deteriorat")).toBeVisible();

    const coverage = page.getByTestId("coverage");
    await expect(coverage).toContainText("1. Live 1");
    await expect(coverage).toContainText("5 participanți · 0:38 din 1:10");
    await expect(coverage).toContainText("0 participanți · 0:00 din 1:00"); // nobody filmed live-2
    await expect(page.getByTestId("media-row")).toHaveCount(7);
    expect(calls.ingest).toBeGreaterThan(0);
  });

  test("the media filters call the API with the chosen status and the table follows", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    await expect(page.getByTestId("media-row")).toHaveCount(7);
    await page.getByLabel("Filtru după stare").selectOption("failed");
    await expect(page.getByTestId("media-row")).toHaveCount(1);
    await expect(page.getByTestId("media-row")).toContainText("fișier deteriorat");
    expect(calls.media.some((q) => q.includes("status=failed"))).toBe(true);
    await page.getByLabel("Filtru după stare").selectOption("unplaced");
    await page.getByLabel("Filtru după stare").selectOption("duplicate");
    await expect(page.getByTestId("media-empty")).toBeVisible();
  });

  test("TC-TMI-26 'Ascunde' sends the PATCH, dims the row and can be undone", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    const first = page.getByTestId("media-row").first();
    await first.getByRole("button", { name: "Ascunde" }).click();
    await expect(first).toHaveAttribute("data-hidden", "true");
    await expect(first.getByRole("button", { name: "Arată" })).toBeVisible();
    await expect(page.getByTestId("notice")).toContainText("rămâne în statistica de reacție");
    expect(calls.patch).toEqual([{ hidden: true }]);
    await first.getByRole("button", { name: "Arată" }).click();
    await expect(first).toHaveAttribute("data-hidden", "false");
    expect(calls.patch).toEqual([{ hidden: true }, { hidden: false }]);
  });

  test("'Recalculează reacția' starts the job on a real concert and is disabled on a demonstrative one", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    await page.getByRole("button", { name: "Recalculează reacția" }).click();
    await expect(page.getByTestId("notice")).toContainText("Recalcularea reacției a pornit");
    expect(calls.post).toHaveLength(1);

    await page.getByLabel("Concert").selectOption(CLUJ);
    await expect(page.getByTestId("fig-participants")).toHaveText("186");
    await expect(page.getByTestId("demo-data-badge").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Recalculează reacția" })).toBeDisabled();
    await expect(page.getByTestId("fig-files")).toHaveText("–"); // no real files: the figures are the seeded ones
    await expect(page.getByTestId("fig-synced")).toHaveText("94,4%");
  });

  test("'Încărcare deschisă' and 'Concertul s-a încheiat' patch the concert (10 §13); disabled on a demo concert", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    const uploads = page.getByTestId("uploads-open");
    await expect(uploads).toBeChecked();
    await uploads.click(); // controlled: it follows the PATCH answer
    await expect(uploads).not.toBeChecked();
    page.once("dialog", (d) => d.accept());
    await page.getByTestId("end-concert").click();
    await expect(page.getByTestId("concert-over")).toHaveText("Concert încheiat");
    await expect(page.getByTestId("notice")).toContainText("Show Report");
    expect(calls.concert).toEqual([{ uploads_open: false }, { status: "done" }]);
    await page.getByRole("combobox", { name: "Concert" }).selectOption(CLUJ);
    await expect(page.getByTestId("concert-over")).toBeVisible(); // Cluj is over already
    await expect(page.getByTestId("uploads-open")).toBeDisabled();
  });

  test("a 409 from the API is shown as the reason, not swallowed", async ({ page }) => {
    await mockMemory(page, "tour_manager", { recompute: { status: 409, body: { detail: "reacțiile concertelor demonstrative vin din seed și nu se recalculează" } } });
    await page.goto("/memory");
    await page.getByRole("button", { name: "Recalculează reacția" }).click();
    await expect(page.getByTestId("notice")).toContainText("nu se recalculează");
    await expect(page.getByTestId("notice")).toHaveAttribute("data-kind", "error");
  });

  test("the song starts form sends the typed values for every performed song", async ({ page }) => {
    const calls = await mockMemory(page);
    await page.goto("/memory");
    const input = page.getByLabel("Început Live 2 (secunde)");
    await expect(input).toHaveValue("130");
    await input.fill("128.5");
    await page.getByRole("button", { name: "Salvează începuturile" }).click();
    await expect(page.getByTestId("notice")).toContainText("Începuturile au fost salvate");
    expect(calls.put).toEqual([{ songs: [
      { position: 1, song_id: S1, start_t: 0 }, { position: 2, song_id: S2, start_t: 128.5 }] }]);
    await input.fill("");
    await expect(page.getByRole("button", { name: "Salvează începuturile" })).toBeDisabled();
  });

  test("TC-ROL-07 the artist gets the media list only: no figures, no hide switch, no recompute", async ({ page }) => {
    const calls = await mockMemory(page, "artist");
    await page.goto("/memory");
    await expect(page.getByTestId("media-row")).toHaveCount(6); // the one without promo consent is not even sent
    await expect(page.getByRole("button", { name: "Ascunde" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Recalculează reacția" })).toHaveCount(0);
    await expect(page.getByTestId("fig-participants")).toHaveCount(0);
    expect(calls.ingest).toBe(0); // the artist never calls the tour manager's panel
  });

  test("other roles get an explanation instead of an empty screen", async ({ page }) => {
    await mockMemory(page);
    await page.route("**/api/me", (route) => json(route, { ...ME, tours: [{ ...ME.tours[0], role: "crew", member_role: "crew" }] }));
    await page.goto("/memory");
    await expect(page.getByTestId("empty-state")).toContainText("tour manager și artist");
  });

  test("an API failure shows an error with a retry button", async ({ page }) => {
    await mockMemory(page);
    await page.route(`**/api/tours/${TOUR}/radar`, (route) => route.fulfill({ status: 500, body: "" }));
    await page.goto("/memory");
    await expect(page.getByTestId("error-state")).toBeVisible();
    await expect(page.getByRole("button", { name: "Încearcă din nou" })).toBeVisible();
  });
});
