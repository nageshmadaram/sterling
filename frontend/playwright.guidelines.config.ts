import { defineConfig } from '@playwright/test';

// Independent of broker setup: render the real application with intercepted APIs.
export default defineConfig({
  testDir: './e2e',
  testMatch: ['web-interface-guidelines.spec.ts','dimensional-drawing.spec.ts','mobile-footer-nav.spec.ts','kite-footer-sheets.spec.ts'],
  outputDir: 'test-results/guidelines',
  fullyParallel: true,
  workers: 2,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { outputFolder: 'playwright-report/guidelines', open: 'never' }]],
  use: {
    baseURL: 'http://127.0.0.1:5190',
    screenshot: 'only-on-failure', trace: 'retain-on-failure',
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH } : {},
  },
  webServer: {
    command: process.env.GUIDELINES_PREVIEW === '1'
      ? 'npm exec vite -- preview --host 127.0.0.1 --port 5190 --strictPort'
      : 'npm exec vite -- --host 127.0.0.1 --port 5190 --strictPort',
    url: 'http://127.0.0.1:5190', reuseExistingServer: !process.env.CI && process.env.GUIDELINES_PREVIEW !== '1',
  },
  projects: [
    { name: 'desktop-chromium', use: { browserName: 'chromium', viewport: { width: 1440, height: 900 } } },
    { name: 'mobile-chromium', use: { browserName: 'chromium', viewport: { width: 393, height: 844 }, isMobile: true, hasTouch: true } },
  ],
});
