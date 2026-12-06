import test from "node:test";
import assert from "node:assert/strict";
import { compare } from "./compare_strategy_session_evidence.mjs";

function fixture() {
  const row=(date,closed_trades,gross_paise,cost_paise)=>({date,complete:true,unresolved:0,closed_trades,gross_paise,cost_paise});
  return {schema:"sterling.session-comparison.v1",strategy:"snapback",baseline_id:"baseline",candidate_id:"challenger",
    source_sha256:"a".repeat(64),frozen_before:"2026-11-01",allocation_paise:100000,
    holdout_sessions:["2026-11-02","2026-11-03"],
    baseline:[row("2026-11-02",1,1000,100),row("2026-11-03",0,0,0)],
    candidate:[row("2026-11-02",1,1500,200),row("2026-11-03",1,-400,100)]};
}
for (const strategy of ["snapback","extended_pcr","apex"]) {
  test(strategy+" preserves same-session costs and never grants live eligibility",()=>{
    const f=fixture(); f.strategy=strategy;
    const a=compare(f);
    assert.equal(a.baseline.stress[1].net_paise,900);
    assert.equal(a.candidate.stress[1].net_paise,800);
    assert.equal(a.candidate.stress[2].net_paise,500);
    assert.equal(a.candidate.stress[3].net_paise,200);
    assert.equal(a.candidate.stress[1].end_of_session_drawdown_paise,500);
    assert.equal(a.incremental_net_paise,-100);
    assert.deepEqual(a.screening_blockers,["INSUFFICIENT_SAMPLE","NO_BASELINE_IMPROVEMENT"]);
    assert.equal(a.profitability_verified,false);
    assert.equal(a.live_eligible,false);
  });
}
const rejected=[
  ["missing session",t=>t.candidate.pop()],
  ["unresolved",t=>t.candidate[0].unresolved=1],
  ["incomplete",t=>t.candidate[0].complete=false],
  ["zero trade P&L",t=>t.baseline[1].gross_paise=1],
  ["negative costs",t=>t.candidate[0].cost_paise=-1],
  ["nonfinite gross",t=>t.candidate[0].gross_paise=NaN],
  ["duplicate session",t=>t.holdout_sessions[1]=t.holdout_sessions[0]],
  ["pre-freeze session",t=>t.holdout_sessions[0]=t.frozen_before],
  ["same policy identity",t=>t.candidate_id=t.baseline_id],
  ["invalid digest",t=>t.source_sha256="missing"],
  ["incorrect date",t=>t.candidate[0].date="2026-11-04"],
  ["arithmetic overflow",t=>{t.candidate[0].cost_paise=Number.MAX_SAFE_INTEGER;}],
];
for (const [name,mutate] of rejected) {
  test("reject "+name,()=>{const f=fixture(); mutate(f); assert.throws(()=>compare(f));});
}
