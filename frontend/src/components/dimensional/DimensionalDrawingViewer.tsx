import {useCallback,useEffect,useLayoutEffect,useMemo,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {useAppearance} from '../../appearance/store';
import {useModalLayer} from '../../hooks/useModalLayer';
import {WorkspaceChooser} from '../WorkspaceChooser';
import {THEME_PRESETS,FONTS} from '../../appearance/catalog';
import {InterfaceGuidelinesToggle} from '../InterfaceGuidelinesToggle';
import {DRAWING_DURATION,applyDrawingFrame,drawingHtml,drawingValue,measureDrawing,renderDrawing,type DrawingSpec} from '../../utils/dimensionalDrawing';
import '../../styles/dimensionalDrawing.css';

type Subject='card'|'setting'|'theme'|'selector';
const subjects={card:{id:'UI-CARD-001',title:'Workspace card',source:'frontend/src/components/WorkspaceChooser.tsx'},
  setting:{id:'UI-SETTINGS-001',title:'Settings control',source:'frontend/src/components/InterfaceGuidelinesToggle.tsx'},
  theme:{id:'UI-THEME-001',title:'Theme preview card',source:'frontend/src/components/kite/AppearanceSettings.tsx'},
  selector:{id:'UI-ELEMENT-001',title:'Selected component',source:'[TBD] · DOM selection'}};
const variableNames:Record<string,string>={W:'Width',H:'Height',S1:'Padding top',S2:'Padding right',S3:'Padding bottom',S4:'Padding left',G:'Row gap',B:'Uniform border',R1:'Outer radius',R2:'Inner radius: max(0, R1 − B)',X:'Shadow X',Y:'Shadow Y',BL:'Shadow blur',SP:'Shadow spread',E1:'Top envelope',E2:'Side envelope',E3:'Bottom envelope',V1:'Viewport keep-out'};

export default function DimensionalDrawingViewer({onClose}:{onClose:()=>void}) {
  const panel=useRef<HTMLDivElement>(null),specimen=useRef<HTMLDivElement>(null),sheet=useRef<HTMLDivElement>(null);
  const selectorInput=useRef<HTMLInputElement>(null);
  useModalLayer(true,panel,onClose);
  const appearance=useAppearance(s=>s.settings);
  const referenceTheme=THEME_PRESETS.find(p=>p.id===appearance.preset)??THEME_PRESETS.find(p=>p.dark===(appearance.base==='dark'))??THEME_PRESETS[0];
  const [subject,setSubject]=useState<Subject>('card'),[selector,setSelector]=useState(''),[appliedSelector,setAppliedSelector]=useState('');
  const [spec,setSpec]=useState<DrawingSpec|null>(null),[error,setError]=useState(''),[zoom,setZoom]=useState(1);
  const [time,setTime]=useState(DRAWING_DURATION),[playing,setPlaying]=useState(false);
  const [reduced,setReduced]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [notice,setNotice]=useState('');
  const frame=useRef(0),focusSelector=useRef(false);
  const measure=useCallback(()=>{
    try {
      let element:HTMLElement|null;
      if(subject==='selector') {
        if(!appliedSelector.trim())throw new Error('Enter a CSS selector for a rendered component.');
        element=document.querySelector<HTMLElement>(appliedSelector);
        if(element?.closest('.dd-overlay'))throw new Error('Choose an application component outside this viewer.');
      } else if(subject==='theme') element=[...document.querySelectorAll<HTMLElement>('.appearance-grid .appearance-tile')].find(node=>!node.closest('.dd-specimen'))??specimen.current?.querySelector<HTMLElement>('.appearance-tile')??null;
      else element=specimen.current?.querySelector<HTMLElement>(subject==='card'?'.chooser-option':'.interface-guidelines-setting')??null;
      if(!element)throw new Error('No component matches. Check the selector and measure again.');
      const source=subject==='theme'&&element.closest('.dd-specimen')?'frontend/src/components/dimensional/DimensionalDrawingViewer.tsx':subjects[subject].source;
      setSpec(measureDrawing(element,{...subjects[subject],source,theme:appearance.preset||appearance.base}));
      setError('');focusSelector.current=false;setTime(DRAWING_DURATION);setPlaying(false);
    } catch(reason){setSpec(null);setPlaying(false);setError(reason instanceof DOMException&&reason.name==='SyntaxError'?'Invalid CSS selector. Check its syntax and measure again.':reason instanceof Error?reason.message:'Measurements unavailable. Choose another component.');if(focusSelector.current)selectorInput.current?.focus();focusSelector.current=false;}
  },[subject,appliedSelector,appearance]);
  useLayoutEffect(()=>{
    const refresh=()=>{cancelAnimationFrame(frame.current);frame.current=requestAnimationFrame(measure);};
    refresh();
    let alive=true;
    void document.fonts?.ready.then(()=>{if(alive)refresh();});
    const observer=new ResizeObserver(refresh);
    if(specimen.current)observer.observe(specimen.current);
    window.addEventListener('resize',refresh);
    return()=>{alive=false;cancelAnimationFrame(frame.current);observer.disconnect();window.removeEventListener('resize',refresh);};
  },[measure]);
  useEffect(()=>{
    const query=window.matchMedia('(prefers-reduced-motion: reduce)');
    const update=()=>{setReduced(query.matches);if(query.matches){setPlaying(false);setTime(DRAWING_DURATION);}};
    query.addEventListener('change',update);return()=>query.removeEventListener('change',update);
  },[]);
  const markup=useMemo(()=>spec?renderDrawing(spec):'',[spec]);
  useLayoutEffect(()=>{const svg=sheet.current?.querySelector('svg');if(svg)applyDrawingFrame(svg,time);},[markup,time]);
  useEffect(()=>{
    if(!playing||reduced)return;
    const start=performance.now()-time*1000;
    let animation=0;
    const step=(now:number)=>{const elapsed=Math.min(DRAWING_DURATION,(now-start)/1000);setTime(elapsed);if(elapsed<DRAWING_DURATION)animation=requestAnimationFrame(step);else setPlaying(false);};
    animation=requestAnimationFrame(step);return()=>cancelAnimationFrame(animation);
    // The running clock owns frames until pause, seek, subject change or close.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[playing,reduced]);
  const download=(format:'svg'|'html'|'json')=>{
    if(!spec)return;
    const content=format==='svg'?renderDrawing(spec):format==='html'?drawingHtml(spec):JSON.stringify(spec,null,2);
    const type=format==='svg'?'image/svg+xml':format==='html'?'text/html':'application/json';
    const url=URL.createObjectURL(new Blob([content],{type}));
    const link=document.createElement('a');link.href=url;link.download=`${spec.id.toLowerCase()}.${format}`;
    link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);setNotice(`${format.toUpperCase()} drawing exported.`);
  };
  return createPortal(<><div className="dd-overlay">
    <div ref={panel} role="dialog" aria-modal="true" aria-labelledby="dd-viewer-title" tabIndex={-1} className="dd-viewer">
      <header className="dd-toolbar"><div><p className="dd-kicker">COMPONENT ARCHITECTURE</p><h2 id="dd-viewer-title">Dimensional drawings</h2></div><button type="button" aria-label="Close dimensional drawings" onClick={onClose}>Close ×</button></header>
      <p className="dd-intro">Generate a measured technical sheet from a rendered component. Content becomes slots; unknowns stay [TBD]. Your theme stays unchanged.</p>
      <div className="dd-controls">
        <label>Component<select name="drawing-component" value={subject} onChange={event=>setSubject(event.target.value as Subject)}>
          <option value="card">Workspace card</option><option value="setting">Settings control</option><option value="theme">Theme preview card</option><option value="selector">Choose by CSS selector</option>
        </select></label>
        {subject==='selector'&&<form onSubmit={event=>{event.preventDefault();focusSelector.current=true;setAppliedSelector(selector);if(selector===appliedSelector)measure();}}>
          <label>CSS selector<input ref={selectorInput} name="drawing-selector" autoComplete="off" spellCheck={false} value={selector} aria-describedby={error?'dd-error':undefined} onChange={event=>setSelector(event.target.value)} placeholder=".appearance-tile…"/></label>
          <button type="submit">Measure selector</button>
        </form>}
        <button type="button" onClick={measure}>Refresh measurements</button>
        <div className="dd-export"><button type="button" disabled={!spec} onClick={()=>download('svg')}>Export SVG</button><button type="button" disabled={!spec} onClick={()=>download('html')}>Export HTML + motion</button><button type="button" disabled={!spec} onClick={()=>download('json')}>Export measurements</button></div>
      </div>
      {error&&<p role="alert" id="dd-error" className="dd-error">{error}</p>}
      <div className="dd-playback" role="group" aria-label="Drawing playback">
        <button type="button" disabled={!spec||reduced} onClick={()=>{if(!playing&&time>=DRAWING_DURATION)setTime(0);setPlaying(!playing);}}>{playing?'Pause animation':'Play 11 s animation'}</button>
        <label>Animation time<input name="drawing-time" type="range" min="0" max={DRAWING_DURATION} step="0.05" value={time} onChange={event=>{setPlaying(false);setTime(Number(event.target.value));}}/></label>
        <output aria-label="Current animation time">{new Intl.NumberFormat(undefined,{maximumFractionDigits:1}).format(time)} / {DRAWING_DURATION} s</output>
        <button type="button" onClick={()=>setZoom(z=>Math.max(.5,z-.25))} aria-label="Zoom out drawing">−</button><button type="button" onClick={()=>setZoom(1)}>Fit sheet</button><button type="button" onClick={()=>setZoom(z=>Math.min(3,z+.25))} aria-label="Zoom in drawing">+</button>
      </div>
      {reduced&&<p className="dd-motion-note" role="status">Reduced motion is on. Use the time slider to inspect individual frames.</p>}
      <div className="dd-scroll" role="region" tabIndex={0} aria-label="Dimensional drawing sheet. Scroll to inspect the sheet."><div ref={sheet} className="dd-sheet-host" style={{width:`${zoom*100}%`}} dangerouslySetInnerHTML={{__html:markup}}/></div>
      {spec&&<details className="dd-values"><summary>Measured variables & source</summary><p><code>{spec.source}</code> · {spec.theme} · {spec.viewport} CSS px viewport</p><table><caption>Measured architecture in CSS pixels</caption><thead><tr><th scope="col">Code</th><th scope="col">Variable</th><th scope="col">Value</th></tr></thead><tbody>{Object.entries(spec.values).map(([code,value])=><tr key={code}><th scope="row">{code}</th><td>{variableNames[code]}</td><td>{drawingValue(value)}</td></tr>)}</tbody></table></details>}
      <footer className="dd-footer"><p role="status" aria-live="polite">{notice||'Reference specimens use the active theme. Layer separation and viewport keep-out are schematic.'}</p><a href="https://github.com/enesozturk/dimensional-drawing" target="_blank" rel="noreferrer">Inspired by dimensional-drawing ↗</a></footer>
    </div>
  </div>
      <div ref={specimen} className="dd-specimen" aria-hidden="true" inert>
        <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false} onSelect={()=>{}} onAdmin={()=>{}}/>
        <InterfaceGuidelinesToggle/>
        {/* Keep an inert theme reference when the profile overlay opens without settings mounted. */}
        <div className="appearance-settings" style={{width:190}}>
          <div className="appearance-grid" style={{gridTemplateColumns:'minmax(0, 1fr)',maxHeight:'none',overflow:'visible'}}>
            <article className="appearance-tile" style={{background:referenceTheme.bg,color:referenceTheme.text,borderColor:'transparent',borderRadius:referenceTheme.radius||3}}>
              <button type="button" className="appearance-preview" style={{color:referenceTheme.text,fontFamily:FONTS[referenceTheme.font]}}>
                <span className="appearance-mini" style={{background:referenceTheme.surface}}><span style={{background:referenceTheme.accent}}/><span/><span/><i style={{color:referenceTheme.accent}}>Aa 123</i></span>
                <strong>{referenceTheme.name}</strong><small>{referenceTheme.family} · {referenceTheme.dark?'Dark':'Light'}</small>
              </button>
              <div className="appearance-tile-actions"><button type="button">Apply</button><button type="button">☆</button></div>
            </article>
          </div>
        </div>
      </div>
  </>,document.body);
}
