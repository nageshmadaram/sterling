import type {Page} from '@playwright/test';
import {mockGuidelinesApp, type GuidelineTheme} from './guidelinesApp';

import {stellarFixtureData,type StellarScenario} from './stellarData';
export {stellarFixtureData,type StellarScenario} from './stellarData';
export async function mockStellarApp(page: Page, theme: GuidelineTheme = 'stellar', scenario: StellarScenario = 'verified', admin = false, interfaceMode?:'classic'|'new') {
  await mockGuidelinesApp(page,theme,admin,false,true,{'sterling_auto_fit_density':'false',...(interfaceMode?{sterling_appearance_v1:JSON.stringify({interfaceMode,interfaceGuidelines:true,startScreen:'overview',base:theme.endsWith('-dark')?'dark':'light',preset:theme,font:'preset',motion:'off',background:'plain',corners:'preset',accent:'',favorites:[]})}:{})});
  await page.route('**/api/v1/**',async route => {
    if (!['GET','HEAD','OPTIONS'].includes(route.request().method())) return route.fallback();
    const result = stellarFixtureData(new URL(route.request().url()).pathname,scenario);
    return result ? route.fulfill(result) : route.fallback();
  });
}
