import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e/options-research',testMatch:'chain-positioning.spec.ts',workers:1,timeout:30000,
  reporter:[['list'],['json',{outputFile:'test-results/chain-positioning/results.json'}]],outputDir:'test-results/chain-positioning',
  use:{baseURL:'http://127.0.0.1:5197',trace:'retain-on-failure',screenshot:'only-on-failure'},
  webServer:[
    {command:'cd ../backend && python3 -m uvicorn tests.research_browser_fixture:app --host 127.0.0.1 --port 8017',url:'http://127.0.0.1:8017/health',reuseExistingServer:false},
    {command:'npm run dev -- --host 127.0.0.1 --port 5197 --strictPort',url:'http://127.0.0.1:5197',env:{API_TARGET:'http://127.0.0.1:8017'},reuseExistingServer:false}
  ]});
