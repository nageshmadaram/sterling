import {defineConfig,devices} from '@playwright/test';

/**
 * Offline, self-hosted Sterling V3 browser acceptance.
 * Each spec intercepts the immutable production build and mocks every auth,
 * media and broker API. Do not launch Vite or reuse a live development server.
 */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: true,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  timeout: 60_000,
  use: {
    baseURL: 'http://stellar.test',
    actionTimeout: 10_000,
    navigationTimeout: 20_000,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'off',
  },
  projects: [
    {name: 'chromium',use: {...devices['Desktop Chrome']}},
    {name: 'webkit',use: {...devices['Desktop Safari']}},
  ],
  // Deliberately no webServer, globalSetup, .auth storageState or real port.
});
