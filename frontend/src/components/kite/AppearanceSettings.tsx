import {StudioDisclosure} from '../../studio/StudioDisclosure';
import {useEditionStore} from '../../studio/editionStore';
import {EditionPicker} from '../../studio/EditionPicker';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useModalLayer} from '../../hooks/useModalLayer';
import {InterfaceGuidelinesToggle} from '../InterfaceGuidelinesToggle';
import {Glyph} from '../../art/glyphs/Glyph';
import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import React, { useState, useEffect, useRef } from 'react';
import { THEME_PRESETS, FONTS, type ThemePreset } from '../../appearance/catalog';
import { useAppearance, DEFAULT_APPEARANCE, validateAppearance } from '../../appearance/store';
import {requestInterfaceModeChange} from '../../appearance/interfaceMode';
import { useStore } from '../../store/useStore';
import { MERIDIAN_ACCENT_IDS, MERIDIAN_ACCENT_LABELS } from '../../styles/meridianTheme';

const MERIDIAN_DENSITIES = [['standard','Standard'],['compact','Compact'],['roomy','Roomy']] as const;
const MERIDIAN_TABLES = [['priority','Key columns'],['scroll','Scroll all columns']] as const;
const MERIDIAN_TRADING = [['classic','Classic'],['contrast','Higher contrast']] as const;
const MERIDIAN_HOME_LAYOUTS = [['list','List'],['cards','Cards']] as const;
export function AppearanceSettings({embedded = false,focusSection='all'}: {embedded?: boolean;focusSection?:'all'|'typography'|'start-screen'} = {}) {
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const { settings, update, replace } = useAppearance();
  const startScreenGroup = React.useId();
  const base = useStore(s => s.theme);
  const setTheme = useStore(s => s.setTheme);
  const [transfer, setTransfer] = useState('');
  const [message, setMessage] = useState('');
  const previewTrigger = useRef<HTMLButtonElement | null>(null);
  const [preview, setPreview] = useState<ThemePreset | null>(null);
  const previewPanel = useRef<HTMLDivElement>(null);
  useModalLayer(!!preview, previewPanel, () => setPreview(null));
  useMobileBackLayer(!!preview,()=>setPreview(null),'appearance-preview');
  useEffect(() => { if (preview) return () => previewTrigger.current?.focus(); }, [preview]);
  const current = THEME_PRESETS.find(p => p.id === settings.preset && p.dark === (base !== 'light'));
  const choose = (p: ThemePreset) => { setTheme(p.dark ? 'dark' : 'light'); update({ preset: p.id, base: p.dark ? 'dark' : 'light', accent: '', background: 'plain' }); setPreview(null); setMessage(`${p.name} applied.`); };
  const chooseInterface = (mode:'classic'|'new') => {
    if(requestInterfaceModeChange(mode)) setMessage(`${mode === 'new' ? 'New' : 'Classic'} interface selected.`);
  };
  const isNewEmbedded = embedded && settings.interfaceMode === 'new';
  const shown = THEME_PRESETS;
  return <section className="appearance-settings" data-focus-section={focusSection} aria-label="Themes and appearance">
    {!isNewEmbedded && <header className="appearance-heading"><div><div className="appearance-eyebrow">EXPERIENCE / APPEARANCE</div><h2>Themes & appearance</h2><p>Sterling Control, Meridian, Stellar, Magic, Europe (KITE), and the default palette, each in light and dark where available. Your choice is kept across reloads.</p></div><span className="appearance-current">{current?.name ?? `Classic palette ${base}`} · selected</span></header>}
    <EditionPicker/>
    <section className="appearance-setting-group" aria-labelledby="appearance-interface-group">
      <header><h3 id="appearance-interface-group">{studio?'Workspace layout':'Choose your interface'}</h3><p>{studio?'Choose a workspace layout.':'Switch any time. Your theme and workspace data stay unchanged.'}</p></header>
      <div className="appearance-version-grid" role="group" aria-label="Interface version">
        {([
          {mode:'new',title:'New interface',description:'Focused workspaces with command search and responsive navigation.'},
          {mode:'classic',title:'Classic interface',description:'The familiar Sterling layout and navigation.'},
        ] as const).map(option=><button key={option.mode} type="button" className="appearance-version-option"
          aria-label={studio?(option.mode==='new'?'Standard layout':'Docked layout'):option.title} aria-pressed={settings.interfaceMode===option.mode}
          onClick={()=>chooseInterface(option.mode)}>
          <span className={`appearance-version-preview appearance-version-preview-${option.mode}`} aria-hidden="true">
            <i/><i/><i/><i/><i/>
          </span>
          <span className="appearance-version-copy"><strong>{studio?(option.mode==='new'?'Standard layout':'Docked layout'):option.title}</strong><small>{studio?(option.mode==='new'?'One workspace with responsive navigation.':'Arrange the native workspace panels.'):option.description}</small></span>
          <span className="appearance-version-state">{settings.interfaceMode===option.mode?'Current':'Choose'}</span>
        </button>)}
      </div>
    </section>
    <fieldset className="appearance-start-screen">
      <legend>After sign-in</legend>
      <p>Choose your starting screen. This choice saves with your account.</p>
      <div className="appearance-start-options">
        {([
          {id:'chooser',name:'Workspace chooser',badge:'Default',detail:'A simple list: Kite, Echo and Space.',icon:'workspace-switch'},
          {id:'overview',name:'Workspace overview',badge:'New',detail:'Graphical cards, illustrations and workspace guides.',icon:'home'},
        ] as const).map(option => <label key={option.id} className={`appearance-start-option${settings.startScreen === option.id ? ' is-selected' : ''}`}>
          <input type="radio" name={`workspace-start-screen-${startScreenGroup}`} value={option.id} aria-label={option.name}
            checked={settings.startScreen === option.id} onChange={() => update({startScreen:option.id})}/>
          <Glyph name={option.icon} size={24}/>
          <span><strong>{option.name}</strong><small>{option.detail}</small></span>
          <span className="appearance-start-badge">{option.badge}</span>
        </label>)}
      </div>
    </fieldset>
    <StudioDisclosure label="Current themes">
    <section className="appearance-setting-group" aria-labelledby="appearance-theme-group">
      <header><h3 id="appearance-theme-group">{studio?'Current themes':'Themes & colour'}</h3><p>{studio?'Used by the Current interface.':'Choose a base palette or apply an existing theme.'}</p></header>
      <div className="appearance-classics"><span>Classic</span>{(['light','dark','grey'] as const).map(t => <button key={t} aria-pressed={!current && base === t} onClick={() => { update({ preset: '', accent: '', base:t }); setTheme(t); }}>{t}</button>)}</div>
    <div className="appearance-grid" aria-label="Theme gallery">{shown.map(p => <article key={p.id} className="appearance-tile" style={{ background: p.bg, color: p.text, borderColor: current?.id === p.id ? p.accent : 'transparent', borderRadius: p.radius || 3 }}>
      <button className="appearance-preview" aria-label={`Preview ${p.name}`} onClick={e => { previewTrigger.current=e.currentTarget; setPreview(p); }} style={{ color:p.text, fontFamily:FONTS[p.font] }}>
        <span className="appearance-mini" style={{ background:p.surface }}><span style={{ background:p.accent }} /><span /><span /><i style={{ color:p.text }}>Aa 123</i></span>
        <strong>{p.name}</strong><small>{p.family} · {p.dark ? 'Dark' : 'Light'}</small>
      </button>
      <div className="appearance-tile-actions"><button aria-label={`Apply ${p.name}`} onClick={() => choose(p)}>{current?.id === p.id ? '✓ Selected' : 'Apply'}</button></div>
    </article>)}</div>
    </section>
    </StudioDisclosure>
    <section className="appearance-setting-group" aria-labelledby="appearance-preferences-group">
      <header><h3 id="appearance-preferences-group">{focusSection==='typography'?'Typeface':studio?'Display preferences':'Typography, motion & surfaces'}</h3><p>These presentation preferences follow the selected palette and interface.</p></header>
      <InterfaceGuidelinesToggle/>
      <div className="appearance-options">
      <label>Typeface<select aria-label="Appearance font" value={settings.font} onChange={e => update({ font:e.target.value as typeof settings.font })}>{['preset',...Object.keys(FONTS)].map(f => <option key={f}>{f}</option>)}</select><small>Uses installed fonts with local fallbacks.</small></label>
      <label>Motion<select aria-label="Appearance motion" value={settings.motion} onChange={e => update({ motion:e.target.value as typeof settings.motion })}>{['system','off','calm','expressive'].map(v => <option key={v}>{v}</option>)}</select><small>System reduced-motion preference always wins.</small></label>
      <label>{studio?'Current backdrop':'Backdrop'}<select aria-label="Appearance background" value={settings.background} onChange={e => update({ background:e.target.value as typeof settings.background })}>{['plain','glow','grid','dots'].map(v => <option key={v}>{v}</option>)}</select></label>
      <label>{studio?'Current corners':'Corners'}<select aria-label="Appearance corners" value={settings.corners} onChange={e => update({ corners:e.target.value as typeof settings.corners })}>{['preset','square','soft'].map(v => <option key={v}>{v}</option>)}</select></label>
      <label>{studio?'Current accent':'Accent'}<input aria-label="Appearance accent" type="color" value={settings.accent || current?.accent || '#2563eb'} onChange={e => update({ accent:e.target.value })} /><button onClick={() => update({ accent:'' })}>Use theme accent</button></label>
    </div>
    </section>
    <StudioDisclosure label="Current theme options">
    <section className="appearance-setting-group" aria-labelledby="appearance-meridian-group">
      <header><h3 id="appearance-meridian-group">Meridian-specific display</h3><p>These options apply when the Meridian theme is active.</p></header>
      <div className="appearance-options appearance-meridian" role="group" aria-label="Meridian options">
      <label>Density<select aria-label="Meridian density" value={settings.meridianDensity} onChange={e => update({ meridianDensity:e.target.value as typeof settings.meridianDensity })}>{MERIDIAN_DENSITIES.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select><small>Row and cell spacing in tables and lists.</small></label>
      <label>Home layout<select aria-label="Meridian home layout" value={settings.meridianHome} onChange={e => update({ meridianHome:e.target.value as typeof settings.meridianHome })}>{MERIDIAN_HOME_LAYOUTS.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select><small>One row per workspace, or cards with artwork.</small></label>
      <label>Meridian colour<select aria-label="Meridian colour" value={settings.meridianAccent} onChange={e => update({ meridianAccent:e.target.value as typeof settings.meridianAccent })}>{MERIDIAN_ACCENT_IDS.map(id => <option key={id} value={id}>{MERIDIAN_ACCENT_LABELS[id]}</option>)}</select><small>Never green, red or Kite blue or orange.</small></label>
      <label>Narrow tables<select aria-label="Meridian narrow tables" value={settings.meridianTables} onChange={e => update({ meridianTables:e.target.value as typeof settings.meridianTables })}>{MERIDIAN_TABLES.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select><small>In a narrow pane, Positions and Orders hide minor columns instead of scrolling sideways.</small></label>
      <label>Trading colours<select aria-label="Meridian trading colours" value={settings.meridianTrading} onChange={e => update({ meridianTrading:e.target.value as typeof settings.meridianTrading })}>{MERIDIAN_TRADING.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select><small>Same hues, deeper shades that are easier to read. Buy stays green and sell stays red.</small></label>
      <p className="appearance-note">{current?.id.startsWith('meridian') ? 'These apply to the Meridian theme you have selected.' : 'These apply when you select Meridian or Meridian Dark.'}</p>
    </div>
    </section>
    </StudioDisclosure>
    <section className="appearance-setting-group" aria-labelledby="appearance-transfer-group">
      <header><h3 id="appearance-transfer-group">Backup & restore appearance</h3></header>
      <details className="appearance-transfer"><summary>Save, share & restore appearance</summary><p>Export only visual preferences. Paste a saved package to import it.</p><textarea aria-label="Appearance package" value={transfer} onChange={e => setTransfer(e.target.value)} placeholder="Appearance JSON" />
      <div className="appearance-toolbar"><button onClick={() => { setTransfer(JSON.stringify({ ...settings, base },null,2)); setMessage('Appearance package ready to copy.'); }}>Export package</button><button onClick={() => { try { const next = validateAppearance(JSON.parse(transfer)); const p = THEME_PRESETS.find(x => x.id === next.preset); setTheme(p ? p.dark ? 'dark' : 'light' : next.base); replace(next); setMessage('Appearance imported.'); } catch (e) { setMessage(e instanceof Error ? e.message : 'Invalid appearance package.'); } }}>Import package</button><button onClick={() => { replace(DEFAULT_APPEARANCE); setTheme('light'); setMessage('Sterling Control light appearance restored.'); }}>Restore defaults</button></div>
    </details>
    </section>
    <p role="status" aria-live="polite" className="appearance-message">{message || 'Changes save automatically. Buy/sell colours keep their trading meaning.'}</p>
    {preview && createPortal(<div className="appearance-modal" style={{zIndex:'var(--sdl-layer-overlay)'}} role="dialog" aria-modal="true" aria-label={`${preview.name} preview`}><div ref={previewPanel} style={{ background:preview.bg,color:preview.text,borderRadius:preview.radius || 3,fontFamily:FONTS[preview.font] }}><button autoFocus aria-label="Close theme preview" onClick={() => setPreview(null)}>×</button><small>{preview.family} / {preview.dark ? 'DARK' : 'LIGHT'}</small><h2>{preview.name}</h2><p>A calmer place to make your next decision.</p><div className="appearance-sample" style={{ background:preview.surface }}><strong>NIFTY · Watchlist</strong><span style={{ color:preview.accent }}>22,520.45</span><p>Workspace preview · sample values</p><svg viewBox="0 0 300 70" aria-label="Sample chart"><path d="M0 60 L30 48 L60 55 L90 25 L120 39 L150 20 L180 35 L210 18 L240 28 L270 9 L300 17" fill="none" stroke={preview.accent} strokeWidth="3" /></svg></div><div className="appearance-toolbar"><button onClick={() => setPreview(null)}>Cancel</button><button onClick={() => choose(preview)}>Apply {preview.name}</button></div></div></div>,document.body)}
  </section>;
}
