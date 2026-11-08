import {defineConfig} from '@playwright/test';
// Static layout fixtures only. No auth setup, backend, credentials or broker calls.
export default defineConfig({testDir:'./e2e',
  testMatch:/(broker-account-compact-mobile|kite-verification-mobile-matrix|kite-connected-sheet-compact|kite-rejected-login-mobile)\.spec\.ts/,
  workers:1,timeout:60_000,reporter:[['list'],['json',{outputFile:'test-results/broker-layout/results.json'}]],
  outputDir:'test-results/broker-layout',use:{trace:'retain-on-failure',screenshot:'only-on-failure'}});
