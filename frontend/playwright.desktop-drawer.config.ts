import {defineConfig,devices} from '@playwright/test';
export default defineConfig({
  testDir:'./e2e',testMatch:['desktop-classic-drawer.spec.ts','desktop-classic-drawer-css.spec.ts'],workers:1,
  timeout:60000,reporter:'list',use:{baseURL:'http://stellar.test',
    ...devices['Desktop Chrome'],trace:'retain-on-failure',screenshot:'only-on-failure',
    launchOptions:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH}:{}},
});
