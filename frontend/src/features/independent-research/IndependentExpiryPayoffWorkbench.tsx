import {useMemo,useState} from 'react';
import {
  analyzeExpiryPayoff,expiryPayoffAt,expiryPayoffSamples,
  formatExpiryScenarioPrice,parseManualInrAmount,
  type PayoffLeg,type OptionRight,type PositionSide,
} from './expiryPayoff';
import {evaluateExpiryScenarioGrid,parseScenarioPrices} from './scenarioGrid';
import {buildPercentageStress} from './percentageStress';
import {PAYOFF_TEMPLATES,payoffTemplateLegs,type PayoffTemplateId} from './payoffTemplates';
import {exportResearchConfiguration,parseResearchConfiguration} from './researchConfiguration';
import {ManualEuropeanOptionModel} from './ManualEuropeanOptionModel';
import './expiryPayoff.css';

type Draft={
  id:string;right:OptionRight;side:PositionSide;
  strike:string;premiumPerUnit:string;contracts:string;
  unitsPerContract:string;entryFeeInr:string;
};
const newDraft=(id:number):Draft=>({
  id:'leg-'+id,right:'call',side:'long',strike:'',premiumPerUnit:'',
  contracts:'',unitsPerContract:'',entryFeeInr:'',
});
const FIELD_NAMES:readonly (keyof Pick<Draft,'strike'|'premiumPerUnit'|'contracts'|'unitsPerContract'|'entryFeeInr'>)[]=[
  'strike','premiumPerUnit','contracts','unitsPerContract','entryFeeInr',
];
function numeric(input:string):number{
  return parseManualInrAmount(input)??Number.NaN;
}
const toLeg=(draft:Draft):PayoffLeg=>({
  id:draft.id,right:draft.right,side:draft.side,
  strike:numeric(draft.strike),
  premiumPerUnit:numeric(draft.premiumPerUnit),
  contracts:numeric(draft.contracts),
  unitsPerContract:numeric(draft.unitsPerContract),
  entryFeeInr:numeric(draft.entryFeeInr),
});
const inr=(number:number)=>new Intl.NumberFormat('en-IN',{
  style:'currency',currency:'INR',minimumFractionDigits:2,
  // Do not display a real sub-paise profit/loss or break-even as ₹0.00.
  maximumFractionDigits:number===Math.round(number*100)/100?2:12,
}).format(number);
const plain=(number:number)=>new Intl.NumberFormat('en-IN',{maximumFractionDigits:4}).format(number);

/** Original Sterling Phase 2 research surface.
 * The model stays independent: no broker reads/writes or order-ticket mounting.
 * The authenticated Extended research shell may host it without supplying market data.
 */
export function IndependentExpiryPayoffWorkbench(){
  const [drafts,setDrafts]=useState<Draft[]>(()=>[newDraft(1)]);
  const [nextId,setNextId]=useState(2);
  const [templateChoice,setTemplateChoice]=useState<PayoffTemplateId>('call-vertical');
  const [confirmReplace,setConfirmReplace]=useState(false);
  const [underlying,setUnderlying]=useState('');
  const [expiryDate,setExpiryDate]=useState('');
  const [scenarioPrice,setScenarioPrice]=useState('');
  const [scenarioPrices,setScenarioPrices]=useState('');
  const [stressReference,setStressReference]=useState('');
  const [stressChanges,setStressChanges]=useState('');
  const [confirmStress,setConfirmStress]=useState(false);
  const [stressStatus,setStressStatus]=useState('');
  const [rangeMax,setRangeMax]=useState('');
  const [showMethod,setShowMethod]=useState(false);
  const [configurationText,setConfigurationText]=useState('');
  const [configurationStatus,setConfigurationStatus]=useState('');
  const [confirmImport,setConfirmImport]=useState(false);
  const validUnderlying=/^(?=.*[A-Z0-9])[A-Z0-9 .&_/-]{1,50}$/.test(underlying);
  const validExpiry=/^\d{4}-\d{2}-\d{2}$/.test(expiryDate)&&
    Number.isFinite(Date.parse(expiryDate+'T00:00:00Z'))&&
    new Date(expiryDate+'T00:00:00Z').toISOString().slice(0,10)===expiryDate;
  const filled=validUnderlying&&validExpiry&&
    drafts.every(draft=>FIELD_NAMES.every(field=>draft[field].trim()!==''));
  const legs=useMemo(()=>drafts.map(toLeg),[drafts]);
  const analysis=useMemo(()=>filled?analyzeExpiryPayoff(legs):null,[filled,legs]);
  const result=analysis?.ok?analysis.result:null;
  const maxPrice=numeric(rangeMax),spot=numeric(scenarioPrice);
  const scenario=result&&Number.isFinite(spot)?expiryPayoffAt(legs,spot):null;
  const enteredScenarioPrices=useMemo(()=>parseScenarioPrices(scenarioPrices),[scenarioPrices]);
  const stress=useMemo(()=>buildPercentageStress(stressReference,stressChanges),
    [stressReference,stressChanges]);
  const clearStress=()=>{
    setStressReference('');setStressChanges('');setConfirmStress(false);setStressStatus('');
  };
  const useStress=()=>{
    if(!stress.ok)return;
    setScenarioPrices(stress.pricesText);setConfirmStress(false);
    setStressStatus('Manual stress prices applied. Verify these assumptions before using the results.');
  };
  const scenarioGrid=useMemo(()=>result&&enteredScenarioPrices?
    evaluateExpiryScenarioGrid(legs,enteredScenarioPrices):null,[result,enteredScenarioPrices,legs]);
  const points=useMemo(()=>result?expiryPayoffSamples(legs,maxPrice,160):[],
    [legs,result,maxPrice]);
  const edit=(id:string,patch:Partial<Draft>)=>setDrafts(rows=>rows.map(row=>
    row.id===id?{...row,...patch}:row));
  const add=()=>{
    if(drafts.length>=16)return;
    setDrafts(rows=>[...rows,newDraft(nextId)]);
    setNextId(v=>v+1);
  };
  const remove=(id:string)=>{
    setDrafts(rows=>rows.length===1?rows:rows.filter(row=>row.id!==id));
  };
  const templateWouldReplaceWork=drafts.length>1||drafts.some(row=>
    FIELD_NAMES.some(name=>row[name].trim()!=='')||
    row.right!=='call'||row.side!=='long');
  const applyTemplate=()=>{
    const pattern=payoffTemplateLegs(templateChoice);
    if(!pattern)return;
    const baseId=nextId;
    setDrafts(pattern.map((part,index)=>({
      ...newDraft(baseId+index),right:part.right,side:part.side,
    })));
    setNextId(baseId+pattern.length);
    setConfirmReplace(false);
    setScenarioPrice('');
    setScenarioPrices('');
    clearStress();
    setRangeMax('');
  };
  const configuration=useMemo(()=>parseResearchConfiguration(configurationText),[configurationText]);
  const exportConfiguration=()=>{
    const text=exportResearchConfiguration({schema:'sterling-expiry-research',version:1,
      provenance:'manual-unverified',underlying,expiry:expiryDate,legs,
      scenarioPrices:enteredScenarioPrices??[]});
    if(!text){setConfigurationStatus('Complete valid strategy assumptions before export.');return;}
    setConfigurationText(text);setConfirmImport(false);
    setConfigurationStatus('Configuration prepared. Copy or download the JSON to save it.');
  };
  const importConfiguration=()=>{
    if(!configuration.ok)return;
    const saved=configuration.value;
    // Reassign internal UI IDs to prevent imported IDs colliding with new legs.
    setDrafts(saved.legs.map((leg,index)=>({id:'leg-'+(nextId+index),right:leg.right,side:leg.side,
      strike:String(leg.strike),premiumPerUnit:String(leg.premiumPerUnit),
      contracts:String(leg.contracts),unitsPerContract:String(leg.unitsPerContract),entryFeeInr:String(leg.entryFeeInr)})));
    setNextId(nextId+saved.legs.length);setUnderlying(saved.underlying);setExpiryDate(saved.expiry);
    setScenarioPrices(saved.scenarioPrices.map(price=>formatExpiryScenarioPrice(price)!).join(','));
    setScenarioPrice('');setRangeMax('');clearStress();
    setConfirmReplace(false);setConfirmImport(false);
    setConfigurationStatus('Imported manual assumptions. Verify contract identity, premiums, units and fees independently.');
  };
  const plot={
    width:760,height:280,left:64,right:24,top:24,bottom:236,
  };
  const pnlValues=points.map(point=>point.pnlInr);
  const rawMin=Math.min(0,...pnlValues),rawMax=Math.max(0,...pnlValues);
  const pad=Math.max(1,(rawMax-rawMin)*0.1);
  const low=rawMin-pad,high=rawMax+pad;
  const plotX=(price:number)=>plot.left+price/maxPrice*(plot.width-plot.left-plot.right);
  const plotY=(value:number)=>plot.bottom-(value-low)/(high-low)*(plot.bottom-plot.top);
  const line=points.map((point,index)=>
    (index===0?'M':'L')+plotX(point.price).toFixed(2)+' '+plotY(point.pnlInr).toFixed(2)).join(' ');
  return <section className="independent-payoff" aria-label="Sterling independent options expiry research">
    <header className="independent-payoff-heading">
      <div><p className="independent-payoff-eyebrow">STERLING INDEPENDENT · PHASE 2 RESEARCH</p>
        <h2>Expiry payoff laboratory</h2>
        <p>Original, deterministic option payoff analysis from manually entered assumptions.
          No broker connectivity, positions, order submission or simulated live quotes.</p>
      </div>
      <span className="independent-payoff-tag">Research only</span>
    </header>
    <section className="independent-payoff-context" aria-label="Explicit strategy identity">
      <label>Underlying identifier (all legs)
        <input aria-label="Strategy underlying" value={underlying} maxLength={50}
          placeholder="Enter one underlying"
          onChange={e=>setUnderlying(e.target.value.toUpperCase())}/>
      </label>
      <label>Common contract expiry
        <input aria-label="Strategy expiry date" type="date" value={expiryDate}
          onChange={e=>setExpiryDate(e.target.value)}/>
      </label>
      <p>All legs are defined against this one explicitly declared underlying and
        expiry. Neither is checked against a broker, listing or contract master.
        Do not combine instruments from different underlying assets or dates.</p>
    </section>
    <details className="independent-payoff-config">
      <summary>Save or restore research assumptions</summary>
      <p>Portable JSON contains user-entered assumptions only. No broker data, credentials or browser autosave.
        Store the file yourself; importing does not verify market data or authorize execution.</p>
      <button type="button" onClick={exportConfiguration} disabled={!result||enteredScenarioPrices===null&&!!scenarioPrices.trim()}>Prepare configuration JSON</button>
      <label>Configuration JSON
        <textarea aria-label="Research configuration JSON" value={configurationText} maxLength={65_537}
          onChange={event=>{setConfigurationText(event.target.value);setConfirmImport(false);setConfigurationStatus('');}}/>
      </label>
      {configurationText&&configuration.ok&&<a download="sterling-research-assumptions.json"
        href={'data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify(configuration.value,null,2))}>Download validated assumptions JSON</a>}
      {configurationText&&!configuration.ok&&<p role="alert">{configuration.error}</p>}
      <button type="button" disabled={!configuration.ok} onClick={()=>{
        if(templateWouldReplaceWork||underlying||expiryDate)setConfirmImport(true);
        else importConfiguration();
      }}>Import manual configuration</button>
      {confirmImport&&<div role="group" aria-label="Confirm replacement from configuration">
        <p>Replace current legs, identity and scenarios with this configuration? Current chart and single-price scenario will be cleared.</p>
        <button type="button" disabled={!configuration.ok} onClick={importConfiguration}>Confirm import replacement</button>
        <button type="button" onClick={()=>setConfirmImport(false)}>Cancel import</button>
      </div>}
      {configurationStatus&&<p role="status">{configurationStatus}</p>}
    </details>
    <div className="independent-payoff-layout">
      <section className="independent-payoff-panel" aria-label="Option strategy legs">
        <div className="independent-payoff-panel-heading"><h3>Option legs</h3>
          <span>{drafts.length}/16</span></div>
        <p className="independent-payoff-muted">Enter explicit premiums, units per contract and entry fees. No lot size or market price is inferred.</p>
        <section className="independent-payoff-templates" aria-label="Option leg pattern templates">
          <label>Optional starting leg pattern
            <select aria-label="Select option leg pattern" value={templateChoice}
              onChange={event=>{
                setTemplateChoice(event.target.value as PayoffTemplateId);
                setConfirmReplace(false);
              }}>
              {PAYOFF_TEMPLATES.map(item=><option value={item.id} key={item.id}>{item.label}</option>)}
            </select>
          </label>
          <p>{PAYOFF_TEMPLATES.find(item=>item.id===templateChoice)?.description}</p>
          <button type="button" onClick={()=>{
            if(templateWouldReplaceWork)setConfirmReplace(true);
            else applyTemplate();
          }}>Create empty leg pattern</button>
          {confirmReplace&&<div role="group" aria-label="Confirm replacement of entered legs"
            className="independent-payoff-template-confirm">
            <p>Replace the currently entered legs? This discards their strikes, premiums, quantities and fees. Your declared underlying and expiry stay unchanged.</p>
            <button type="button" onClick={applyTemplate}>Confirm replace legs</button>
            <button type="button" onClick={()=>setConfirmReplace(false)}>Cancel replacement</button>
          </div>}
          <small>The pattern fills option rights and long/short directions only. Enter and verify every strike, premium, quantity and fee. A pattern label is not a verified strategy, forecast or order instruction.</small>
        </section>
        {drafts.map((draft,index)=><fieldset className="independent-payoff-leg" key={draft.id}>
          <legend>Leg {index+1}</legend>
          <div className="independent-payoff-fields">
            <label>Position
              <select aria-label={'Leg '+(index+1)+' position'} value={draft.side}
                onChange={e=>edit(draft.id,{side:e.target.value as PositionSide})}>
                <option value="long">Long / buy</option>
                <option value="short">Short / write</option>
              </select>
            </label>
            <label>Option
              <select aria-label={'Leg '+(index+1)+' option type'} value={draft.right}
                onChange={e=>edit(draft.id,{right:e.target.value as OptionRight})}>
                <option value="call">Call</option>
                <option value="put">Put</option>
              </select>
            </label>
            <label>Strike (₹)
              <input aria-label={'Leg '+(index+1)+' strike'} type="number"
                inputMode="decimal" min="0.01" max="100000000" step="any"
                value={draft.strike} onChange={e=>edit(draft.id,{strike:e.target.value})}
                placeholder="Required"/>
            </label>
            <label>Premium per unit (₹)
              <input aria-label={'Leg '+(index+1)+' premium'} type="number"
                inputMode="decimal" min="0" step="any"
                value={draft.premiumPerUnit} onChange={e=>edit(draft.id,{premiumPerUnit:e.target.value})}
                placeholder="Required"/>
            </label>
            <label>Contracts / lots
              <input aria-label={'Leg '+(index+1)+' contracts'} type="number"
                inputMode="numeric" min="1" step="1"
                value={draft.contracts} onChange={e=>edit(draft.id,{contracts:e.target.value})}/>
            </label>
            <label>Units per contract
              <input aria-label={'Leg '+(index+1)+' lot size'} type="number"
                inputMode="numeric" min="1" step="1"
                value={draft.unitsPerContract} onChange={e=>edit(draft.id,{unitsPerContract:e.target.value})}
                placeholder="Required"/>
            </label>
            <label>Entry fee total (₹)
              <input aria-label={'Leg '+(index+1)+' entry fee'} type="number"
                inputMode="decimal" min="0" step="any"
                value={draft.entryFeeInr} onChange={e=>edit(draft.id,{entryFeeInr:e.target.value})}/>
            </label>
          </div>
          <button type="button" className="independent-payoff-remove"
            disabled={drafts.length===1} onClick={()=>remove(draft.id)}
            aria-label={'Remove leg '+(index+1)}>Remove leg</button>
        </fieldset>)}
        <button className="independent-payoff-add" type="button"
          disabled={drafts.length>=16} onClick={add}>Add option leg</button>
      </section>
      <section className="independent-payoff-panel" aria-label="Analytical payoff risk">
        <div className="independent-payoff-panel-heading"><h3>Expiry risk envelope</h3>
          <span>Analytical · S ≥ 0</span></div>
        {!filled&&<p role="status" className="independent-payoff-empty">
          Enter a valid underlying and common expiry plus the required fields
          for every leg. No example trades, lots or premiums are inserted.</p>}
        {analysis&&!analysis.ok&&<div role="alert" className="independent-payoff-errors">
          {analysis.errors.map((error,i)=><p key={i}>{error}</p>)}
        </div>}
        {result&&<>
          <div className="independent-payoff-summary">
            <div><small>Best possible expiry P&amp;L</small>
              <strong>{result.unlimitedProfit?'Unbounded +∞':inr(result.bestPnlInr!)}</strong></div>
            <div><small>Worst possible expiry P&amp;L</small>
              <strong>{result.unlimitedLoss?'Unbounded −∞':inr(result.worstPnlInr!)}</strong></div>
            <div><small>Explicit entry fees</small><strong>{inr(result.totalEntryFeesInr)}</strong></div>
            <div><small>Call-side right-tail slope</small>
              <strong>{plain(result.rightTailSlopeInrPerUnit)} ₹ / ₹1</strong></div>
          </div>
          <div className="independent-payoff-break-even">
            <h4>Break-even prices at expiry</h4>
            {result.breakEvenPrices.length?<p>{result.breakEvenPrices.map(inr).join(' · ')}</p>
              :<p>No isolated break-even within the supported analytical price domain.</p>}
            {result.flatZeroRanges.map((range,i)=><p key={i}>
              Zero-P&amp;L interval: {inr(range.from)} to {range.to===null?'unbounded +∞':inr(range.to)}
            </p>)}
          </div>
        </>}
        <div className="independent-payoff-scenario">
          <label>Scenario expiry underlying price (₹)
            <input aria-label="Scenario expiry price" type="number" min="0" step="any"
              inputMode="decimal" value={scenarioPrice}
              onChange={e=>setScenarioPrice(e.target.value)} placeholder="Optional"/>
          </label>
          <div role="status">Scenario P&amp;L: <strong>{scenario===null?'Unavailable':inr(scenario)}</strong></div>
        </div>
        <section className="independent-payoff-scenario-grid" aria-label="Explicit scenario stress table">
          <h4>Manual scenario matrix</h4>
          <details className="independent-payoff-stress">
            <summary>Build a manual percentage stress grid</summary>
            <p>Enter a reference price and the percentage changes you want to compare.
              Each expiry price is reference × (1 + change / 100). Nothing is filled automatically.</p>
            <label>Reference underlying price (₹)
              <input aria-label="Stress reference price" inputMode="decimal" maxLength={64}
                value={stressReference} onChange={event=>{
                  setStressReference(event.target.value);setConfirmStress(false);setStressStatus('');
                }}/>
            </label>
            <label>Percentage changes, separated by commas
              <input aria-label="Stress percentage changes" maxLength={1024}
                value={stressChanges} onChange={event=>{
                  setStressChanges(event.target.value);setConfirmStress(false);setStressStatus('');
                }}/>
            </label>
            <p>Up to 24 distinct changes from −100% to +1000%, with at most four decimal places.
              Generated prices must fit the eight-decimal research limit; no rounding is applied.</p>
            {stress.ok?<p aria-live="polite">Preview expiry prices (₹): {stress.pricesText}</p>
              :(stressReference.trim()||stressChanges.trim())&&<p role="alert">{stress.error}</p>}
            <button type="button" disabled={!stress.ok} onClick={()=>{
              if(scenarioPrices.trim())setConfirmStress(true);else useStress();
            }}>Use stress prices</button>
            {confirmStress&&<div role="group" aria-label="Confirm scenario replacement">
              <p>Replace the current scenario prices with this preview? Legs and the single-price scenario stay unchanged.</p>
              <button type="button" disabled={!stress.ok} onClick={useStress}>Confirm replace scenarios</button>
              <button type="button" onClick={()=>setConfirmStress(false)}>Cancel scenario replacement</button>
            </div>}
            {stressStatus&&<p role="status">{stressStatus}</p>}
            <p>These are manual stress assumptions, not market observations or predicted moves.
              Configuration export saves the resulting expiry prices.</p>
          </details>
          <label>Expiry prices to compare (₹), separated by commas
            <input aria-label="Scenario matrix expiry prices"
              value={scenarioPrices}
              onChange={e=>{
                setScenarioPrices(e.target.value);setConfirmStress(false);setStressStatus('');
              }}
              placeholder="Enter prices, comma separated"/>
          </label>
          {scenarioPrices.trim()&&enteredScenarioPrices===null&&
            <p role="alert">Enter up to 24 nonnegative numeric prices separated by commas. No scenarios are inferred.</p>}
          {scenarioGrid&&!scenarioGrid.ok&&<p role="alert">{scenarioGrid.error}</p>}
          {scenarioGrid?.ok&&<div className="independent-payoff-table-wrap" role="region" aria-label="Scrollable scenario results" tabIndex={0}>
            <table>
              <caption>Manual expiry-price scenarios and per-leg P&amp;L attribution in INR</caption>
              <thead><tr><th scope="col">Expiry price</th>
                {drafts.map((draft,index)=><th scope="col" key={draft.id}>Leg {index+1}</th>)}
                <th scope="col">Total P&amp;L</th></tr></thead>
              <tbody>{scenarioGrid.rows.map(row=><tr key={row.expiryPrice}>
                <th scope="row">{inr(row.expiryPrice)}</th>
                {row.legPnlInr.map((value,i)=><td key={drafts[i].id}>{inr(value)}</td>)}
                <td><strong>{inr(row.portfolioPnlInr)}</strong></td>
              </tr>)}</tbody>
            </table>
          </div>}
          <p>The matrix contains manually entered prices or explicitly applied manual stress prices. It is not a probability model,
            projected market move, stop-loss simulation or broker quote feed.</p>
        </section>
        <div className="independent-payoff-scenario">
          <label>Maximum chart price (₹)
            <input aria-label="Payoff chart maximum price" type="number" min="0.01" step="any"
              inputMode="decimal" value={rangeMax} onChange={e=>setRangeMax(e.target.value)}
              placeholder="Set chart range"/>
          </label>
          <small>Chart range is visual only; unbounded risk is calculated analytically.</small>
        </div>
        {result&&points.length>0&&<div className="independent-payoff-chart">
          <svg viewBox={'0 0 '+plot.width+' '+plot.height} width="100%" role="img"
            aria-label={'Expiry payoff in Indian rupees over an underlying price range 0 to '+plain(maxPrice)+'. Chart does not limit unbounded risk.'}>
            {[0,0.25,0.5,0.75,1].map(t=><g key={t}>
              <line x1={plot.left} x2={plot.width-plot.right}
                y1={plot.top+(plot.bottom-plot.top)*t} y2={plot.top+(plot.bottom-plot.top)*t}
                stroke="currentColor" opacity="0.14"/>
              <text x={plot.left-9} y={plot.top+(plot.bottom-plot.top)*t+4}
                fill="currentColor" fontSize="11" textAnchor="end">
                {plain(high-t*(high-low))}
              </text>
            </g>)}
            <line x1={plot.left} x2={plot.width-plot.right}
              y1={plotY(0)} y2={plotY(0)} stroke="currentColor" opacity="0.6"
              strokeDasharray="6 5"/>
            <path d={line} stroke="var(--ind-payoff-line)"
              strokeWidth="3" fill="none" strokeLinejoin="round" strokeLinecap="round"/>
            <text x={plot.left} y={plot.height-10} fill="currentColor" fontSize="11">₹0</text>
            <text x={plot.width-plot.right} y={plot.height-10} textAnchor="end"
              fill="currentColor" fontSize="11">{inr(maxPrice)}</text>
            <text x={plot.width/2} y={plot.height-10} textAnchor="middle"
              fill="currentColor" fontSize="11">Underlying expiry price</text>
          </svg>
          <p>Illustrative finite price interval only. The unbounded-loss/profit summary above remains authoritative.</p>
        </div>}
        {result&&points.length===0&&<p role="status" className="independent-payoff-muted">
          Enter a positive maximum chart price to view the finite-range payoff graph.</p>}
        <button className="independent-payoff-method-button" type="button"
          aria-expanded={showMethod} onClick={()=>setShowMethod(v=>!v)}>
          {showMethod?'Hide':'Show'} calculation method and exclusions
        </button>
        {showMethod&&<div className="independent-payoff-method">
          <p>At expiry, each call pays max(S − K, 0); each put pays max(K − S, 0).
            Each long leg earns (intrinsic − paid premium) × entered units, and each short
            leg earns (received premium − intrinsic) × entered units. Explicit entry
            fees are subtracted. Results are summed across legs.</p>
          <p>Up to eight decimal places in manually entered INR amounts are evaluated with integer fixed-point arithmetic; higher precision is rejected, never rounded to zero. Break-even prices may be approximate when the analytical crossing is not a terminating decimal.</p>
          <p>Break-even crossings and possible extreme P&amp;L are calculated on each
            strike interval and the unbounded right tail. Unbounded loss is not
            truncated to the displayed chart window.</p>
          <p>Excluded: current market quotes, contract selection, fills, dynamic margin,
            early exercise or assignment, physical settlement, slippage, price impact,
            financing, corporate actions, taxes, unstated brokerage, probability and
            time-to-expiry valuation. Mixed underlying contracts or expiries are
            not independently validated. The declared common underlying and expiry
            are user-specified only and cannot prove contract existence.</p>
        </div>}
      </section>
    </div>
    <ManualEuropeanOptionModel/>
    <p className="independent-payoff-disclaimer">
      Independent mathematical research. Not a broker order form, trading signal,
      profitability forecast, live position monitor or approval to execute.
      No market or personal trading data is transmitted.
    </p>
  </section>;
}
