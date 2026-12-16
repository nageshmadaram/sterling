import {useStellarPreferences} from '../../components/stellar/stellarPreferences';
import {financialFigure} from '../format';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {SDL_COLOR,SDL_CONTROL_COLOR,sdlCss} from '../../sdl/tokens';
import {controlThemeCss,controlChartColors} from '../../styles/controlTheme';
import {isActiveWorkbenchAppearance} from '../../styles/workbenchTheme';
import {applyAppearance,DEFAULT_APPEARANCE,validateAppearance} from '../../appearance/store';
import {CONTROL_DESTINATIONS,controlDestinations,canonicalResearchDestination,readControlPage} from '../navigation';
import {ControlNavigation} from '../ControlNavigation';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import mediaBridge from '../../../public/media/color-scheme.js?raw';
const policy:SessionPolicy={user_id:'qa',username:'QA',role:'user',administrator:false,policy_revision:1,features:{kite:true,radio:true,tv:false},visibility:{kite:true,radio:true,tv:false}};
function contrast(a:string,b:string){const lum=(hex:string)=>{const c=hex.slice(1).match(/../g)!.map(s=>{const v=parseInt(s,16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});return c[0]*.2126+c[1]*.7152+c[2]*.0722;};const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
afterEach(()=>{cleanup();applyAppearance(DEFAULT_APPEARANCE,'light','home');});
describe('Control semantic contract',()=>{
 it('meets AA for text, actions, selection and explicit control boundaries',()=>{
  for(const t of Object.values(SDL_CONTROL_COLOR)){
   for(const bg of ['bg-canvas','bg-surface','bg-subtle','bg-raised'] as const){
    for(const text of ['text-primary','text-secondary','text-tertiary'] as const)expect(contrast(t[text],t[bg]),`${text}/${bg}`).toBeGreaterThanOrEqual(4.5);
    expect(contrast(t['border-strong'],t[bg]),`control/${bg}`).toBeGreaterThanOrEqual(3);
    expect(contrast(t.focus,t[bg]),`focus/${bg}`).toBeGreaterThanOrEqual(3);
   }
   expect(contrast(t.action,t.selection)).toBeGreaterThanOrEqual(4.5);
   expect(contrast(t['action-foreground'],t.action)).toBeGreaterThanOrEqual(4.5);
   expect(contrast(t['action-foreground'],t['action-hover'])).toBeGreaterThanOrEqual(4.5);
  }
 });
 it('uses generated SDL values and never remaps financial/status identity',()=>{
  const css=controlThemeCss();
  expect(sdlCss()).toContain('--sdl-action: #6D28D9');
  expect(sdlCss()).toContain('--sdl-bg-canvas: #1B1C1D');
  expect(SDL_COLOR.grey['bg-canvas']).not.toBe(SDL_COLOR.dark['bg-canvas']);
  for(const background of ['bg-canvas','bg-surface','bg-raised','bg-subtle'] as const)
   for(const foreground of ['text-primary','text-secondary','text-tertiary'] as const)
    expect(contrast(SDL_COLOR.grey[foreground],SDL_COLOR.grey[background]),`${foreground} on ${background} grey`).toBeGreaterThanOrEqual(4.5);
  for(const name of ['accent','k-green','k-red','k-orange','k-kite-orange','k-blue','k-kite-blue','sdl-market-up','sdl-market-down','sdl-accent'])expect(css).not.toMatch(new RegExp(`--${name}:`));
 });
 it.each(['sterling-control','sterling-control-dark'])('persists %s without losing other explicit preferences',preset=>{
  const base=preset.endsWith('-dark')?'dark':'light';
  const saved=validateAppearance({...DEFAULT_APPEARANCE,preset,base,font:'mono',motion:'off',favorites:[preset]});
  applyAppearance(saved,base,'kite');
  expect(document.documentElement.dataset.appearance).toBe(preset);
  expect(document.documentElement.style.getPropertyValue('--k-green')).toBe('');
  expect(saved.font).toBe('mono');expect(saved.motion).toBe('off');expect(saved.favorites).toEqual([preset]);
  expect(isActiveWorkbenchAppearance(preset,base)).toBe(true);
  expect(isActiveWorkbenchAppearance(preset,base==='light'?'dark':'light')).toBe(false);
 });
 it('updates only neutral chart channels and rejects incompatible variants',()=>{
  expect(Object.keys(controlChartColors('sterling-control',false)!).sort()).toEqual(['bg','surface','surfaceHover','border','text','dim'].sort());
  expect(controlChartColors('sterling-control',true)).toBeUndefined();
  expect(controlChartColors('sterling-control-dark',true)?.bg).toBe('#191D24');
 });
});
describe('Control navigation and migration',()=>{
 it('has unique canonical destinations and stable history links',()=>{
  expect(new Set(CONTROL_DESTINATIONS.map(d=>d.id)).size).toBe(CONTROL_DESTINATIONS.length);
  expect(CONTROL_DESTINATIONS.filter(d=>d.module==='backtest')).toHaveLength(1);
  expect(readControlPage('?page=more&tab=data')).toBe('data');
  expect(readControlPage('?page=more&tab=backtest')).toBe('backtest');
  expect(readControlPage('?page=made-up')).toBeUndefined();
  expect(canonicalResearchDestination('more','data')).toEqual({module:'data',tab:'market'});
 });
 it('keeps grants, visibility and GitHub viewing as independent authorities',()=>{
  const restricted={...policy,administrator:true,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:false,tv:true}};
  const ids=controlDestinations(restricted,false).map(d=>d.id);
  expect(ids).toEqual(['home','tv','administration']);
  expect(controlDestinations(undefined,true)).toEqual([]);
  expect(controlDestinations(policy,true).map(d=>d.id)).toContain('github');
 });
 it('retains hidden tools and the relative order of saved shortcuts',()=>{
  const items=controlDestinations(policy,false,['holdings','astro'],['orders','positions','dashboard']);
  expect(items.slice(0,3).map(d=>d.id)).toEqual(['orders','positions','dashboard']);
  expect(items.map(d=>d.id)).not.toContain('holdings');expect(items.map(d=>d.id)).not.toContain('astro');
 });
 it('filters real links, exposes selection, and keeps account preferences out of workspace navigation',()=>{
  const choose=vi.fn();render(<ControlNavigation items={controlDestinations(policy,false)} current="kite" module="orders" onNavigate={choose}/>);
  const nav=screen.getByRole('navigation',{name:'Application navigation'});
  const trading=within(nav).getByRole('button',{name:'Trading'});
  expect(trading).toHaveAttribute('aria-expanded','false');
  fireEvent.click(trading);
  expect(within(nav).getByRole('link',{name:'Orders'})).toHaveAttribute('aria-current','page');
  expect(within(nav).queryByRole('link',{name:'Space'})).toBeNull();
  fireEvent.change(screen.getByRole('searchbox',{name:'Filter navigation'}),{target:{value:'backtest'}});
  const link=within(nav).getByRole('link',{name:'Backtest'});expect(link).toHaveAttribute('href','/kite?page=backtest');
  fireEvent.click(link);expect(choose).toHaveBeenCalledWith(expect.objectContaining({id:'backtest'}));
  fireEvent.change(screen.getByRole('searchbox'),{target:{value:'no-such-destination'}});expect(screen.getByRole('status')).toHaveTextContent('No matching');
 });
});
it('accepts Control media material only from the validated parent and rejects malformed colors',()=>{
 let listener:(e:unknown)=>void=()=>{};const parent={};
 const style={setProperty:vi.fn(),removeProperty:vi.fn()};const root={style,dataset:{} as Record<string,string>};
 new Function('parent','document','addEventListener',mediaBridge)(parent,{documentElement:root},(_name:string,fn:typeof listener)=>{listener=fn;});
 const data={type:'sterling.media.material',preset:'sterling-control-dark',tokens:{'sm-bg':'#111318','sm-surface':'#191d24','sm-text':'#f2f4f8','sm-border':'#3b4554','text-muted':'#a1adbe'}};
 listener({source:{},data});expect(root.dataset.material).toBeUndefined();
 listener({source:parent,data:{...data,tokens:{...data.tokens,'sm-bg':'url(unsafe)'}}});expect(root.dataset.material).toBeUndefined();
 listener({source:parent,data});expect(root.dataset.material).toBe('sterling-control-dark');
 listener({source:parent,data:{type:data.type,preset:'default'}});expect(root.dataset.material).toBeUndefined();
});

it('keeps zero distinct from missing, invalid and nonfinite observations',()=>{expect(financialFigure(0)).toBe('0.00');for(const value of [null,undefined,'',NaN,Infinity,false,'invalid'])expect(financialFigure(value)).toBe('—');expect(financialFigure(12345.6)).toBe('12,345.60');});

it('keeps an independently granted GitHub link reachable inside its collapsed group',()=>{useStellarPreferences.setState({controlGroups:{'Work & Delivery':false}});render(<ControlNavigation items={controlDestinations({...policy,features:{kite:false,radio:false,tv:false}},true)} current="home" module="dashboard" onNavigate={()=>{}}/>);const toggle=screen.getByRole('button',{name:'Work & Delivery'});expect(toggle).toHaveAttribute('aria-expanded','false');fireEvent.click(toggle);expect(screen.getByRole('link',{name:'GitHub delivery'})).toBeVisible();});
it('keeps PCR reachable and the removed legacy research destination absent',()=>{
 expect(controlDestinations(policy,false).map(d=>d.id)).not.toContain('options-intelligence');
 expect(controlDestinations(policy,false,[],[]).map(d=>d.id)).toContain('pcr');
});
