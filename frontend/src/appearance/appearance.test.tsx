import React from 'react';
import { describe,it,expect,beforeEach,vi } from 'vitest';
import { render,screen,fireEvent,cleanup,within } from '@testing-library/react';
import { THEME_PRESETS } from './catalog';
import { applyAppearance,validateAppearance,DEFAULT_APPEARANCE,useAppearance,APPEARANCE_KEY } from './store';
import { AppearanceSettings } from '../components/kite/AppearanceSettings';
import { useStore } from '../store/useStore';
import {requestInterfaceModeChange} from './interfaceMode';
import {resetDraftGuard,setDraftDirty} from '../components/kite/config/unsavedDraftGuard';
beforeEach(()=>{cleanup();localStorage.clear();resetDraftGuard();useAppearance.getState().replace(DEFAULT_APPEARANCE);useStore.getState().setTheme('light');});
describe('interface editions',()=>{
 it('migrates legacy saved themes to their existing shell and validates explicit choices',()=>{
  expect(validateAppearance({preset:'stellar',base:'light'}).interfaceMode).toBe('new');
  expect(validateAppearance({preset:'lightv2',base:'light'}).interfaceMode).toBe('new');
  expect(validateAppearance({preset:'',base:'light'}).interfaceMode).toBe('classic');
  expect(validateAppearance({...DEFAULT_APPEARANCE,interfaceMode:'classic',preset:'stellar'}).interfaceMode).toBe('classic');
  expect(()=>validateAppearance({...DEFAULT_APPEARANCE,interfaceMode:'immersive'})).toThrow('Invalid interfaceMode');
 });
 it('lets users switch editions without changing their theme and persists the selection',()=>{
  render(<AppearanceSettings/>);
  const preset=useAppearance.getState().settings.preset;
  expect(screen.getByRole('button',{name:'New interface'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByText('Focused workspaces with command search and responsive navigation.')).toBeInTheDocument();
  expect(screen.getByText('The familiar Sterling layout and navigation.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Classic interface'}));
  expect(useAppearance.getState().settings).toMatchObject({interfaceMode:'classic',preset});
  expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!)).toMatchObject({interfaceMode:'classic',preset});
  fireEvent.click(screen.getByRole('button',{name:'New interface'}));
  expect(useAppearance.getState().settings.interfaceMode).toBe('new');
 });
 it('avoids a repeated page heading when Appearance is embedded in the New profile panel',()=>{
  const {container,rerender}=render(<AppearanceSettings embedded/>);
  expect(container.querySelector('.appearance-heading')).toBeNull();
  useAppearance.getState().update({interfaceMode:'classic'});
  rerender(<AppearanceSettings embedded/>);
  expect(container.querySelector('.appearance-heading')).not.toBeNull();
 });
 it('applies the interface edition without replacing the selected palette',()=>{
  const settings=validateAppearance({interfaceMode:'classic',preset:'stellar',base:'light'});
  applyAppearance(settings,'light','home');
  expect(document.documentElement.dataset).toMatchObject({interfaceMode:'classic',appearance:'stellar'});
  applyAppearance({...settings,interfaceMode:'new'},'light','home');
  expect(document.documentElement.dataset).toMatchObject({interfaceMode:'new',appearance:'stellar'});
 });
 it('asks before switching away from a settings draft and leaves the edition unchanged on cancel',()=>{
  setDraftDirty('appearance-test',true);
  const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
  expect(requestInterfaceModeChange('classic')).toBe(false);
  expect(confirm).toHaveBeenCalledOnce();
  expect(useAppearance.getState().settings.interfaceMode).toBe('new');
  confirm.mockReturnValue(true);
  expect(requestInterfaceModeChange('classic')).toBe(true);
  expect(useAppearance.getState().settings.interfaceMode).toBe('classic');
  confirm.mockRestore();
 });
});
describe('Meridian options',()=>{
 const root=()=>document.documentElement;
 it('defaults to standard density, list home and teal, and loads packages saved before the options existed',()=>{
  expect(DEFAULT_APPEARANCE).toMatchObject({meridianDensity:'standard',meridianHome:'list',meridianAccent:'teal',meridianTables:'priority',meridianTrading:'classic'});
  const {interfaceMode,meridianDensity,meridianHome,meridianAccent,meridianTables,meridianTrading,...old}=DEFAULT_APPEARANCE;void interfaceMode;void meridianDensity;void meridianHome;void meridianAccent;void meridianTables;void meridianTrading;
  expect(validateAppearance(old)).toEqual(DEFAULT_APPEARANCE);
 });
 it('rejects unknown option values',()=>{for(const v of [{meridianDensity:'tight'},{meridianHome:'grid'},{meridianAccent:'green'},{meridianTables:'wrap'},{meridianTrading:'neon'}])expect(()=>validateAppearance(v)).toThrow();});
 it('exposes the options as attributes only while Meridian is active',()=>{
  applyAppearance({...DEFAULT_APPEARANCE,preset:'meridian',meridianDensity:'compact',meridianHome:'cards',meridianAccent:'plum',meridianTables:'scroll',meridianTrading:'contrast'},'light','home');
  expect(root().dataset).toMatchObject({meridianDensity:'compact',meridianHome:'cards',meridianAccent:'plum',meridianTables:'scroll',meridianTrading:'contrast'});
  applyAppearance({...DEFAULT_APPEARANCE,preset:'magic',meridianAccent:'plum'},'light','home');
  expect(root().dataset.meridianDensity).toBeUndefined();expect(root().dataset.meridianHome).toBeUndefined();expect(root().dataset.meridianAccent).toBeUndefined();expect(root().dataset.meridianTables).toBeUndefined();expect(root().dataset.meridianTrading).toBeUndefined();
  applyAppearance(DEFAULT_APPEARANCE,'light','home');
 });
 it('lets the user change each option in settings and saves it',()=>{
  render(<AppearanceSettings/>);
  fireEvent.change(screen.getByLabelText('Meridian density'),{target:{value:'roomy'}});
  fireEvent.change(screen.getByLabelText('Meridian home layout'),{target:{value:'cards'}});
  fireEvent.change(screen.getByLabelText('Meridian colour'),{target:{value:'indigo'}});
  fireEvent.change(screen.getByLabelText('Meridian narrow tables'),{target:{value:'scroll'}});
  fireEvent.change(screen.getByLabelText('Meridian trading colours'),{target:{value:'contrast'}});
  expect(useAppearance.getState().settings).toMatchObject({meridianDensity:'roomy',meridianHome:'cards',meridianAccent:'indigo',meridianTables:'scroll',meridianTrading:'contrast'});
  expect(JSON.parse(localStorage.getItem('sterling_appearance_v1')!)).toMatchObject({meridianDensity:'roomy',meridianHome:'cards',meridianAccent:'indigo'});
 });
 it('says when the options apply',()=>{
  render(<AppearanceSettings/>);
  expect(screen.getByText('These apply when you select Meridian or Meridian Dark.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Apply Meridian'}));
  expect(screen.getByText('These apply to the Meridian theme you have selected.')).toBeInTheDocument();
 });
});
describe('Appearance packages',()=>{
 it('offers the supported Sterling themes including Control Light and Dark',()=>{expect(THEME_PRESETS.map(p=>p.id)).toEqual(['sterling-control','sterling-control-dark','lightv2','europe','magic','magic-dark','stellar','stellar-dark','meridian','meridian-dark']);for(const p of THEME_PRESETS)for(const c of [p.bg,p.surface,p.text,p.accent])expect(c).toMatch(/^#[0-9a-f]{6}$/i);});
 it('keeps LightV2 distinct from Light without rewriting Kite trade colours',()=>{
   const settings=validateAppearance({...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'});
   expect(settings.preset).toBe('lightv2');
   applyAppearance(settings,'light','kite');
   const root=document.documentElement;
   expect(root.dataset.appearance).toBe('lightv2');
   for(const key of ['--k-bg','--k-kite-orange','--k-blue-kite','--brand'])expect(root.style.getPropertyValue(key)).toBe('');
   applyAppearance({...DEFAULT_APPEARANCE,preset:'',base:'light'},'light','kite');
   expect(root.dataset.appearance).toBe('default');
 });
 it('rejects injected import values',()=>{for(const v of [{accent:'url(https://example.com)'},{preset:'url(x)'},{preset:'Bad Id'},{motion:'spin'},null])expect(()=>validateAppearance(v)).toThrow();});
 it('restores stock tokens and preserves trading semantic colours',()=>{const root=document.documentElement;applyAppearance({...DEFAULT_APPEARANCE,preset:'magic-dark'},'dark');expect(root.style.getPropertyValue('--k-green')).toBe('');expect(root.style.getPropertyValue('--k-red')).toBe('');applyAppearance(DEFAULT_APPEARANCE,'light');expect(root.style.getPropertyValue('--k-bg')).toBe('');});
 it('does not silently recolor original Kite blue and orange when a preset is selected',()=>{
  const root=document.documentElement;
  applyAppearance({...DEFAULT_APPEARANCE,preset:'magic-dark'},'dark','kite');
  expect(root.style.getPropertyValue('--k-brand')).toBe('');
  expect(root.style.getPropertyValue('--k-blue-kite')).toBe('');
  expect(root.style.getPropertyValue('--k-kite-orange')).toBe('');
  expect(root.style.getPropertyValue('--k-kite-blue')).toBe('');
  // Preset backgrounds/fonts may vary; no implicit accent can recolor Kite's chrome.
  expect(root.style.getPropertyValue('--brand')).toBe('');
  expect(root.style.getPropertyValue('--k-blue')).toBe('');
  expect(root.style.getPropertyValue('--k-brand-fill')).toBe('');
  // Deliberately chosen custom accents update both decoration and solid fills.
  applyAppearance({...DEFAULT_APPEARANCE,preset:'matrix',accent:'#123456'},'dark','kite');
  for (const token of ['--k-brand','--k-kite-orange','--k-blue','--k-blue-kite','--k-kite-blue']) {
    expect(root.style.getPropertyValue(token), token).toBe('#123456');
  }
  const darkFill = root.style.getPropertyValue('--k-brand-fill');
  expect(darkFill).toMatch(/^#[0-9a-f]{6}$/);
  expect(darkFill).not.toBe('#123456');
  for (const token of ['--k-kite-orange-fill','--k-blue-fill','--k-blue-kite-fill']) {
    expect(root.style.getPropertyValue(token), token).toBe(darkFill);
  }
  applyAppearance({...DEFAULT_APPEARANCE,accent:'#ffffff'},'light','kite');
  expect(root.style.getPropertyValue('--k-brand')).toBe('#ffffff');
  expect(root.style.getPropertyValue('--k-brand-fill')).not.toBe('#ffffff');
  applyAppearance(DEFAULT_APPEARANCE,'light','kite');
  expect(root.style.getPropertyValue('--k-brand')).toBe('');
  expect(root.style.getPropertyValue('--k-blue-kite')).toBe('');
 });
 it('keeps inverse text legible for extreme user-chosen custom accents',()=>{
  const luminance=(hex:string)=>{
    const [r,g,b]=hex.slice(1).match(/.{2}/g)!.map(x=>{
      const v=parseInt(x,16)/255;
      return v<=0.04045?v/12.92:((v+.055)/1.055)**2.4;
    });
    return r*.2126+g*.7152+b*.0722;
  };
  const contrast=(a:string,b:string)=>{
    const l=luminance(a),r=luminance(b);
    return (Math.max(l,r)+.05)/(Math.min(l,r)+.05);
  };
  for(const [base,accent,foreground] of [
    ['light','#ffffff','#ffffff'],
    ['light','#387ed1','#ffffff'],
    ['dark','#000000','#0f1115'],
    ['grey','#123456','#0f1115'],
  ] as const){
    applyAppearance({...DEFAULT_APPEARANCE,accent},base,'kite');
    const root=document.documentElement;
    const fill=root.style.getPropertyValue('--k-brand-fill');
    expect(contrast(fill,foreground),base+'/'+accent).toBeGreaterThanOrEqual(4.5);
    expect(root.style.getPropertyValue('--k-blue-kite-fill')).toBe(fill);
    expect(root.style.getPropertyValue('--k-kite-orange-fill')).toBe(fill);
  }
  applyAppearance(DEFAULT_APPEARANCE,'light','kite');
 });
 it('keeps explicit custom action accents contrast-safe through hover and press',()=>{
  const lum=(hex:string)=>{
    const v=hex.slice(1).match(/.{2}/g)!.map(s=>{const x=parseInt(s,16)/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
    return v[0]*.2126+v[1]*.7152+v[2]*.0722;
  };
  const contrast=(a:string,b:string)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);};
  for(const [base,accent] of [['light','#ffffff'],['light','#ff5722'],['dark','#000000'],['dark','#123456']] as const){
    applyAppearance({...DEFAULT_APPEARANCE,accent},base,'kite');
    const get=(name:string)=>document.documentElement.style.getPropertyValue('--k-action-'+name);
    expect(get('ink')).toMatch(/^#[0-9a-f]{6}$/i);
    for(const state of ['bg','hover','pressed'])
      expect(contrast(get('ink'),get(state)),base+'/'+accent+'/'+state).toBeGreaterThanOrEqual(4.5);
    expect(get('border')).toBe(get('ink'));
  }
  applyAppearance(DEFAULT_APPEARANCE,'light','kite');
  expect(document.documentElement.style.getPropertyValue('--k-action-bg')).toBe('');
 });
 it('preview does not apply; Apply persists',()=>{render(<AppearanceSettings/>);fireEvent.click(screen.getByRole('button',{name:'Preview Magic Dark'}));expect(screen.getByRole('dialog',{name:'Magic Dark preview'})).toBeInTheDocument();expect(useAppearance.getState().settings.preset).toBe('sterling-control');fireEvent.click(within(screen.getByRole('dialog',{name:'Magic Dark preview'})).getByRole('button',{name:'Cancel'}));fireEvent.click(screen.getByRole('button',{name:'Apply Magic Dark'}));expect(useStore.getState().theme).toBe('dark');expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).preset).toBe('magic-dark');});
 it('imports a valid package and restores defaults',()=>{render(<AppearanceSettings/>);fireEvent.click(screen.getByText('Save, share & restore appearance'));fireEvent.change(screen.getByRole('textbox',{name:'Appearance package'}),{target:{value:JSON.stringify({...DEFAULT_APPEARANCE,preset:'magic-dark',base:'dark',motion:'off'})}});fireEvent.click(screen.getByRole('button',{name:'Import package'}));expect(useAppearance.getState().settings.motion).toBe('off');fireEvent.click(screen.getByRole('button',{name:'Restore defaults'}));expect(useStore.getState().theme).toBe('light');expect(useAppearance.getState().settings.preset).toBe('sterling-control');});
});

describe('retired appearance preset migration',()=>{
 it('removes GPT from the gallery but keeps all existing supported themes',()=>{
  expect(THEME_PRESETS.some(p=>p.id==='gpt')).toBe(false);
  render(<AppearanceSettings/>);
  expect(screen.queryByRole('button',{name:'Apply GPT'})).toBeNull();
  expect(screen.getByRole('button',{name:'Apply Magic Dark'})).toBeInTheDocument();
 });
 it('migrates saved GPT to Classic without losing unrelated preferences',()=>{
  const saved=validateAppearance({...DEFAULT_APPEARANCE,preset:'gpt',base:'dark',
   motion:'off',background:'dots',corners:'soft',accent:'#123456',
   favorites:['gpt','magic','aubergine']});
  expect(saved.preset).toBe('');
  expect(saved.base).toBe('dark');
  expect(saved.motion).toBe('off');
  expect(saved.background).toBe('dots');
  expect(saved.corners).toBe('soft');
  expect(saved.accent).toBe('#123456');
  expect(saved.favorites).toEqual(['magic']);
  // Retired gallery and Hallmark presets fall back to the base theme too.
  for(const preset of ['matrix','cupertino','hallmark-almanac','unknown'])expect(validateAppearance({...DEFAULT_APPEARANCE,preset}).preset).toBe('');
 });
 it('does not activate GPT style overrides on any workspace',()=>{
  const root=document.documentElement;
  for(const base of ['light','dark'] as const){
   for(const workspace of ['kite','tv','radio','administration','home']){
    applyAppearance({...DEFAULT_APPEARANCE,preset:'gpt'},base,workspace);
    expect(root.dataset.appearance).toBe('default');
    expect(root.style.getPropertyValue('--k-bg')).toBe('');
    expect(root.style.getPropertyValue('--brand')).toBe('');
   }
  }
 });
});

it('keeps enhanced interface opt-in, validates it and persists both toggle states',()=>{
  expect(validateAppearance({}).interfaceGuidelines).toBe(false);
  expect(()=>validateAppearance({interfaceGuidelines:'true'})).toThrow();
  render(<AppearanceSettings/>);
  const toggle=screen.getByRole('switch',{name:'Enhanced interface'});
  expect(toggle).not.toBeChecked();
  fireEvent.click(toggle);
  expect(useAppearance.getState().settings.interfaceGuidelines).toBe(true);
  const saved=JSON.parse(localStorage.getItem(APPEARANCE_KEY)!);
  expect(validateAppearance(saved).interfaceGuidelines).toBe(true);
  fireEvent.click(toggle);
  expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).interfaceGuidelines).toBe(false);
});

 it('defaults legacy appearance packages to the chooser and rejects unknown start screens',()=>{
  expect(validateAppearance({preset:'magic-dark',motion:'off'}).startScreen).toBe('chooser');
  expect(()=>validateAppearance({startScreen:'administration'})).toThrow('Invalid startScreen');
 });
 it('offers both account starting screens and preserves the selection when changing themes',()=>{
  render(<AppearanceSettings/>);
  const group=screen.getByRole('group',{name:'After sign-in'});
  expect(group).toHaveTextContent('Workspace chooser');
  expect(group).toHaveTextContent('Default');
  expect(group).toHaveTextContent('Workspace overview');
  expect(group).toHaveTextContent('New');
  expect(screen.getByRole('radio',{name:/Workspace chooser/})).toBeChecked();
  fireEvent.click(screen.getByRole('radio',{name:/Workspace overview/}));
  expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).startScreen).toBe('overview');
  fireEvent.click(screen.getByRole('button',{name:'Apply Magic Dark'}));
  expect(useAppearance.getState().settings.startScreen).toBe('overview');
  fireEvent.click(screen.getByRole('radio',{name:/Workspace chooser/}));
  expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).startScreen).toBe('chooser');
 });

it('isolates starting-screen controls when account Appearance opens over existing settings',()=>{
 render(<><AppearanceSettings/><AppearanceSettings embedded/></>);
 const panels=screen.getAllByRole('group',{name:'After sign-in'});
 for(const panel of panels)expect(within(panel).getByRole('radio',{name:'Workspace chooser'})).toBeChecked();
 fireEvent.click(within(panels[1]).getByRole('radio',{name:'Workspace overview'}));
 for(const panel of panels)expect(within(panel).getByRole('radio',{name:'Workspace overview'})).toBeChecked();
 expect(useAppearance.getState().settings.startScreen).toBe('overview');
});
