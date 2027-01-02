import type { ReactNode } from 'react'
import './preview.css'

type Content = ReactNode
export type Navigation = Readonly<{
  id: string
  label: string
  icon: Content
  active: boolean
  badge?: Content
  ariaExpanded?: boolean
  onOpen: () => void
}>
type FrameProps = Readonly<{
  workspace: 'ARC' | 'Space' | 'Echo'
  tone: 'light' | 'dark'
  title: string
  brand: Content
  workspaces: Content
  tools: Content
  status: Content
  pageActions: Content
  primary: readonly Navigation[]
  secondary: readonly Navigation[]
  mobile: readonly Navigation[]
  player?: Content
  children: Content
}>

function entry(item: Navigation) {
  return <button key={item.id} type="button" aria-label={item.label}
    className={item.active ? 'black' : undefined}
    aria-current={item.active ? 'page' : undefined}
    aria-expanded={item.ariaExpanded}
    onClick={item.onOpen}>
    <span className="su-dock-icon">{item.icon}{item.badge}</span><span>{item.label}</span>
  </button>
}

/** Shared chrome also supports the application's stable content owner. */
export function PreviewHeader(p:{brand:Content;workspaces:Content;tools:Content}) {
 return <header>{p.brand}<div className="switch" role="group" aria-label="Workspaces">{p.workspaces}</div><div className="tools">{p.tools}</div></header>
}
export function PreviewNavigation(p:{workspace:'ARC'|'Space'|'Echo';primary:readonly Navigation[];secondary:readonly Navigation[];header?:Content;search?:Content;footer?:Content;width?:number}) {
 return <aside aria-label="Workspace navigation" className={p.footer||p.header||p.search?'has-dock-footer':undefined} style={p.width?{width:`${p.width}px`,flexBasis:`${p.width}px`}:undefined}>{p.header&&<div className="arc-left-nav-header">{p.header}</div>}{p.search&&<div className="arc-left-nav-search">{p.search}</div>}<div className="arc-left-nav-scroll">{p.primary.length>0&&<small>{{ARC:'TRADING',Space:'WATCH',Echo:'LISTEN'}[p.workspace]}</small>}{p.primary.map(entry)}{p.secondary.length>0&&<small>TOOLS</small>}{p.secondary.map(entry)}</div>{p.footer&&<div className="arc-left-nav-footer">{p.footer}</div>}</aside>
}
export function PreviewDock({items,statusTray,statusOpen,pnlSlot}:{items:readonly Navigation[];statusTray?:Content;statusOpen?:boolean;pnlSlot?:Content}) {
 return <div className="su-dock-shell" data-status-open={statusOpen?'true':undefined}>
   <div className="su-dock-bar">
     <nav className="dock" aria-label="Mobile navigation">{items.map(entry)}</nav>
     {pnlSlot&&<div className="su-dock-pnl">{pnlSlot}</div>}
   </div>
   {statusTray}
 </div>
}

/** Supply only visible, permitted destinations from the current workspace. */
export function PreviewLayout(p: FrameProps) {
  return <div data-studio-preview="v1" data-tone={p.tone} data-workspace={p.workspace}>
    <header>
      {p.brand}
      <div className="switch" role="group" aria-label="Workspaces">{p.workspaces}</div>
      <div className="tools">{p.tools}</div>
    </header>
    <div className="layout">
      <aside aria-label="Workspace navigation">
        <small>{{ARC:'TRADING',Space:'WATCH',Echo:'LISTEN'}[p.workspace]}</small>
        {p.primary.map(entry)}
        {p.secondary.length > 0 && <small>TOOLS</small>}
        {p.secondary.map(entry)}
      </aside>
      <main tabIndex={-1} id="sterling-main">
        <div className="row">
          <div><div className="over">{p.workspace} · Studio</div><h1>{p.title}</h1></div>
          {p.pageActions}
        </div>
        {p.status}
        <div className="gap" />
        {p.children}
      </main>
    </div>
    <nav className="dock" aria-label="Mobile navigation">{p.mobile.map(entry)}</nav>
    {p.player}
  </div>
}

type Metric = Readonly<{ label: string; value: Content; open: () => void }>
type OverviewProps = Readonly<{
  metricsOnly?: boolean
  funds: Metric
  used: Metric['value']
  balance: Metric['value']
  balanceLabel?: string
  day: Metric
  dayIcon: Content
  sparkline: Content
  holdings: Metric
  holdingsIcon: Content
  holdingsSummary: Content
  portfolio: Content
  watchlist: Content
  signals: Content
}>

function Wallet() {
  return <svg width="82" height="70" viewBox="0 0 100 90" aria-hidden="true">
    <g transform="rotate(-12 50 45)">
      <rect x="13" y="11" width="72" height="55" rx="12" fill="#8bb52a"/>
      <rect x="24" y="14" width="53" height="35" rx="5" fill="white"/>
      <rect x="9" y="24" width="80" height="58" rx="15" fill="#192321"/>
      <path d="M20 34H74" stroke="#71827c" strokeDasharray="4 3"/>
      <rect x="61" y="43" width="35" height="23" rx="9" fill="#fbfff6"/>
      <circle cx="72" cy="54" r="4"/>
    </g>
  </svg>
}

export function ArcOverview(p: OverviewProps) {
  return <>
    <div className="three">
      <button type="button" className="hero lime" onClick={p.funds.open}>
        <span className="row"><span>{p.funds.label}<span className="big" style={{display:'block'}}>{p.funds.value}</span></span><Wallet/></span>
        <span className="inset"><span><small>Used margin</small>{p.used}</span><span><small>{p.balanceLabel||'Total balance'}</small>{p.balance}</span></span>
      </button>
      <button type="button" className="hero sky" onClick={p.day.open}>
        <span className="row">{p.day.label}<span className="tile inset">{p.dayIcon}</span></span>
        <span className="big">{p.day.value}</span>{p.sparkline}
      </button>
      <button type="button" className="hero peach" onClick={p.holdings.open}>
        <span className="row">{p.holdings.label}<span className="tile inset">{p.holdingsIcon}</span></span>
        <span className="big">{p.holdings.value}</span><small>{p.holdingsSummary}</small>
      </button>
    </div>
    {!p.metricsOnly && <><div className="grid">
      <section className="card">{p.portfolio}</section>
      <section className="card">{p.watchlist}</section>
    </div>
    <div className="gap"/>
    <section className="card">{p.signals}</section></>}
  </>
}

type Rail = Readonly<{id:string; title:string; actions?: Content; cards:Content}>
function Rails({items}:{items:readonly Rail[]}) {
  return <>{items.map(r=><section key={r.id} className="gap" aria-label={r.title}>
    <div className="row"><h2>{r.title}</h2>{r.actions}</div>
    <div className="rail gap">{r.cards}</div>
  </section>)}</>
}
export function SpaceDiscovery(p:{art:Content; meta:Content; title:string; controls:Content; filters:Content; rails:readonly Rail[]}) {
  return <>
    <section className="cinema">
      <div className="art">{p.art}</div>
      <div><b>{p.meta}</b><h2 style={{fontSize:'clamp(34px,5cqw,72px)',lineHeight:1.13}}>{p.title}</h2>
      <div className="gap"/>{p.controls}</div>
    </section>
    <div className="gap"/>{p.filters}<Rails items={p.rails}/>
  </>
}
export function EchoDiscovery(p:{featured:Content; local:Content; rails:readonly Rail[]}) {
  return <><div className="pair">{p.featured}{p.local}</div><Rails items={p.rails}/></>
}
