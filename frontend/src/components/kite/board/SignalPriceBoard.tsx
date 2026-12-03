import React from 'react';

type Value = string | number | null | undefined;
type Move = {points:string;tone:string};
type Props = {
  label:string; entry:Value; optionLabel:string; option:Value;
  underlyingLabel:string; underlying:Value; move:Move|null;
};
const value=(v:Value)=>v==null?'—':v;

/** Shared Apex/Vector card price presentation. No strategy or data fetching. */
export function SignalPriceBoard(p:Props){
  return <div className="apx-price-board" aria-label={p.label}>
    <dl className="apx-option-hero">
      <div className="apx-entry-anchor" data-kind="entry"><dt>Entry</dt><dd>{value(p.entry)}</dd></div>
      <div className="apx-hero-primary"><dt>{p.optionLabel}</dt><dd className="apx-current-value" data-price-kind="option"><span>{value(p.option)}</span><span className="apx-entry-delta" data-tone={p.move?.tone??'flat'} aria-label="Option points from entry">{p.move?p.move.points+' pts':'— pts'} <span>from entry</span></span></dd></div>
      <div className="apx-stock-ltp"><dt>{p.underlyingLabel}</dt><dd>{value(p.underlying)}</dd></div>
    </dl>
  </div>;
}
