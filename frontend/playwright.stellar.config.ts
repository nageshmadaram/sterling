import {defineConfig} from '@playwright/test';

// Isolated static preview + intercepted API fixtures. Never runs broker setup.
export default defineConfig({
  testDir: './e2e',
  testMatch: ['theme-contrast.spec.ts', 'stellar-account.spec.ts', 'dashboard-data.spec.ts'],
  grep: process.env.STELLAR_AUDIT_ALL === '1' ? undefined : /theme stellar|Stellar account|Dashboard data/,
  outputDir: 'test-results/stellar',
  workers: 1,
  timeout: 60_000,
  retries: 0,
  // Baselines are captured as evidence; no unreviewed PNG is an acceptance oracle.
  ignoreSnapshots: true,
  reporter: [['list'], ['html', {outputFolder: 'playwright-report/stellar', open: 'never'}]],
  use: {
    baseURL: process.env.STELLAR_BASE_URL || 'http://127.0.0.1:5193',
    browserName: 'chromium',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH} : {},
  },
  webServer: process.env.STELLAR_BASE_URL ? undefined : {
    command: 'npm exec vite -- preview --host 127.0.0.1 --port 5193 --strictPort',
    url: 'http://127.0.0.1:5193',
    reuseExistingServer: false,
  },
});
