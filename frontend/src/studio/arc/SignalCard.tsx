import {useId,type ReactNode} from 'react';
import {ENGINE_LABEL,STATUS_LABEL,stamp,type BoardSignal} from '../../components/kite/board/boardTypes';
import {fmtPx} from '../../lib/format';
import s from './signalCard.module.css';
import {Glyph} from '../../art/glyphs/Glyph';
/** Read-only view over the existing adapter. Actions stay with their strategy owner. */
export function SignalCard({row,expanded,onExpand,onDetail,actions,chart,nowMs}:{row:BoardSignal;expanded:boolean;onExpand:()=>void;onDetail?:()=>void;actions?:ReactNode;chart?:ReactNode;nowMs:number}){
 const body=useId();
 const level=(label:string,value:number|null)=><div><dt>{label}</dt><dd aria-label={value===null?`${label}: Unavailable`:undefined}>{fmtPx(value)}</dd></div>;
 return <article className={s.card} aria-label={`${row.underlying} ${STATUS_LABEL[row.status]}`}>
  <div className={s.heading}><h3>{row.underlying}</h3><strong className={s.price}>{fmtPx(row.levels.ltp)}</strong></div>
  <div className={s.meta}><span>{row.instrument.symbol}</span><span>{row.instrument.exchange}</span>{row.instrument.optionType&&<span className={s.contract} data-type={row.instrument.optionType}>{row.instrument.optionType}</span>}<span>{row.direction==='long'?'Long':'Short'}</span><span>{row.instrument.expiry||'Expiry unavailable'}</span></div>
  <div className={s.meta}><span>{row.timeLabel||stamp(row.atMs,nowMs)}</span>{row.historical&&<span>Recorded</span>}{row.quoteAgeS!=null&&<span>Quote age {row.quoteAgeS}s</span>}</div>
  <dl className={s.levels}>{level('Entry',row.levels.entry)}{level('Stop',row.levels.stop)}{level('Target',row.levels.target)}</dl>
  {row.exitProgress&&<p className={s.note}>Exit rule: {row.exitProgress}</p>}
  {row.levels.exit!==null&&<p className={s.note}>Realised exit: {fmtPx(row.levels.exit)}</p>}
  {(row.status==='error'||row.status==='watching')&&row.reason&&<p className={s.note}>{row.reason}</p>}
  <div className={s.actions}><span className={s.status}>{STATUS_LABEL[row.status]}</span>{chart}{onDetail&&<button type="button" onClick={onDetail}>Detail</button>}<button type="button" aria-expanded={expanded} aria-controls={body} onClick={onExpand}><span className="st-sr-only">{expanded?'Collapse':'Expand'} details</span><Glyph name="kebab" size={18}/></button>{actions}</div>
  <div id={body} hidden={!expanded}><p className={s.note}>{ENGINE_LABEL[row.engine]}</p><dl className={s.levels}>{level('Trailing stop',row.levels.trail)}<div><dt>Quantity</dt><dd>{row.sizing.quantity??'—'}</dd></div><div><dt>Source timestamp</dt><dd>{stamp(row.sourceTimestampMs??row.atMs,nowMs)}</dd></div></dl></div>
 </article>;
}
