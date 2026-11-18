import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e/native-brokers',testMatch:'*.spec.ts',workers:1,timeout:30000,
  reporter:[['list'],['json',{outputFile:'test-results/native-brokers/results.json'}]],outputDir:'test-results/native-brokers',
  use:{baseURL:'http://127.0.0.1:5198',trace:'retain-on-failure',screenshot:'only-on-failure'},
  webServer:[
    {command:'cd ../backend && python3 -m uvicorn tests.native_broker_browser_fixture:app --host 127.0.0.1 --port 8018',url:'http://127.0.0.1:8018/health',reuseExistingServer:false},
    {command:'./node_modules/.bin/vite --config e2e/native-brokers/vite.config.ts --host 127.0.0.1 --port 5198 --strictPort',url:'http://127.0.0.1:5198',env:{API_TARGET:'http://127.0.0.1:8018'},reuseExistingServer:false}
  ]});
