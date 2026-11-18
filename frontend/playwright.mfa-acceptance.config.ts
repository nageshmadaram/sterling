import {defineConfig, devices} from '@playwright/test';

/** Synthetic MFA transport only. No stored session, setup fixture, or broker API. */
export default defineConfig({
  testDir: './e2e',
  testMatch: ['mfa-browser-acceptance.spec.ts','critical-alert-layout.spec.ts'],
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {baseURL:'http://127.0.0.1:5192', actionTimeout:10000, trace:'retain-on-failure'},
  projects: [
    {name:'desktop-chromium', use:{...devices['Desktop Chrome']}},
    {name:'desktop-webkit', retries: 2, use:{...devices['Desktop Safari']}},
    {name:'android-chromium-emulated', use:{...devices['Pixel 7']}},
    {name:'iphone-webkit-emulated', use:{...devices['iPhone 13']}},
  ],
  webServer: {
    command: 'VITE_CONFIG_NATIVE_IGNORE_WARNING=true npx vite --config vite.app.config.ts --host 127.0.0.1 --port 5192 --strictPort',
    url:'http://127.0.0.1:5192/?sterling_login=1',
    timeout:120000,
    reuseExistingServer:true,
  },
});
