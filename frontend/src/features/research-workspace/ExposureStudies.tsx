import {useState} from 'react';
import {exposures,gammaProfile,optionVolatility,type ExposureAssumptions,type ExposureResult,type ChainSnapshot} from './chainAnalytics';
import {valueEuropeanOption,parseModelDecimal} from '../independent-research/europeanOptionModel';
import {numberLabel as n,type Expiry} from './types';
// Separate rendering avoids an import cycle with the studies wrapper.
export function ExposureStudies({snapshot,expiry}:{snapshot:ChainSnapshot;expiry:Expiry}){
  const [rate,setRate]=useState(''),[yieldRate,setYield]=useState(''),[unit,setUnit]=useState(''),[position,setPosition]=useState('');
  const [volSource,setVolSource]=useState(''),[vol,setVol]=useState(''),[low,setLow]=useState(''),[high,setHigh]=useState('');
  const [result,setResult]=useState<ExposureResult|null>(null),[profile,setProfile]=useState<ReturnType<typeof gammaProfile>>(null);
  const [assumptions,setAssumptions]=useState<ExposureAssumptions|null>(null);
  const clear=()=>{setResult(null);setProfile(null);setAssumptions(null);};
  const change=(set:(v:string)=>void)=>(e:React.ChangeEvent<HTMLInputElement|HTMLSelectElement>)=>{set(e.target.value);clear();};
  return <details><summary>Greeks and GEX / DEX / VEX / CEX model proxies</summary>
    <p>European BSM scenario model, not broker-reported Greeks or measured dealer inventory. Enter rates, OI units and assumed position direction explicitly. Choosing a convention cannot verify who holds open interest. Reported IV may be absent; a manual common volatility is an assumption, not an observation.</p>
    <form onSubmit={e=>{e.preventDefault();const r=parseModelDecimal(rate),q=parseModelDecimal(yieldRate),v=parseModelDecimal(vol);if(r===null||q===null||!unit||!position||!volSource||(volSource==='manual'&&v===null)){setResult({ok:false,error:'Complete every explicit assumption, including zero rates when intended.'});return;}const a:ExposureAssumptions={rate:r/100,yieldRate:q/100,oiUnit:unit as ExposureAssumptions['oiUnit'],position:position as ExposureAssumptions['position'],volatility:volSource as ExposureAssumptions['volatility'],manualVol:v===null?null:v/100};const calculated=exposures(snapshot,expiry,a);setResult(calculated);setAssumptions(calculated.ok?a:null);setProfile(null);}}>
      <label>Exposure annual rate (%)<input required value={rate} onChange={change(setRate)}/></label><label>Exposure continuous yield (%)<input required value={yieldRate} onChange={change(setYield)}/></label>
      <label>Assumed provider OI units<select required value={unit} onChange={change(setUnit)}><option value="">Choose explicitly</option><option value="units">Underlying units</option><option value="contracts">Contracts (verified lot size required)</option></select></label>
      <label>Assumed position direction<select required value={position} onChange={change(setPosition)}><option value="">Choose explicitly</option><option value="long-all">Long calls and puts</option><option value="short-all">Short calls and puts</option><option value="calls-long-puts-short">Calls long, puts short proxy</option></select></label>
      <label>Exposure volatility input<select required value={volSource} onChange={change(setVolSource)}><option value="">Choose explicitly</option><option value="reported">Reported IV per option</option><option value="manual">Manual common annual volatility</option><option value="premium">Model IV from recorded premium</option></select></label>
      {volSource==='manual'&&<label>Exposure manual volatility (%)<input required value={vol} onChange={change(setVol)}/></label>}<button>Calculate model proxies</button>
    </form>
    {result&&!result.ok&&<p role="alert">{result.error}</p>}
    {result?.ok&&assumptions&&<section aria-label="Model exposure results"><p>MODEL PROXY · remaining {n(result.days)} calendar days to the 15:30IST research cutoff · frozen assumptions</p><dl><dt>GEX: change in delta-notional per 1% spot move (₹)</dt><dd>{n(result.gex)}</dd><dt>DEX: assumed delta-notional (₹)</dt><dd>{n(result.dex)}</dd><dt>VEX: change in delta-notional per 1 volatility percentage point (₹)</dt><dd>{n(result.vex)}</dd><dt>CEX: change in delta-notional per calendar day passing (₹)</dt><dd>{n(result.cex)}</dd></dl><p>VEX and CEX use bounded finite differences. Units and conventions vary between products; these values are defined here and are not financial certification.</p>
      <GammaPlot points={result.rows.map(r=>({spot:r.strike,gex:r.gex}))} axis="Strike"/>
      <p>Per-unit model Greeks: delta, gamma, vega₹ per 1volatility point, theta₹ per calendar day, rho₹ per 1rate point. Model IV inversion uses recorded premiums with your explicit rate/yield assumptions.</p>
      <div className="research-table" role="region" aria-label="Model Greeks table scroll area" tabIndex={0}><table><caption>Strike exposure proxies and model Greeks per long option unit</caption><thead><tr><th>Strike</th><th>GEX ₹</th><th>DEX ₹</th><th>VEX ₹</th><th>CEX ₹</th><th>Call Δ / Γ / Vega / Θ / Ρ</th><th>Put Δ / Γ / Vega / Θ / Ρ</th></tr></thead><tbody>{result.rows.map(row=>{
        const raw=expiry.rows.find(r=>r.strike===row.strike)!;
        const greek=(right:'call'|'put')=>{const iv=optionVolatility(snapshot,expiry,raw,right,assumptions);if(iv===null)return 'Unavailable';const v=valueEuropeanOption({right,spot:snapshot.spot,strike:row.strike,days:result.days,rate:assumptions.rate,yieldRate:assumptions.yieldRate},iv);return v.ok?[v.value.delta,v.value.gamma,v.value.vegaInrPerVolPoint,v.value.thetaInrPerCalendarDay,v.value.rhoInrPerRatePoint].map(n).join(' / '):'Unavailable';};
        return <tr key={row.strike}><td>{n(row.strike)}</td><td>{n(row.gex)}</td><td>{n(row.dex)}</td><td>{n(row.vex)}</td><td>{n(row.cex)}</td><td>{greek('call')}</td><td>{greek('put')}</td></tr>;
      })}</tbody></table></div>
      <form onSubmit={e=>{e.preventDefault();const l=parseModelDecimal(low),h=parseModelDecimal(high);setProfile(l===null||h===null?null:gammaProfile(snapshot,expiry,assumptions,l,h));}}><label>Gamma-profile lower spot<input required value={low} onChange={e=>{setLow(e.target.value);setProfile(null);}}/></label><label>Gamma-profile upper spot<input required value={high} onChange={e=>{setHigh(e.target.value);setProfile(null);}}/></label><button>Calculate gamma profile and flips</button></form>
      {profile?<><p>Sampled model gamma-flip estimates: {profile.roots.length?profile.roots.map(n).join(', '):'No bracketed sign change found in this chosen range.'} Frozen IV and assumed positions; not a measured market gamma flip.</p><GammaPlot points={profile.points}/></>:<p>Choose explicit supported lower/upper spot bounds to inspect the model gamma profile.</p>}
    </section>}
  </details>;
}
function GammaPlot({points,axis="Spot"}:{points:{spot:number;gex:number}[];axis?:string}){
  const low=points[0].spot,high=points.at(-1)!.spot,max=Math.max(1,...points.map(p=>Math.abs(p.gex)));
  return <figure><figcaption>Model GEX profile by {axis.toLowerCase()} · ₹ per 1% move</figcaption><svg viewBox="0 0 640 180" role="img" aria-label="Model gamma profile across the explicit spot range"><line x1="16" x2="624" y1="90" y2="90" stroke="currentColor"/>{axis==="Strike"&&points.map((p,i)=><line key={"bar"+i} x1={high===low?320:16+(p.spot-low)/(high-low)*608} x2={high===low?320:16+(p.spot-low)/(high-low)*608} y1="90" y2={90-p.gex/max*72} stroke="currentColor" strokeWidth="6" vectorEffect="non-scaling-stroke"/>)}{points.map((p,i)=><circle key={i} cx={high===low?320:16+(p.spot-low)/(high-low)*608} cy={90-p.gex/max*72} r="2" fill="currentColor" stroke="currentColor" strokeWidth="1" vectorEffect="non-scaling-stroke"><title>Spot {n(p.spot)} · GEX {n(p.gex)}</title></circle>)}</svg><p>{axis} {n(low)}–{n(high)} · GEX ±{n(max)}</p></figure>;
}
