import type { Page, Route } from "@playwright/test";
import { ME } from "./fixtures";
import CLUJ_AUDIT from "./rider-cluj.json";

// Rider Auditor answers (21 §7, #35–#37). The Cluj audit is made by the real Python code
// (testdata/scripts/gen_e2e_rider_audit.py → rider-cluj.json); the rider and the routes around it are mocked here.
export const TOUR = ME.tours[0].tour_id;
const id = (n: number) => `00000000-0000-4000-8000-0000000002${String(n).padStart(2, "0")}`;
export const IDS = { cluj: id(1), iasi: id(2), rider: id(10), audit: id(20), email: id(30) };
export const CLUJ = CLUJ_AUDIT;

type Role = "tour_manager" | "artist" | "crew" | "label";

const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

const CONCERTS = { concerts: [
  { id: IDS.cluj, code: "ecou-cluj", city: "Cluj-Napoca", date: "2027-02-27", data_label: "demonstrativ", played: true },
  { id: IDS.iasi, code: "ecou-iasi", city: "Iași", date: "2027-03-06", data_label: "demonstrativ", played: false },
] };

const RIDER = {
  id: IDS.rider, tour_id: TOUR, version: 1, status: "done", error: null,
  message: "Am extras canalele 1–16 din tabelul de pe pagina 3",
  extraction: { ok: true, message: "Am extras canalele 1–16 din tabelul de pe pagina 3", source: "rules", table_page: 3,
    channels: { expected: Array.from({ length: 16 }, (_, i) => i + 1), missing: [], duplicated: [], unknown: [] } },
  created_at: "2027-02-10T09:00:00+02:00",
  document: { title: "rider_artistx_2027.pdf", url: null },
  items: CLUJ_AUDIT.checks.map((c) => ({
    id: c.rider_item_id, category: c.category, item: c.label, item_normalized: c.item_normalized, qty: c.qty, channel: null,
    spec: null, brought_by_band: c.brought_by_band, notes: null, source_page: c.source_page, checked: true,
  })),
};

export async function mockRider(page: Page, role: Role = "tour_manager", opts: { audited?: boolean } = {}) {
  const state = { audited: opts.audited ?? true, posts: 0, patches: [] as Record<string, unknown>[], body: CLUJ_AUDIT.email.body };
  const me = { ...ME, tours: [{ ...ME.tours[0], role, member_role: role }] };
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, body: "" }));
  await page.route("**/api/me", (route) => json(route, me));
  await page.route("**/api/events*", (route) =>
    route.fulfill({ status: 200, contentType: "text/event-stream", body: ": connected\n\n" }));
  await page.route("**/api/health*", (route) => route.fulfill({ status: 200, body: "" }));
  await page.route(`**/api/tours/${TOUR}/radar`, (route) => json(route, CONCERTS));
  await page.route(`**/api/tours/${TOUR}/riders`, (route) => json(route, { tour_id: TOUR, riders: [
    { id: IDS.rider, version: 1, status: "done", error: null, created_at: RIDER.created_at, title: RIDER.document.title, requirements: 24 },
  ] }));
  await page.route(`**/api/riders/${IDS.rider}`, (route) => json(route, RIDER));
  await page.route(`**/api/concerts/*/rider-audits`, (route) => {
    const cluj = route.request().url().includes(IDS.cluj);
    if (route.request().method() === "POST") {
      if (role !== "tour_manager") return json(route, { detail: "rolul tău nu are acces la această acțiune" }, 403);
      state.posts += 1;
      state.audited = true;
      return json(route, { job_id: 1, rider_id: IDS.rider, concert_id: IDS.cluj, venue_id: id(40) }, 202);
    }
    const audits = cluj && state.audited ? [{ id: IDS.audit, status: "done", counts: CLUJ_AUDIT.counts, error: null,
      created_at: CLUJ_AUDIT.created_at, rider_version: 1, venue: CLUJ_AUDIT.venue }] : [];
    return json(route, { concert_id: cluj ? IDS.cluj : IDS.iasi, audits });
  });
  await page.route(`**/api/rider-audits/${IDS.audit}`, (route) => json(route, {
    ...CLUJ_AUDIT, id: IDS.audit, rider: { id: IDS.rider, version: 1 },
    concert: { id: IDS.cluj, code: "ecou-cluj", date: "2027-02-27" }, venue: { id: id(40), ...CLUJ_AUDIT.venue },
    can_edit: role === "tour_manager", email: { id: IDS.email, ...CLUJ_AUDIT.email, body: state.body },
  }));
  await page.route(`**/api/rider-emails/${IDS.email}`, (route) => {
    if (role !== "tour_manager") return json(route, { detail: "rolul tău nu are acces la această acțiune" }, 403);
    const change = route.request().postDataJSON() as { body?: string; status?: string };
    state.patches.push(change);
    if (change.body) state.body = change.body;
    return json(route, { id: IDS.email, ...CLUJ_AUDIT.email, body: state.body, status: change.status ?? "draft" });
  });
  return state;
}
