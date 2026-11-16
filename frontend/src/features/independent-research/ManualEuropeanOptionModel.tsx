import {useState} from 'react';
import {estimateEuropeanIv,parseModelDecimal,valueEuropeanOption,
  type EuropeanValuation,type ImpliedValuation,type ModelResult} from './europeanOptionModel';

type Field='spot'|'strike'|'days'|'rate'|'yieldRate'|'volatility'|'premium';
type Display={kind:'volatility';valuation:EuropeanValuation}|{kind:'premium';valuation:ImpliedValuation};
const LABELS:Record<Field,string>={
  spot:'Model spot price (₹/unit)',strike:'Model strike (₹)',days:'Remaining calendar days',
  rate:'Annual continuously compounded rate (%)',yieldRate:'Annual continuous yield (%)',
  volatility:'Annual volatility (%)',premium:'Manual option premium (₹/unit)',
};
const BASE_FIELDS:Field[]=['spot','strike','days','rate','yieldRate'];
const fmt=(v:number)=>new Intl.NumberFormat('en-IN',{maximumSignificantDigits:10}).format(v===0?0:v);

/** Pure, account-local manual model. No broker/engine/storage dependencies.
 * Assumptions stay separate from payoff-leg identity and configuration exports.
 */
export function ManualEuropeanOptionModel(){
  const [right,setRight]=useState<'call'|'put'|''>('');
  const [basis,setBasis]=useState<'volatility'|'premium'>('volatility');
  const [draft,setDraft]=useState<Record<Field,string>>({spot:'',strike:'',days:'',rate:'',yieldRate:'',volatility:'',premium:''});
  const [outcome,setOutcome]=useState<ModelResult<Display>|null>(null);
  const edit=(field:Field,text:string)=>{setDraft(old=>({...old,[field]:text}));setOutcome(null);};
  const calculate=()=>{
    const fields=[...BASE_FIELDS,basis] as Field[];
    const numbers=Object.fromEntries(fields.map(field=>[field,parseModelDecimal(draft[field])]));
    if(!right||fields.some(field=>numbers[field]===null)){
      setOutcome({ok:false,error:'Choose call/put and enter every required assumption as a plain decimal with at most eight places. No missing value or zero is inferred.'});return;
    }
    const input={right,spot:numbers.spot!,strike:numbers.strike!,days:numbers.days!,
      rate:numbers.rate!/100,yieldRate:numbers.yieldRate!/100};
    if(basis==='volatility'){
      const result=valueEuropeanOption(input,numbers.volatility!/100);
      setOutcome(result.ok?{ok:true,value:{kind:'volatility',valuation:result.value}}:result);
    }else{
      const result=estimateEuropeanIv(input,numbers.premium!);
      setOutcome(result.ok?{ok:true,value:{kind:'premium',valuation:result.value}}:result);
    }
  };
  const display=outcome?.ok?outcome.value:null;
  const value=display?.valuation;
  const iv=display?.kind==='premium'?display.valuation:null;
  return <details className="independent-payoff-model">
    <summary>Manual European option valuation, Greeks and IV</summary>
    <p>Enter separate assumptions for one long option unit. Lot sizes and short-position signs are not applied. These inputs are separate from payoff legs and payoff JSON exports.</p>
    <p>European exercise, constant volatility, continuous rate/yield and ACT/365 fixed:
      time = entered calendar days /365. These assumptions do not verify a listed contract or settlement rules.</p>
    <div className="independent-payoff-model-fields">
      <label>Model option type
        <select aria-label="Model option type" value={right} onChange={event=>{
          setRight(event.target.value as 'call'|'put'|'');setOutcome(null);
        }}>
          <option value="">Choose call or put</option><option value="call">Call</option><option value="put">Put</option>
        </select>
      </label>
      <label>Model input basis
        <select aria-label="Model input basis" value={basis} onChange={event=>{
          setBasis(event.target.value as 'volatility'|'premium');setOutcome(null);
        }}>
          <option value="volatility">Entered volatility → price and Greeks</option>
          <option value="premium">Entered premium → estimated IV and Greeks</option>
        </select>
      </label>
      {[...BASE_FIELDS,basis].map(field=><label key={field}>{LABELS[field as Field]}
        <input aria-label={LABELS[field as Field]} inputMode="decimal" maxLength={64}
          value={draft[field as Field]} onChange={event=>edit(field as Field,event.target.value)}/>
      </label>)}
    </div>
    <p>Spot/strike ₹0.01–₹100,000,000; days 0.000001–3650; annual rate/yield −100%–100%; volatility 0.01%–500%. Enter zero rates/yield explicitly when intended.</p>
    <button type="button" onClick={calculate}>Calculate manual model</button>
    {outcome&&!outcome.ok&&<p role="alert">{outcome.error}</p>}
    {value&&<section aria-label="Manual model results" className="independent-payoff-model-results" aria-live="polite">
      <p><strong>Model-derived · manual, unverified assumptions</strong></p>
      <dl>
        <div><dt>{iv?'Estimated annual IV (%)':'Entered annual volatility (%)'}</dt><dd>{fmt(value.annualVolatility*100)}</dd></div>
        <div><dt>Model option value (₹/unit)</dt><dd>{fmt(value.priceInr)}</dd></div>
        <div><dt>Delta (per ₹1 spot move)</dt><dd>{fmt(value.delta)}</dd></div>
        <div><dt>Gamma (delta per ₹1 spot move)</dt><dd>{fmt(value.gamma)}</dd></div>
        <div><dt>Vega (₹ per 1 percentage point volatility)</dt><dd>{fmt(value.vegaInrPerVolPoint)}</dd></div>
        <div><dt>Theta (₹ per calendar day)</dt><dd>{fmt(value.thetaInrPerCalendarDay)}</dd></div>
        <div><dt>Rho (₹ per 1 percentage point rate)</dt><dd>{fmt(value.rhoInrPerRatePoint)}</dd></div>
        <div><dt>Numerical price tolerance (₹)</dt><dd>{fmt(value.numericalPriceToleranceInr)}</dd></div>
        {iv&&<>
          <div><dt>IV premium residual (₹)</dt><dd>{fmt(iv.residualInr)}</dd></div>
          <div><dt>Estimated numerical IV resolution (percentage points)</dt><dd>{fmt(iv.numericalIvUncertainty*100)}</dd></div>
        </>}
      </dl>
      <p>Numerical tolerance describes calculation resolution, not market confidence or assumption accuracy.</p>
    </section>}
    <p>Research model only. It supplies no broker observations, verified market IV, execution Greeks or margin.
      Transaction costs, discrete dividends, early exercise, physical settlement and changing volatility/rates are outside this model.</p>
  </details>;
}
