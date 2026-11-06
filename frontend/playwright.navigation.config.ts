import {defineConfig} from '@playwright/test';

// No broker setup: real application, isolated preferences, intercepted APIs.
export default defineConfig({
  testDir: './e2e',
  testMatch: ['application-navigation.spec.ts'],
  outputDir: 'test-results/application-navigation',
  workers: 2,
  fullyParallel: true,
  timeout: 60_000,
  forbidOnly: !!process.env.CI,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:5286',
    screenshot: 'only-on-failure', trace: 'retain-on-failure',
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH} : {},
  },
  webServer: {
    command: 'npm exec vite -- preview --host 127.0.0.1 --port 5286 --strictPort',
    url: 'http://127.0.0.1:5286', reuseExistingServer: false,
  },
});
