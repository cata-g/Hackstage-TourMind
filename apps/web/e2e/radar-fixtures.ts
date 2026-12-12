import type { Page, Route } from "@playwright/test";
import { ME } from "./fixtures";

// Tour Radar answers on the demo data with TODAY_OVERRIDE=2027-02-28 (date-de-test/D01 §1.3, §3.4; D04 §1).
export const TOUR = ME.tours[0].tour_id;
const id = (n: number) => `00000000-0000-4000-8000-0000000000${String(n).padStart(2, "0")}`;
export const IDS = { demo: id(1), cluj: id(2), iasi: id(3), brasov: id(4), timisoara: id(5) };

const curve = "curbă de vânzare estimată";
const pace = (sold: number, capacity: number, days: number, expected: number, ratio: number, status: string, projected: number) => ({
  sold_to_date: sold, capacity, days_before: days, sold_pct: sold / capacity, expected_pct: expected, ratio, status,
  sold_out: false, label: null, projected, curve_label: curve,
});
const base = (key: keyof typeof IDS, code: string, date: string, city: string, venue: string, lat: number, lon: number,
  capacity: number, dataLabel = "demonstrativ") => ({
  id: IDS[key], code, date, stage_time_local: "21:00", city, venue_name: venue, lat, lon, capacity, data_label: dataLabel,
});

const ALERT = {
  level: "red",
  text: "La ritmul actual vinzi aproximativ 645 de bilete. Ca să nu pierzi bani îți trebuie 695. Mai sunt 20 de zile. "
    + "Estimare, nu consultanță financiară.",
  disclaimer: "Estimare, nu consultanță financiară.",
};

export const TOUR_RADAR_TM = {
  tour_id: TOUR, today: "2027-02-28", curve_label: curve,
  concerts: [
    { ...base("demo", "ecou-demo", "2026-12-12", "București", "sala concertului live", 44.43, 26.1, 500, "real"),
      played: true, reaction: null, radar_status: "played", radar_label: "jucat", pace: null },
    { ...base("cluj", "ecou-cluj", "2027-02-27", "Cluj-Napoca", "Hala Someș", 46.77, 23.59, 1200),
      played: true, reaction: { mean: 0.6164, moment: { song_ref: "ecou", title: "Ecou", mean: 0.88 }, n_songs: 14 },
      radar_status: "played", radar_label: "jucat", pace: null, ticket_price_ron: 120, fees_pct: 0.1, cost_total_ron: null },
    { ...base("iasi", "ecou-iasi", "2027-03-06", "Iași", "Sala Copou", 47.16, 27.59, 900), played: false, reaction: null,
      radar_status: "green", radar_label: null, pace: pace(702, 900, 6, 0.82, 0.951, "green", 856),
      ticket_price_ron: 120, fees_pct: 0.1, cost_total_ron: 62000, cost_source: "manual", net_price: 108, break_even: 575,
      break_even_alert: null, cost_missing_message: null },
    { ...base("brasov", "ecou-brasov", "2027-03-20", "Brașov", "Arena Tâmpa", 45.65, 25.61, 1000), played: false,
      reaction: null, radar_status: "red", radar_label: null, pace: pace(400, 1000, 20, 0.62, 0.645, "red", 645),
      ticket_price_ron: 120, fees_pct: 0.1, cost_total_ron: 75000, cost_source: "manual", net_price: 108, break_even: 695,
      break_even_alert: ALERT, cost_missing_message: null },
    { ...base("timisoara", "ecou-timisoara", "2027-03-27", "Timișoara", "Clubul Bega", 45.75, 21.23, 800), played: false,
      reaction: null, radar_status: "green", radar_label: null, pace: pace(392, 800, 27, 0.45, 1.089, "green", 800),
      ticket_price_ron: 120, fees_pct: 0.1, cost_total_ron: null, cost_source: null, net_price: 108, break_even: null,
      break_even_alert: null, cost_missing_message: "Adaugă costul total al concertului ca să vezi pragul" },
  ],
};

// what artist and label receive: the API strips every cost key (TR-09)
const COST_KEYS = new Set(["cost_total_ron", "cost_source", "fees_pct", "net_price", "break_even", "break_even_alert",
  "cost_missing_message", "rent_price_ron"]);
export function stripCosts<T>(value: T): T {
  if (Array.isArray(value)) return value.map(stripCosts) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).filter(([k]) => !COST_KEYS.has(k)).map(([k, v]) => [k, stripCosts(v)])) as T;
  }
  return value;
}

// D01 §1.2 standard setlist with the Cluj scores (D04 §1); `acasa` is the encore
const SONGS: [string, string, "slow" | "up", number][] = [
  ["inceput", "Început", "up", 0.52], ["drumul", "Drumul", "up", 0.61], ["neon", "Neon", "up", 0.74],
  ["ploaie", "Ploaie de vară", "slow", 0.38], ["fara-harta", "Fără hartă", "up", 0.57], ["scrisoare", "Scrisoare", "slow", 0.33],
  ["liniste", "Liniște", "slow", 0.29], ["foc", "Foc", "up", 0.81], ["ecou", "Ecou", "up", 0.88], ["oras", "Oraș de noapte", "up", 0.66],
  ["valuri", "Valuri", "up", 0.59], ["doi", "Doi", "up", 0.71], ["ultimul-tren", "Ultimul tren", "up", 0.64], ["acasa", "Acasă", "up", 0.9],
];
const PLANNED = SONGS.map(([ref]) => ref);
// the rule-based proposal for Brașov (T23 TC-TR-11): Liniște 7 ↔ Ecou 9
const PROPOSED = [...PLANNED];
[PROPOSED[6], PROPOSED[8]] = [PROPOSED[8], PROPOSED[6]];

const salesDays = ["2027-01-15", "2027-02-01", "2027-02-15", "2027-02-28"].map((date, i) => {
  const cumulative = [60, 160, 290, 400][i];
  return { date, sold: i ? cumulative - [60, 160, 290, 400][i - 1] : cumulative, cumulative,
    expected_cumulative: [150, 250, 400, 620][i] };
});

export const BRASOV_PANEL_TM = {
  today: "2027-02-28",
  concert: TOUR_RADAR_TM.concerts[3],
  sales_by_day: salesDays,
  zones: [],
  unzoned_sold: 0,
  sales_curve: [],
  curve_label: curve,
  setlist: SONGS.map(([ref, title, tempo, score], i) => ({ position: i + 1, ref, title, tempo, is_encore: ref === "acasa",
    score, n_concerts: 1 })),
  proposals: [
    { id: id(90), kind: "post", ref_id: null, status: "proposed", edited_payload: null, comment: null, proposed_by: "agent",
      decided_at: null, created_at: "2027-02-28T10:00:00Z", teaser: null,
      payload: { target_concert_id: IDS.brasov, source_concert_id: IDS.demo, teaser_render_id: null,
        caption: "Așa a sunat Bucureștiul la «Ecou». Brașov, pe 20 martie e rândul vostru. Bilete în bio.",
        hashtags: ["#ArtistX", "#Ecou", "#Brasov"], platforms: ["instagram_reels", "tiktok"],
        proposed_at: "2027-03-02T19:00:00+02:00", targeting_note: "Promovează în zona Brașov.", note: "fără teaser" } },
    { id: id(91), kind: "setlist", ref_id: null, status: "proposed", edited_payload: null, comment: null, proposed_by: "agent",
      decided_at: null, created_at: "2027-02-28T10:00:00Z",
      payload: { target_concert_id: IDS.brasov, data_basis: "1 concert (Cluj, date demonstrative)",
        previous_setlist: PLANNED, setlist: PROPOSED,
        changes: [
          { song: "ecou", from: 9, to: 7, reason: "Ecou (0,88) rupe blocul lent Scrisoare–Liniște, cel cu reacția cea mai slabă." },
          { song: "liniste", from: 7, to: 9, reason: "Liniște (0,29) a fost piesa cea mai slabă din blocul lent; rămâne în concert, între piese ritmate." },
        ] } },
  ],
};

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

/** Blocks every request that leaves the web origin (TC-TR-08: the map works offline) and mocks the API. */
export async function mockRadar(page: Page, role: "tour_manager" | "label") {
  const asLabel = role === "label";
  const me = { ...ME, tours: [{ ...ME.tours[0], role, member_role: role }] };
  const decisions: unknown[] = [];
  const external: string[] = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "localhost" && url.hostname !== "127.0.0.1") {
      external.push(url.href);
      return route.abort("internetdisconnected");
    }
    return route.fallback();
  });
  await page.route("**/api/events**", (route) => route.fulfill({ status: 200, contentType: "text/event-stream", body: ": connected\n\n" }));
  await page.route("**/api/me", (route) => json(route, me));
  await page.route(`**/api/tours/${TOUR}/radar`, (route) => json(route, asLabel ? stripCosts(TOUR_RADAR_TM) : TOUR_RADAR_TM));
  await page.route("**/api/concerts/*/radar", (route) => {
    const concertId = route.request().url().split("/api/concerts/")[1].split("/")[0];
    const concert = TOUR_RADAR_TM.concerts.find((c) => c.id === concertId)!;
    const panel = concertId === IDS.brasov ? BRASOV_PANEL_TM
      : { ...BRASOV_PANEL_TM, concert, proposals: [], sales_by_day: concert.played ? [] : salesDays };
    return json(route, asLabel ? stripCosts(panel) : panel);
  });
  await page.route("**/api/approvals/*/decision", (route) => {
    decisions.push(route.request().postDataJSON());
    return json(route, { approval: { id: "x", status: "edited", comment: null }, warnings: [], setlist: null, teaser: null });
  });
  return { decisions, external };
}
