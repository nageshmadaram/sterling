import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',testMatch:'studio-strategy-options.spec.ts',workers:2,timeout:120000,outputDir:'/tmp/arc-strategy-options-test-results',use:{baseURL:'http://stellar.test',launchOptions:{executablePath:'/usr/bin/google-chrome'},screenshot:'only-on-failure',trace:'retain-on-failure'},reporter:[['list']]});
