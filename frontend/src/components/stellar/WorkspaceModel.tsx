import '../../styles/workspaceModels.css';
import {useIcons8Experience} from '../../store/useIcons8Experience';
import {useRef,useState,type PointerEvent} from 'react';
import {ClayView} from '../../art/clay/ClayView';
import {kiteDashboard} from '../../art/clay/scenes/kite/dashboard';
import {radioPlayer} from '../../art/clay/scenes/radio/player';
import {tvCouch} from '../../art/clay/scenes/tv/couch';
import {Glyph} from '../../art/glyphs/Glyph';
import {WORKSPACE_GLYPHS,type Workspace} from '../workspaces/workspaceCatalog';

const scenes={kite:kiteDashboard,radio:radioPlayer,tv:tvCouch};
const journeys:Record<Workspace,Array<{name:string;detail:string}>>={
 kite:[{name:'Observe',detail:'Read the market, data freshness and strategy signals. A signal is research, not an order.'},{name:'Review',detail:'Check the account, instrument, size, margin and risk before any trading action.'},{name:'Authorize',detail:'Server-side permissions, safety controls and release checks decide whether an order may be submitted.'},{name:'Track',detail:'Follow broker acknowledgements, fills and positions. An unknown result needs reconciliation, not another submission.'}],
 radio:[{name:'Explore',detail:'Choose a place on the map or search for a station. Missing location data is shown explicitly.'},{name:'Choose',detail:'Browse regions, languages and categories. Selecting a place does not start audio.'},{name:'Listen',detail:'Start a station explicitly. The mini-player stays available while you browse.'},{name:'Keep',detail:'Use your library, recent stations and related picks to return to what you enjoy.'}],
 tv:[{name:'Explore',detail:'Open Explore from the header or TV sections. Choose a place without starting playback.'},{name:'Choose',detail:'Expand supplied state or region groups, filter channels and enlarge the results panel.'},{name:'Watch',detail:'Choose a channel explicitly. Source availability can vary; a catalogue entry does not guarantee a working stream.'},{name:'Return',detail:'Keep browsing with the mini-player and return to your saved content or recent channels.'}],
};

/** Illustrative only: no metrics, broker calls or trading authority. */
export function WorkspaceModel({workspace}:{workspace:Workspace}){
 const illustrations=useIcons8Experience(s=>s.options.enabled&&s.options.illustrations);
 const [active,setActive]=useState(false);
 const ref=useRef<HTMLDivElement>(null);
 const reset=()=>{
  setActive(false);
  ref.current?.style.setProperty('--model-x','0deg');
  ref.current?.style.setProperty('--model-y','0deg');
 };
 const move=(event:PointerEvent<HTMLDivElement>)=>{
  if(event.pointerType==='touch'||matchMedia('(prefers-reduced-motion: reduce)').matches||document.documentElement.dataset.appearanceMotion==='off')return;
  const bounds=event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty('--model-x',`${-(event.clientY-bounds.top-bounds.height/2)/bounds.height*7}deg`);
  event.currentTarget.style.setProperty('--model-y',`${(event.clientX-bounds.left-bounds.width/2)/bounds.width*9}deg`);
 };
 const fallback=<span className="st-model-fallback"><Glyph name={WORKSPACE_GLYPHS[workspace]} size={54}/></span>;
 return <div ref={ref} className={`st-workspace-art st-workspace-art-${workspace} st-workspace-model`}
  aria-hidden="true" onPointerEnter={()=>setActive(true)} onPointerMove={move} onPointerLeave={reset}>
  <div className="st-model-platform"/>
  <div className="st-model-object">
   {illustrations?<ClayView scene={scenes[workspace]} size={164} still={!active} fallback={fallback}/>:fallback}
  </div>
 </div>;
}

export function WorkspaceJourney({workspace}:{workspace:Workspace}){
 const [step,setStep]=useState(0);
 const items=journeys[workspace];
 return <details className="st-workspace-journey">
  <summary>How it works<Glyph name="chevron-down" size={14}/></summary>
  <div className="st-journey-steps" role="group" aria-label={`${workspace==='kite'?'Kite':workspace==='radio'?'Echo':'Space'} workflow`}>
   {items.map((item,i)=><button type="button" key={item.name} aria-pressed={step===i} onClick={()=>setStep(i)}>{item.name}</button>)}
  </div>
  <p className="st-journey-detail" role="status">{items[step].detail}</p>
 </details>;
}
