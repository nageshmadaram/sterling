import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',testMatch:'studio-fields.spec.ts',workers:2,timeout:120000,outputDir:'/tmp/arc-fields-browser-results',use:{baseURL:'http://stellar.test',launchOptions:{executablePath:'/usr/bin/google-chrome'},screenshot:'only-on-failure',trace:'retain-on-failure'},reporter:[['list']]});
