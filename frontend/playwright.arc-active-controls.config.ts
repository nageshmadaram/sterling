import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',testMatch:'studio-active-controls.spec.ts',workers:1,timeout:180000,outputDir:'test-results/arc-active-controls-browser',use:{baseURL:'http://stellar.test',launchOptions:{executablePath:'/usr/bin/google-chrome'},screenshot:'only-on-failure',trace:'retain-on-failure'},reporter:[['list']]});
