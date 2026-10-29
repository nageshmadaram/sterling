import {defineConfig} from '@playwright/test';
export default defineConfig({
 testDir:'./e2e',testMatch:'gpt-theme.spec.ts',workers:1,timeout:90000,reporter:'list',
 outputDir:'../.runtime/gpt-theme-tests',
 use:{baseURL:'http://127.0.0.1:5194',launchOptions:{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||'/usr/bin/google-chrome'},screenshot:'only-on-failure'},
 webServer:{command:'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5194 --strictPort',url:'http://127.0.0.1:5194',reuseExistingServer:!process.env.CI},
});
