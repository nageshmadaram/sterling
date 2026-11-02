import {defineConfig} from '@playwright/test';

// Real application and media documents, with all service traffic intercepted.
export default defineConfig({
  testDir: './e2e',
  testMatch: 'hallmark.spec.ts',
  outputDir: 'test-results/hallmark',
  fullyParallel: true,
  workers: 2,
  forbidOnly: !!process.env.CI,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:5192',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH} : {},
  },
  webServer: {
    command: process.env.HALLMARK_PREVIEW === '1'
      ? 'npm exec vite -- preview --host 127.0.0.1 --port 5192 --strictPort'
      : 'npm run dev -- --host 127.0.0.1 --port 5192 --strictPort',
    url: 'http://127.0.0.1:5192',
    reuseExistingServer: false,
  },
});
