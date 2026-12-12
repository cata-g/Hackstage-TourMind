import type { Page, Route } from "@playwright/test";
import { ME } from "./fixtures";

// Show Report answers (20 §8, #32) on the demo data: Cluj from date-de-test/D04 (the curve generated as in D04 §3,
// the same generator as tests/support/report_data.py) and a small live concert `ecou-demo` built by hand below.
export const TOUR = ME.tours[0].tour_id;
const id = (n: number) => `00000000-0000-4000-8000-0000000000${String(n).padStart(2, "0")}`;
export const IDS = { live: id(1), cluj: id(2) };

// D04 §1: ref, title, start_t, end_t, mean, peak, t_peak, n_users, n_clips
const CLUJ: [string, string, number, number, number, number, number, number, number][] = [
  ["inceput", "Început", 15, 265, 0.52, 0.66, 140, 14, 18], ["drumul", "Drumul", 340, 565, 0.61, 0.74, 450, 16, 21],
  ["neon", "Neon", 650, 860, 0.74, 0.85, 740, 22, 29], ["ploaie", "Ploaie de vară", 970, 1230, 0.38, 0.52, 1130, 8, 10],
  ["fara-harta", "Fără hartă", 1300, 1535, 0.57, 0.7, 1410, 15, 19], ["scrisoare", "Scrisoare", 1655, 1935, 0.33, 0.45, 1820, 6, 7],
  ["liniste", "Liniște", 1995, 2240, 0.29, 0.41, 2150, 3, 4], ["foc", "Foc", 2335, 2535, 0.81, 0.92, 2430, 27, 38],
  ["ecou", "Ecou", 2670, 2940, 0.88, 0.96, 2710, 33, 46], ["oras", "Oraș de noapte", 3030, 3260, 0.66, 0.79, 3140, 19, 25],
  ["valuri", "Valuri", 3340, 3580, 0.59, 0.72, 3460, 14, 18], ["doi", "Doi", 3680, 3895, 0.71, 0.83, 3790, 21, 28],
  ["ultimul-tren", "Ultimul tren", 3980, 4235, 0.64, 0.77, 4120, 17, 22], ["acasa", "Acasă", 4475, 4775, 0.9, 0.95, 4680, 30, 41],
];
export const CLUJ_TITLES = CLUJ.map((s) => s[1]);
export const CLUJ_MEANS = CLUJ.map((s) => s[4]);
// D04 §4: the curve's 14 gaps start at these t
export const CLUJ_GAPS = [0, 300, 600, 890, 1260, 1570, 1970, 2270, 2570, 2970, 3290, 3610, 3930, 4270];

const confidence = (n: number) => (n >= 5 ? "high" : n >= 3 ? "medium" : n >= 1 ? "low" : "none");
const songId = (ref: string) => `song-${ref}`;
const roundHalfUp = (x: number) => Math.floor(x + 0.5 + 1e-9);

/** D04 §3: t = 0, 10, …, 4770. */
export function clujTimeline() {
  const rows = new Map<number, { t: number; song_id: string | null; reaction: number | null; n_sources: number; confidence: string }>();
  for (const [ref, , start, end, mean, peak, tPeak, users] of CLUJ) {
    const windows: number[] = [];
    for (let t = 0; t < 4775; t += 10) if (t >= start && t < end) windows.push(t);
    const n = (t: number) => Math.max(1, roundHalfUp(users * (Math.abs(t - tPeak) <= 20 ? 0.6 : 0.35)));
    const f = (t: number) => Math.max(0, 1 - Math.abs(t - tPeak) / 40);
    const k = windows.reduce((a, t) => a + n(t) * f(t), 0) / windows.reduce((a, t) => a + n(t), 0);
    const b = (mean - peak * k) / (1 - k);
    for (const t of windows) {
      rows.set(t, { t, song_id: songId(ref), reaction: Math.round((b + (peak - b) * f(t)) * 1000) / 1000, n_sources: n(t), confidence: confidence(n(t)) });
    }
  }
  for (let t = 0; t < 4775; t += 10) {
    if (rows.has(t)) continue;
    const applause = CLUJ.some(([, , , end]) => t - end >= 0 && t - end < 30);
    rows.set(t, { t, song_id: null, reaction: applause ? 0.3 : null, n_sources: applause ? 1 : 0, confidence: applause ? "low" : "none" });
  }
  return [...rows.values()].sort((a, b) => a.t - b.t);
}

const ISSUES = [
  { time: "15:40", severity: "major", text: "Al treilea circuit de 32 A adus de sală abia la 15:40" },
  { time: "16:42", severity: "minor", text: "Monitorul 3 a pocnit la soundcheck, schimbat" },
];

export const CLUJ_REPORT = {
  concert: { id: IDS.cluj, city: "Cluj-Napoca", venue: "Hala Someș", date: "2027-02-27", data_label: "demonstrativ" },
  kpis: { tickets_sold: 1200, capacity: 1200, participants: 186, participants_pct: 15.5, clips: 412, photos: 960,
    synced_pct: 94.4, coverage_pct: 79.9, mean_reaction: 0.62 },
  songs: CLUJ.map(([, title, start, end, mean, peak, tPeak, users, clips], i) => ({
    position: i + 1, title, start_t: start, end_t: end, mean, peak, t_peak: tPeak, n_clips: clips, n_users: users, insufficient: false })),
  peaks: [{ song: "Ecou", t: 2710, reaction: 0.96, n_sources: 20 }, { song: "Acasă", t: 4680, reaction: 0.95, n_sources: 18 },
    { song: "Foc", t: 2430, reaction: 0.92, n_sources: 16 }],
  moment_of_night: { song: "Ecou", section: "chorus", t: 2710, reaction: 0.96 },
  top: ["Acasă", "Ecou", "Foc"], weakest: ["Liniște", "Scrisoare"], weakest_consecutive: true,
  issues: ISSUES,
};
export const CLUJ_SUMMARY = "Hala Someș, Cluj-Napoca: 1.200 de bilete vândute din 1.200 de locuri. Momentul serii: refrenul piesei «Ecou», cu reacția 0,96.";

// The live concert: live-1 (0–70 s) filmed by 6 fans, live-2 (130–190 s) by 2 (insufficient). Windows with sound:
// 0–60 on live-1 and 130–150 on live-2; nothing in between and after: the curve breaks there.
const LIVE_WINDOWS: [number, string | null, number | null, number][] = [
  [0, "live-1", 0.55, 4], [10, "live-1", 0.62, 5], [20, "live-1", 0.7, 6], [30, "live-1", 0.78, 6], [40, "live-1", 0.84, 6],
  [50, "live-1", 0.74, 5], [60, "live-1", 0.6, 3], [70, null, null, 0], [80, null, null, 0], [90, null, null, 0],
  [100, null, null, 0], [110, null, null, 0], [120, null, null, 0], [130, "live-2", 0.5, 2], [140, "live-2", 0.56, 2],
  [150, "live-2", 0.52, 1], [160, "live-2", null, 0], [170, "live-2", null, 0], [180, "live-2", null, 0],
];
export const LIVE_TIMELINE = LIVE_WINDOWS.map(([t, ref, reaction, n]) => ({
  t, song_id: ref && songId(ref), reaction, n_sources: n, confidence: confidence(n) }));
export const LIVE_SEGMENTS = [[0, 60], [130, 150]];
export const LIVE_REPORT = {
  concert: { id: IDS.live, city: "București", venue: "sala concertului live", date: "2026-12-12", data_label: "real" },
  kpis: { tickets_sold: null, capacity: 500, participants: 8, participants_pct: null, clips: 9, photos: 2, synced_pct: 88.9,
    coverage_pct: 52.6, mean_reaction: 0.69 },
  songs: [
    { position: 1, title: "live-1", start_t: 0, end_t: 70, mean: 0.69, peak: 0.84, t_peak: 40, n_clips: 7, n_users: 6, insufficient: false },
    { position: 2, title: "live-2", start_t: 130, end_t: 190, mean: 0.53, peak: 0.56, t_peak: 140, n_clips: 2, n_users: 2, insufficient: true },
  ],
  peaks: [{ song: "live-1", t: 40, reaction: 0.84, n_sources: 6 }],
  moment_of_night: { song: "live-1", section: "chorus", t: 40, reaction: 0.84 },
  top: [], weakest: [], weakest_consecutive: false, issues: [],
};
// the clips playing at t = 40: offsets 28 and 34.5, so they start 12 s and 5.5 s in
export const LIVE_CLIPS = [
  { media_id: id(71), source: "fan", start_s: 12, duration_s: 30, sync_confidence: 0.92, url: "/api/health?clip=1" },
  { media_id: id(72), source: "fan", start_s: 5.5, duration_s: 20, sync_confidence: 0.81, url: "/api/health?clip=2" },
];
export const LIVE_OFFSETS: Record<string, number> = { [id(71)]: 28, [id(72)]: 34.5 };

const CONCERTS = { concerts: [
  { id: IDS.live, code: "ecou-demo", city: "București", date: "2026-12-12", data_label: "real", played: true },
  { id: IDS.cluj, code: "ecou-cluj", city: "Cluj-Napoca", date: "2027-02-27", data_label: "demonstrativ", played: true },
] };

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

type Role = "tour_manager" | "artist" | "label";

export async function mockReport(page: Page, role: Role = "tour_manager", opts: { liveStatus?: "today" | "done" } = {}) {
  const state = { liveStatus: opts.liveStatus ?? "done", posts: [] as string[], moments: [] as string[] };
  const me = { ...ME, tours: [{ ...ME.tours[0], role, member_role: role }] };
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, body: "" }));
  await page.route("**/api/me", (route) => json(route, me));
  await page.route("**/api/events*", (route) =>
    route.fulfill({ status: 200, contentType: "text/event-stream", body: ": connected\n\n" }));
  await page.route("**/api/health*", (route) => route.fulfill({ status: 200, contentType: "video/mp4", body: "" }));
  await page.route(`**/api/tours/${TOUR}/radar`, (route) => json(route, CONCERTS));
  await page.route(`**/api/concerts/*/report`, (route) => {
    const concert = route.request().url().includes(IDS.cluj) ? IDS.cluj : IDS.live;
    if (route.request().method() === "POST") {
      state.posts.push(concert);
      return json(route, { job_id: id(90), concert_id: concert }, 202);
    }
    const cluj = concert === IDS.cluj;
    const status = cluj ? "done" : state.liveStatus;
    return json(route, {
      concert_id: concert, status, data_label: cluj ? "demonstrativ" : "real", can_generate: role === "tour_manager" && status === "done",
      report: { id: id(cluj ? 81 : 82), created_at: "2027-02-28T09:00:00+02:00", model: "template",
        summary_text: cluj ? CLUJ_SUMMARY : "București: 9 clipuri.", data: cluj ? CLUJ_REPORT : LIVE_REPORT },
      timeline: cluj ? clujTimeline() : LIVE_TIMELINE,
    });
  });
  await page.route(`**/api/concerts/*/moments*`, (route) => {
    state.moments.push(route.request().url());
    if (role === "label") return json(route, { detail: "rolul tău nu are acces la această acțiune" }, 403);
    const cluj = route.request().url().includes(IDS.cluj);
    const t = Number(new URL(route.request().url()).searchParams.get("t"));
    return json(route, cluj
      ? { concert_id: IDS.cluj, t, data_label: "demonstrativ", clips: [], message: "Datele demonstrative nu au clipuri" }
      : { concert_id: IDS.live, t, data_label: "real", clips: LIVE_CLIPS, message: null });
  });
  return state;
}
