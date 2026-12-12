import type { Page } from "@playwright/test";

// A `GET /api/me` answer (01 §10) with the demo tour; the specs mock the API so they run offline.
export const ME = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "tm@tourmind.demo",
  name: "Tour Manager",
  demo_mode: true,
  demo_role: null,
  tours: [
    { tour_id: "00000000-0000-4000-8000-0000000000e1", name: "Ecou", artist_name: "Artist X",
      role: "tour_manager", member_role: "tour_manager" },
    { tour_id: "00000000-0000-4000-8000-0000000000e2", name: "Alt turneu", artist_name: "Artist Y",
      role: "label", member_role: "label" },
  ],
};

export async function mockMe(page: Page, status = 200, body: unknown = ME) {
  // anything else under /api answers 503 here, so the smoke specs never reach for a backend
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, body: "" }));
  await page.route("**/api/me", (route) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }),
  );
}
