import {defineConfig,devices} from '@playwright/test';
export default defineConfig({
 outputDir:'./test-results/control-browser',testDir:'./e2e',testMatch:['control.spec.ts','control-auth.spec.ts','control-workflows.spec.ts'],fullyParallel:false,workers:1,retries:0,timeout:45000,
 reporter:[['list'],['json',{outputFile:'test-results/control-results.json'}]],
 use:{...devices['Desktop Chrome'],baseURL:'http://stellar.test',serviceWorkers:'block',screenshot:'only-on-failure',trace:'retain-on-failure',actionTimeout:10000,launchOptions:{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||'/usr/bin/chromium'}},
});
