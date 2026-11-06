import {finiteValue} from '../kite/dashboardData';
import {stellarNumber} from './StellarUI';

/** Published prices on one shared scale; never invents an absent support/target. */
export function StellarSignalLevels({entry, stop, target, trail}: {entry?:number|null; stop?:number|null; target?:number|null; trail?:number|null}) {
  const levels = [
    {label:'Entry',value:finiteValue(entry),tone:'warning'},
    {label:'Stop loss',value:finiteValue(stop),tone:'negative'},
    {label:'Trailing stop',value:finiteValue(trail),tone:'neutral'},
    {label:'Target',value:finiteValue(target),tone:'positive'},
  ];
  const known = levels.flatMap(level => level.value === null ? [] : [level.value]);
  const min = known.length ? Math.min(...known) : 0, max = known.length ? Math.max(...known) : 0;
  return <section className="st-signal-levels" aria-label="Published signal levels"><header><span className="st-index">01</span><h3>Published levels</h3><span>PRICE SCALE</span></header><div>{levels.map(level => <div className="st-level-row" key={level.label} data-tone={level.tone}><div><span>{level.label}</span><strong className="st-number">{stellarNumber(level.value)}</strong></div><div className="st-level-track" aria-hidden="true">{level.value !== null && <i style={{left:`${max > min ? 4 + (level.value - min) / (max - min) * 92 : 50}%`}}/>}</div></div>)}</div><p>Levels are supplied by the strategy. Missing levels remain unavailable.</p></section>;
}
