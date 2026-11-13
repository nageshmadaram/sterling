import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e/independent-research',workers:2,timeout:30_000,
  reporter:[['list'],['json',{outputFile:'test-results/research/results.json'}]],
  outputDir:'test-results/research',use:{baseURL:'http://127.0.0.1:5197',trace:'retain-on-failure',screenshot:'only-on-failure'},
  webServer:{command:'npm run dev -- --host 127.0.0.1 --port 5197 --strictPort',url:'http://127.0.0.1:5197',reuseExistingServer:false}});
