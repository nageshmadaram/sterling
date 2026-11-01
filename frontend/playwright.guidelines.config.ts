import { defineConfig } from '@playwright/test';

// Deliberately isolated from the authenticated app and broker test projects.
// These browser checks use setContent + actual Sterling stylesheets, no server.
export default defineConfig({
  testDir: './e2e',
  testMatch: 'web-interface-guidelines.spec.ts',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  projects: [
    { name: 'desktop-chromium', use: { browserName: 'chromium', viewport: { width: 1440, height: 900 } } },
    { name: 'mobile-chromium', use: { browserName: 'chromium', viewport: { width: 393, height: 844 }, isMobile: true, hasTouch: true } },
  ],
});
