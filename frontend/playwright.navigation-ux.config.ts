import {defineConfig,devices} from '@playwright/test';

/** Exact Vite production bundle with intercepted APIs. No live server or auth. */
export default defineConfig({
  testDir:'./e2e',
  fullyParallel:false,
  forbidOnly:true,
  workers:1,
  retries:0,
  timeout:60_000,
  reporter:[['list']],
  use:{
    baseURL:'http://stellar.test',
    actionTimeout:12_000,
    navigationTimeout:20_000,
    trace:'retain-on-failure',
    screenshot:'only-on-failure',
    video:'off',
  },
  projects:[
    {name:'mobile-chromium',use:{...devices['Pixel 5']}},
    {name:'desktop-chromium',use:{...devices['Desktop Chrome']}},
    {name:'iphone-webkit',use:{...devices['iPhone 13']},testMatch:'**/mobile-overlays-pr-report.spec.ts'},
  ],
  // Specs call serveStellarBuild(page) and mock all app APIs.
});
