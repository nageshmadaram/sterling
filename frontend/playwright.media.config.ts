import {defineConfig} from '@playwright/test';
const port=Number(process.env.MEDIA_PREVIEW_PORT||'5188');
if(!Number.isSafeInteger(port)||port<1024||port>65535)
  throw new Error('Invalid MEDIA_PREVIEW_PORT');
const baseURL=process.env.MEDIA_BASE_URL||`http://127.0.0.1:${port}`;
export default defineConfig({
  testDir:'./e2e/media',fullyParallel:false,workers:1,timeout:30_000,
  outputDir:'test-results/media',
  reporter:[['list'],['json',{outputFile:'test-results/media/results.json'}]],use:{baseURL,viewport:{width:390,height:844},
    launchOptions:{executablePath:process.env.MEDIA_CHROME_PATH||undefined},
    trace:'retain-on-failure',screenshot:'only-on-failure'},
  // Reject a pre-existing listener even outside CI: it may be from a different
  // commit and would invalidate exact-source media acceptance evidence.
  webServer:process.env.MEDIA_BASE_URL?undefined:{command:'node scripts/serve-media-preview.mjs',url:baseURL,reuseExistingServer:false},
});
