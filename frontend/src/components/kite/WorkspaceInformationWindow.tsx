import React,{useCallback,useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useFocusTrap,useScrollLock} from './replay/primitives/useFocusTrap';
import {useEngineConfig} from '../../hooks/useSterlingKiteEngine';
import {useSnapbackSnapshot} from '../../hooks/useSnapback';
import {StrategyModeInfo} from './board/StrategyModeInfo';
import {StrategyGuide} from './board/StrategyGuide';
import {
  TODAY_STRATEGIES,useTodaySignalPriority,type TodaySignalStage,
} from './board/TodaySignalPriority';

type InfoSection='today'|'strategies'|'pcr';
type InfoEngine='supertrend'|'snapback'|'gamma_move'|'ema_trend'|
  'adaptive_edge'|'intraday'|'navigator'|'price_rules';
const ENGINES:readonly {id:InfoEngine;label:string}[]=[
  {id:'supertrend',label:'SuperTrend'},{id:'snapback',label:'Snapback'},
  {id:'gamma_move',label:'Gamma Unwind'},{id:'ema_trend',label:'EMA Trend'},
  {id:'adaptive_edge',label:'Adaptive Edge'},{id:'intraday',label:'Intraday'},
  {id:'navigator',label:'Navigator'},{id:'price_rules',label:'Price Rules'},
];
type OpenDetail={section?:InfoSection;engine?:InfoEngine};
type PcrDetail={status:string;explanation:string;historical:boolean};
export const openWorkspaceInformation=(detail:OpenDetail={section:'today'})=>
  window.dispatchEvent(new CustomEvent<OpenDetail>('sterling-open-information',{detail}));

const stageLabel=(stage:TodaySignalStage):string=>({
  ready:'API response received',scanning:'Scanning today',
  loading:'Loading current session',error:'Unavailable',
}[stage]);
const indicator=(stage:TodaySignalStage):string=>
  stage==='error'?'var(--k-red)':stage==='ready'?'var(--k-green)':'var(--k-orange)';

function StrategyInfoContent({engine}:{engine:InfoEngine}){
  // The queries are mounted only while the information window is open.
  // They share the existing React Query cache with the signal boards.
  const st=useEngineConfig();
  const sb=useSnapbackSnapshot(true);
  return <div className="workspace-information-detail">
    <StrategyModeInfo engine={engine} st={st.data} sb={sb.data?.config}/>
    <StrategyGuide engine={engine} inDisclosure/>
    {engine==='price_rules'&&<p>Price Rules information is read-only. Opening this window does not arm or trigger orders.</p>}
  </div>;
}

export function WorkspaceInformationWindow(){
  const [open,setOpen]=useState(false);
  const [section,setSection]=useState<InfoSection>('today');
  const [engine,setEngine]=useState<InfoEngine>('supertrend');
  const [pcr,setPcr]=useState<PcrDetail|null>(null);
  const state=useTodaySignalPriority();
  const panel=useRef<HTMLElement>(null);
  const previousFocus=useRef<HTMLElement|null>(null);
  const close=useCallback(()=>{
    setOpen(false);
    previousFocus.current?.focus();
  },[]);
  useMobileBackLayer(open,close,'workspace-information');
  useFocusTrap(panel,open,{onEscape:close});
  useScrollLock(open);
  useEffect(()=>{
    const onOpen=(event:Event)=>{
      const detail=(event as CustomEvent<OpenDetail>).detail??{};
      previousFocus.current=document.activeElement instanceof HTMLElement?document.activeElement:null;
      if(detail.section)setSection(detail.section);
      if(detail.engine)setEngine(detail.engine);
      setOpen(true);
    };
    const onPcr=(event:Event)=>setPcr((event as CustomEvent<PcrDetail|null>).detail??null);
    window.addEventListener('sterling-open-information',onOpen);
    window.addEventListener('sterling-pcr-information',onPcr);
    return()=>{
      window.removeEventListener('sterling-open-information',onOpen);
      window.removeEventListener('sterling-pcr-information',onPcr);
    };
  },[]);
  if(!open)return null;
  const failed=TODAY_STRATEGIES.filter(name=>state.stages[name]==='error');
  const responses=TODAY_STRATEGIES.filter(name=>['ready','scanning'].includes(state.stages[name])).length;
  return createPortal(<div className="workspace-information-backdrop" onMouseDown={event=>{
    if(event.target===event.currentTarget)close();
  }} style={{position:'fixed',inset:0,zIndex:100100,display:'grid',placeItems:'center',
    padding:'max(12px,env(safe-area-inset-top,0px)) 12px max(12px,env(safe-area-inset-bottom,0px))',
    background:'rgba(0,0,0,.55)'}}>
    <section ref={panel} role="dialog" aria-modal="true" tabIndex={-1}
      aria-label="KITE data and strategy information"
      style={{width:'min(760px,100%)',maxHeight:'min(88dvh,850px)',minHeight:0,
        display:'flex',flexDirection:'column',background:'var(--k-bg)',
        color:'var(--k-text)',border:'1px solid var(--k-border)',borderRadius:12,
        boxShadow:'0 16px 48px rgba(0,0,0,.3)',overflow:'hidden'}}>
      <header style={{display:'flex',alignItems:'center',gap:10,padding:'12px 15px',
        borderBottom:'1px solid var(--k-border)',flexShrink:0}}>
        <strong style={{flex:1,fontSize:14}}>Data and strategy information</strong>
        <button type="button" aria-label="Close information window" onClick={close}
          style={{width:32,height:32,border:0,borderRadius:6,background:'var(--k-surface-2)',color:'inherit',cursor:'pointer'}}>×</button>
      </header>
      <nav role="tablist" aria-label="Information sections"
        style={{display:'flex',gap:5,padding:'8px 12px',overflowX:'auto',borderBottom:'1px solid var(--k-border)',flexShrink:0}}>
        {([['today','Today & history'],['strategies','Strategies'],['pcr','PCR freshness']] as const).map(([id,label])=>
          <button key={id} type="button" role="tab" aria-selected={section===id}
            onClick={()=>setSection(id)}
            style={{border:'1px solid var(--k-border)',borderRadius:5,padding:'7px 10px',
              background:section===id?'var(--k-surface-2)':'transparent',
              color:section===id?'var(--k-brand)':'var(--k-text)',whiteSpace:'nowrap',cursor:'pointer',fontSize:12}}>
            {label}
          </button>)}
      </nav>
      <div style={{overflowY:'auto',overscrollBehavior:'contain',padding:'14px 16px',minHeight:0,fontSize:12,lineHeight:1.55}}>
        {section==='today'&&<div data-testid="today-information-details">
          <strong>IST {state.day || 'date unavailable'}</strong>
          <p role="status" style={{margin:'5px 0 12px'}}>
            {state.replay?'Replay session':`${responses}/4 API responses · ${failed.length} unavailable · ${state.olderReady?'history ready':'older history queued'}`}
          </p>
          <div style={{display:'grid',gap:8}}>
            {TODAY_STRATEGIES.map(name=><div key={name}
              style={{display:'flex',alignItems:'center',gap:9,borderBottom:'1px solid var(--k-border)',paddingBottom:7}}>
              <span aria-hidden="true" style={{width:8,height:8,borderRadius:'50%',background:indicator(state.stages[name])}}/>
              <strong style={{minWidth:120}}>{name}</strong>
              <span>{stageLabel(state.stages[name])}</span>
            </div>)}
          </div>
          <p>A response confirms that the API replied, not that a fresh scan generated a trade signal. An unavailable strategy does not block independent historical reads once all current-day requests have finished or failed.</p>
          {failed.length>0&&<p role="alert" style={{color:'var(--k-red)'}}>Unavailable: {failed.join(', ')}. Review the scan and API diagnostics.</p>}
        </div>}
        {section==='strategies'&&<>
          <div style={{display:'flex',gap:5,flexWrap:'wrap',marginBottom:12}} role="group" aria-label="Strategies">
            {ENGINES.map(item=><button key={item.id} type="button" aria-pressed={engine===item.id}
              onClick={()=>setEngine(item.id)} style={{border:'1px solid var(--k-border)',
                borderRadius:5,padding:'6px 9px',background:engine===item.id?'var(--k-surface-2)':'transparent',
                color:engine===item.id?'var(--k-brand)':'var(--k-text)',cursor:'pointer',fontSize:11}}>
              {item.label}
            </button>)}
          </div>
          <StrategyInfoContent key={engine} engine={engine}/>
        </>}
        {section==='pcr'&&<div data-testid="pcr-information-details">
          <strong>PCR data freshness</strong>
          {pcr?<><p style={{color:pcr.historical?'var(--k-orange)':'var(--k-text)'}}>{pcr.status}</p>
            <p>{pcr.explanation}</p></>
            :<p>PCR Desk data status is not loaded in this workspace. Open PCR Desk to retrieve its current observation before interpreting readings as live.</p>}
          <p>Historical snapshots and market-closed observations are not live PCR data. The tables retain their actual timestamps and source indicators.</p>
        </div>}
      </div>
    </section>
  </div>,document.body);
}
