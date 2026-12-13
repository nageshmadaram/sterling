// Offline descriptive research only. No broker or runtime integration.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
export function compare(input) {
  const fail = message => { throw new Error(message); };
  const integer = (n, label, min = Number.MIN_SAFE_INTEGER) => {
    if (!Number.isSafeInteger(n) || n < min) fail(`Invalid ${label}`);
    return n;
  };
  const add = (a, b) => integer(a + b, "aggregate");
  const day = s => typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s) &&
    Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0, 10) === s;
  if (!input || input.schema !== "sterling.session-comparison.v1" ||
      !["snapback", "extended_pcr", "apex"].includes(input.strategy)) fail("Invalid comparison identity");
  const { baseline_id, candidate_id, frozen_before, holdout_sessions: days, source_sha256 } = input;
  if (![baseline_id, candidate_id].every(x => typeof x === "string" && x.trim()) ||
      baseline_id === candidate_id || !day(frozen_before) ||
      typeof source_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(source_sha256)) fail("Invalid provenance");
  const capital = integer(input.allocation_paise, "allocation", 1);
  if (!Array.isArray(days) || !days.length ||
      days.some((d,i) => !day(d) || d <= frozen_before || (i > 0 && d <= days[i-1]))) fail("Invalid holdout session manifest");
  function rows(raw) {
    if (!Array.isArray(raw) || raw.length !== days.length) fail("Incomplete session coverage");
    return raw.map((row,i) => {
      if (!row || row.date !== days[i] || row.complete !== true || row.unresolved !== 0) fail("Missing, unordered or unresolved session");
      const n = integer(row.closed_trades, "trade count", 0);
      const gross = integer(row.gross_paise, "gross P&L");
      const cost = integer(row.cost_paise, "cost", 0);
      if (n === 0 && (gross !== 0 || cost !== 0)) fail("Zero-trade session has P&L");
      return {n,gross,cost};
    });
  }
  function metrics(rs) {
    const trades = rs.reduce((s,r) => add(s,r.n),0);
    const stress = {};
    for (const multiplier of [1,2,3]) {
      let equity = 0, peak = 0, dd = 0;
      for (const row of rs) {
        const net = add(row.gross,-integer(row.cost*multiplier,"stressed cost",0));
        equity = add(equity,net);
        peak = Math.max(peak,equity);
        dd = Math.max(dd,add(peak,-equity));
      }
      stress[multiplier] = {net_paise:equity, end_of_session_drawdown_paise:dd};
    }
    return {closed_trades:trades, zero_trade_sessions:rs.filter(r=>r.n===0).length, stress};
  }
  const b=metrics(rows(input.baseline)), c=metrics(rows(input.candidate));
  const difference = add(c.stress[1].net_paise,-b.stress[1].net_paise);
  const blockers=[];
  if (days.length<60 || c.closed_trades<300 || b.closed_trades<300) blockers.push("INSUFFICIENT_SAMPLE");
  if (difference<=0) blockers.push("NO_BASELINE_IMPROVEMENT");
  if (c.stress[1].net_paise<=0 || c.stress[2].net_paise<=0) blockers.push("NONPOSITIVE_COST_STRESS");
  if (c.stress[1].end_of_session_drawdown_paise>capital/10) blockers.push("DAILY_CLOSE_DRAWDOWN_EXCEEDS_TEN_PERCENT");
  return {schema:input.schema,strategy:input.strategy,baseline_id,candidate_id,source_sha256,
    sessions:days.length,allocation_paise:capital,baseline:b,candidate:c,
    incremental_net_paise:difference,screening_blockers:blockers,
    screening_only:true,profitability_verified:false,live_eligible:false,
    limitations:["Input provenance and coverage are asserted, not independently authenticated.",
      "Daily-close drawdown omits intraday exposure and cannot establish maximum drawdown.",
      "Cost multipliers stress all reported costs; missing charges cannot be inferred.",
      "No confidence bound, multiple-testing correction or independent prospective evidence."]};
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    if (process.argv.length !== 3) throw new Error("Usage: node scripts/compare_strategy_session_evidence.mjs input.json");
    console.log(JSON.stringify(compare(JSON.parse(readFileSync(process.argv[2], "utf8"))), null, 2));
  } catch (e) { console.error(e.message); process.exitCode = 2; }
}
