import {defineConfig} from '@playwright/test';
// A disposable QA worktree uses its own high loopback port. The default
// remains 5188 for ordinary local media tests; never attach to a live app.
const rawPort=Number(process.env.MEDIA_PREVIEW_PORT||'5188');
if(!Number.isSafeInteger(rawPort)||rawPort<1024||rawPort>65535)
  throw new Error('MEDIA_PREVIEW_PORT must be a TCP port from 1024 to 65535');
const baseURL=process.env.MEDIA_BASE_URL||`http://127.0.0.1:${rawPort}`;
export default defineConfig({
  testDir:'./e2e/media',fullyParallel:false,workers:1,timeout:30_000,
  outputDir:'test-results/media',
  reporter:[['list'],['json',{outputFile:'test-results/media/results.json'}]],use:{baseURL,viewport:{width:390,height:844},
    launchOptions:{executablePath:process.env.MEDIA_CHROME_PATH||undefined},
    trace:'retain-on-failure',screenshot:'only-on-failure'},
  webServer:process.env.MEDIA_BASE_URL?undefined:{command:'node scripts/serve-media-preview.mjs',url:baseURL,reuseExistingServer:!process.env.CI},
});
