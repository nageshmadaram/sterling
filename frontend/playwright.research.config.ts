import {defineConfig} from "@playwright/test";

// Retained Chain/OI and Positioning fixture-browser regressions.
// Both use one isolated local Vite server and synthetic, read-only fixtures.
export default defineConfig({
  testDir: "./e2e",
  testMatch: ["**/options-research/*.spec.ts"],
  testIgnore: ["**/chain-positioning.spec.ts"],
  workers: 2,
  timeout: 30_000,
  reporter: [["list"], ["json", {outputFile: "test-results/research/results.json"}]],
  outputDir: "test-results/research",
  use: {baseURL: "http://127.0.0.1:5196", trace: "retain-on-failure", screenshot: "only-on-failure"},
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5196 --strictPort",
    url: "http://127.0.0.1:5196",
    reuseExistingServer: false,
  },
});
