/** Explicit, source-checked functional screen inventory. Filter values and records
 * are data, not new screens; responsive presentations are separate QA targets. */
import fs from 'node:fs';import path from 'node:path';
const root=path.resolve(import.meta.dirname,'../..');
const out=path.resolve(process.argv[2]||path.join(root,'docs/qa/2026-10-29'));
fs.mkdirSync(out,{recursive:true});const screens=[];
const source=file=>fs.readFileSync(path.join(root,file),'utf8');
function add(group,id,name,file,entry,marker){const text=source(file);if(marker&&!text.includes(marker))throw Error(`${id}: source marker missing`);const line=marker?text.slice(0,text.indexOf(marker)).split('\n').length:1;screens.push({id,name,group,mobile:true,desktop:true,source:file,line,entry});}
const P='frontend/src/';
for(const [id,name,file,entry,marker]of[
 ['sign-in','Sterling sign-in','components/auth/LoginGate.tsx','Session missing/expired or ?sterling_login=1','Sterling login'],
 ['chooser','Workspace home / chooser','components/WorkspaceChooser.tsx','/ or workspace chooser','Choose your workspace'],
 ['request-access','Workspace access request','components/WorkspaceAccessRequest.tsx','Open a visible but ungranted workspace','WorkspaceAccessRequest'],
 ['profile','Profile & account security','components/kite/ProfileMenu.tsx','Account menu → Profile & security','Sterling profile'],
 ['photo-crop','Profile photo crop','components/kite/ProfilePhotoCropper.tsx','Profile → Choose picture','ProfilePhotoCropper']])add('Shared',`shared.${id}`,name,P+file,entry,marker);
const navText=source(P+'store/useExperienceOptions.ts').split('export const NAV_OPTIONS = [')[1].split('] as const')[0];
for(const [,id,label]of navText.matchAll(/\['([^']+)','([^']+)'\]/g))if(!['more','connect'].includes(id))add('Kite pages',`kite.${id}`,label,P+'components/kite/KiteTab.tsx','Kite navigation → '+label,`nav === '${id}'`);
const settings=source(P+'components/kite/ConnectPane.tsx').split('const SECTION_DEFS:')[1].split('const RELEASE_SECTION_IDS')[0];
for(const [,id,label]of settings.matchAll(/\{ id: '([^']+)', label: '([^']+)'/g))add('Kite settings',`kite.settings.${id}`,label,P+'components/kite/ConnectPane.tsx','Kite → Settings → '+label,`{ id: '${id}', label: '${label}'`);
const markets=source(P+'components/kite/KiteTab.tsx').split('const MORE_TABS:')[1].split('function MorePane')[0];
for(const [,id,label]of markets.matchAll(/\{ id: '([^']+)', label: '([^']+)'/g))add('Kite Markets',`kite.markets.${id}`,label,P+'components/kite/KiteTab.tsx','Kite → Markets → '+label,`{ id: '${id}', label: '${label}'`);
for(const [id,label,marker]of[['supertrend','SuperTrend','SignalBoard'],['gamma-unwind','Gamma Unwind','GammaMove'],['snapback','Snapback','Snapback'],['ema-trend','EMA Trend','EmaTrend']])add('Kite signal boards',`kite.signals.${id}`,label,P+'components/kite/board/'+(id==='supertrend'?'SignalBoard':id==='gamma-unwind'?'GammaMoveBoard':id==='snapback'?'SnapbackBoard':'EmaTrendBoard')+'.tsx','Kite → Signals → '+label,marker);
const instrument=P+'components/kite/InstrumentPane.tsx';
for(const [id,name]of[['chart','Instrument chart'],['option-chain','Option chain'],['fundamentals','Fundamentals'],['oi-change','OI change'],['open-interest','Open interest']])add('Kite detail views','kite.instrument.'+id,name,instrument,'Open instrument → '+name,`'${id}'`);
add('Kite detail views','kite.signal-detail','Signal detail / setup chart',P+'components/kite/SignalDetailPane.tsx','Open a signal','SignalDetailPane');
for(const [id,name,file,marker]of[
 ['watchlist','Watchlist','components/kite/SterlingWatchList.tsx','SterlingWatchList'],
 ['order-entry','Order entry / trading terminal','components/kite/OrderWindow.tsx','OrderWindow'],
 ['basket','Order basket','components/kite/BasketPane.tsx','BasketPane'],
 ['replay-signals','Replay signals','components/kite/replay/ReplayDock.tsx',"'signals'"],
 ['replay-trades','Replay trades','components/kite/replay/ReplayDock.tsx',"'trades'"]])add('Kite task panels','kite.'+id,name,P+file,'Kite → '+name,marker);
for(const [id,name]of[['equity','Equity curve'],['drawdown','Underwater drawdown'],['trades','Trade ledger'],['monte_carlo','Monte Carlo']])add('Kite backtest results','kite.backtest.'+id,name,P+'components/backtest/UnifiedBacktestPane.tsx','Backtest results → '+name,`id: '${id}'`);
for(const [id,name]of[['people','User directory'],['requests','Access requests'],['brokers','Central broker connections'],['accounts','Login accounts']])add('Administration','admin.'+id,name,P+'pages/Administration.tsx','Administration → '+name,`'${id}'`);
for(const [id,name]of[['overview','User overview'],['access','User access & permissions'],['brokers','User broker assignments'],['telegram','User Telegram destinations'],['activity','User activity']])add('Administration','admin.user.'+id,name,P+'pages/Administration.tsx','Select user → '+name,`detail==='${id}'`);
add('Administration','admin.create','Create user with initial permissions',P+'components/kite/SterlingUsersPanel.tsx','Administration → Add user','initialCreate');
for(const [id,name,file,marker]of[
 ['home','Radio Home','frontend/media/radio-home.js','SterlingRadioHome'],['browse','Station / category results','backend/app/media_templates/radio.html','loadCategory'],['search','Radio search','frontend/media/spotify-shell.js','search'],['library','Radio library','frontend/media/spotify-shell.js','library'],['playing','Radio Now Playing','backend/app/media_templates/radio.html','mobile-player-sheet'],['receiver','Shortwave & AM receiver','backend/app/media_templates/radio.html','sw-player-window']])add('Echo radio','radio.'+id,name,file,'Echo → '+name,marker);
for(const [id,name,marker]of[['home','TV Home','tv-mobile-home'],['browse','Channel / category results','tv-mobile-shell'],['search','TV search','tm-search-input'],['library','TV library',"'library'"],['playing','TV Now Playing','tv-now-playing'],['multiview','Four-channel multiview','multiview']])add('Space TV','tv.'+id,name,'frontend/tv-mobile/mobile.js','Space → '+name,marker);
screens.find(s=>s.id==='radio.playing').entry='Mobile: expanded player / desktop: Now Playing rail';
screens.find(s=>s.id==='tv.playing').entry='Mobile: expanded player / desktop: watch/player surface';
if(new Set(screens.map(s=>s.id)).size!==screens.length)throw Error('Duplicate screen ID');
const categories=[...new Set(screens.map(s=>s.group))].map(group=>({group,mobile:screens.filter(s=>s.group===group&&s.mobile).length,desktop:screens.filter(s=>s.group===group&&s.desktop).length}));
const report={date:'2026-10-29',definition:'Distinct user-task navigation views, forms, detail panes and major playback views. A pane counts on desktop even when it shares a page with other panes. Mobile presentation counts separately as a review target; the same functional ID counts once in the union. Theme, orientation, filter/category values, instruments, stations, users, loading/error states, menu popovers and implementation artifacts are not additional task screens.',top_level_screens:['Sign-in','Workspace chooser','Kite','Echo radio','Space television','Administration'],summary:{mobile:screens.filter(s=>s.mobile).length,desktop:screens.filter(s=>s.desktop).length,platform_review_targets:screens.reduce((n,s)=>n+Number(s.mobile)+Number(s.desktop),0),functional_union:screens.length},categories,screens};
fs.writeFileSync(path.join(out,'SCREEN_INVENTORY.json'),JSON.stringify(report,null,2)+'\n');
let md='# Sterling screen inventory — 29 October 2026\n\n'+report.definition+'\n\nTop-level screens: **6** on each platform. These are containers, not six additional rows in the task inventory. Basic and Pro currently resolve to the same supported Kite terminal.\n\n';
md+=`| Scope | Count |\n|---|---:|\n| Mobile task views | ${report.summary.mobile} |\n| Desktop task views | ${report.summary.desktop} |\n| Mobile + desktop review targets | ${report.summary.platform_review_targets} |\n| Distinct functional task views across both | ${report.summary.functional_union} |\n\n`;
md+='| Area | Mobile | Desktop |\n|---|---:|---:|\n'+categories.map(c=>`| ${c.group} | ${c.mobile} | ${c.desktop} |`).join('\n')+'\n\n';
md+='## Detailed register\n\n| ID | Screen / task | Entry | Source |\n|---|---|---|---|\n'+screens.map(s=>`| ${s.id} | ${s.name} | ${s.entry} | [${path.basename(s.source)}:${s.line}](../../../${s.source}#L${s.line}) |`).join('\n')+'\n\n';
md+='## Additional UI review inventory\n\nThis task-view count does not call every menu a screen. The granular redesign must also cover account navigation, workspace switching, confirmations, broker-login steps, order modification, chart/layout controls, source managers, default-channel/station settings, equalizers, quality/captions, queues, programme guides, Wind down, Extras, Delisted/stream health, install prompts, empty/error/offline/denied states and permission variants. The companion `UI_CONTROL_INVENTORY.json` records JSX control sites and static media overlays; dynamic media sheets are documented in the source-backed feature menus. Browser-owned fullscreen/PiP, Android notification settings and the external Zerodha sign-in page are external surfaces, not Sterling screens.\n\nHistorical 743 visual captures are repeated widths/themes/states, not 743 unique screens. This is a source-checked navigation/task inventory, not a new claim of full visual certification for every listed task.\n';
fs.writeFileSync(path.join(out,'SCREEN_INVENTORY.md'),md);console.log(JSON.stringify(report.summary));
