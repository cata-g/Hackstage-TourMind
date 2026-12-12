import { defineConfig, devices } from "@playwright/test";

// T00 §2: fan pages on a phone viewport (WebKit for Safari, and Chromium); the dashboard at 1440 × 900.
// Specs named *.mobile.spec.ts run on the phones, *.desktop.spec.ts on the laptop viewport.
const port = Number(process.env.E2E_PORT ?? 3100);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: `http://localhost:${port}`,
    locale: "ro-RO",
    timezoneId: "Europe/Bucharest",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "iphone-webkit", testMatch: /.*\.mobile\.spec\.ts/, use: { ...devices["iPhone 14"] } },
    { name: "android-chromium", testMatch: /.*\.mobile\.spec\.ts/, use: { ...devices["Pixel 7"] } },
    {
      name: "desktop-chromium",
      testMatch: /.*\.desktop\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
  // the API is not needed: the specs mock /api/* with page.route, so the smoke test runs offline
  webServer: {
    command: `npm run build && npx next start -p ${port}`,
    url: `http://localhost:${port}/api/health`,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
  },
});
