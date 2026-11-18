import {defineConfig,devices} from '@playwright/test';
export default defineConfig({
  testDir:'./e2e',testMatch:['lightv2-release.spec.ts','stellar-architecture.spec.ts','application-navigation.spec.ts','stellar-account.spec.ts','theme-contrast.spec.ts','dashboard-data.spec.ts'],grep:process.env.STELLAR_AUDIT_ALL === '1' ? undefined : /LightV2 release|Stellar architecture|Application navigation|theme stellar|theme meridian|Stellar account|Dashboard data/,fullyParallel:false,workers:1,retries:0,
  reporter:[['list']],timeout:45_000,
  use:{...devices['Desktop Chrome'],browserName:process.env.STELLAR_AUDIT_BROWSER==='webkit'?'webkit':'chromium',baseURL:'http://stellar.test',serviceWorkers:'block',screenshot:'only-on-failure',trace:'retain-on-failure',actionTimeout:10_000,
    launchOptions:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH}:{},
  },
  // Tests intercept built assets and every API call. No HTTP listener or broker is needed.
});
