"""Re-run frozen Snapback contracts on completed date-effective paired sessions.

Diagnostic only: current instrument metadata and retrospective contract selection,
candle fill and cost models, no execution authority or hedged portfolio claim.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from datetime import date, datetime, time
from pathlib import Path

from scripts import backtest_snapback_timeframes as base
from app.core.nse_session_rules import POLICY_VERSION, paired_continuous_close
from app.core.research_coverage import paired_session_coverage
from app.engines.snapback.research_reporting import (
    mode_totals, research_variant_row, write_research_report_once,
    current_instrument_master_provenance,
)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen-report", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--account-id")
    parser.add_argument("--ce-experiment", action="store_true",
                        help="Research only: enable bullish fade for frozen CE contracts")
    parser.add_argument("--option-only", action="store_true",
                        help="Research only: explicitly disable unmodeled futures hedge")
    return parser.parse_args()


async def main(args):
    from app.services.exchanges.kite import accounts
    from app.services.ema_trend import scanner

    if not args.start <= args.end < datetime.now(base.IST).date():
        raise SystemExit("completed historical date range required")
    if (args.end - args.start).days >= 55:
        raise SystemExit("single request range must be shorter than 55 days")
    if args.output.exists():
        raise SystemExit("output already exists; never overwrite evidence")
    frozen_bytes = args.frozen_report.read_bytes()
    source = json.loads(frozen_bytes)
    frozen = source["minute_modes_real_options"]["rows"]["scalp"]
    names = [(r.get("underlying"), r.get("option")) for r in frozen]
    if len(names) != 12 or len(set(names)) != 12 or any(
        u not in base.INTRADAY_UNDERLYINGS or not o for u, o in names
    ):
        raise SystemExit("expected 12 distinct frozen named contracts")
    if any(sum(u == name for u, _ in names) != 2 for name in base.INTRADAY_UNDERLYINGS):
        raise SystemExit("frozen universe must include two contracts per underlying")

    accounts.bootstrap()
    eligible = [
        a for a in accounts.all_accounts()
        if not a.is_paper and a.is_active and a.access_token_enc
        and (args.account_id is None or str(a.id) == args.account_id)
    ]
    if len(eligible) != 1:
        raise SystemExit("exactly one eligible account required; use --account-id")
    acct = eligible[0]
    client = await accounts.acquire_client(acct)
    master = await client._load_nfo_instruments()
    instruments = {}
    for row in master:
        symbol = row.get("tradingsymbol")
        if symbol in instruments:
            instruments[symbol] = None
        else:
            instruments[symbol] = row
    start = datetime.combine(args.start, time(9), base.IST)
    end = datetime.combine(args.end, time(16), base.IST)
    tapes = {}

    async def fetch(token):
        token = int(token)
        if token not in tapes:
            tapes[token] = await base.history(
                client, token, "minute", start, end, 55, preserve_duplicates=True
            )
        return tapes[token]

    rows = {mode: [] for mode in ("ultra_scalping", "scalp")}
    selected = []
    for underlying, option in names:
        meta = instruments.get(option)
        shared = {"underlying": underlying, "option": option}
        try:
            if not meta or str(meta.get("name")) != underlying:
                raise ValueError("frozen contract unavailable or identity mismatch")
            opt_type = str(meta.get("instrument_type"))
            if opt_type not in ("CE", "PE") or not option.endswith(opt_type):
                raise ValueError("frozen contract type mismatch")
            if sum(o.endswith(opt_type) for u, o in names if u == underlying) != 1:
                raise ValueError("frozen pair must contain CE and PE")
            expiry = date.fromisoformat(str(meta["expiry"])[:10])
            lot_size = int(meta["lot_size"])
            if lot_size <= 0 or float(meta["lot_size"]) != lot_size:
                raise ValueError("invalid lot size")
            selected.append(meta)
            shared["option_type"] = opt_type
            kind = "index" if underlying in base.INDEX_TOKENS else "stock"
            token = base.INDEX_TOKENS.get(underlying)
            if token is None:
                token = (await scanner.equity_metadata(
                    str(acct.user_id), f"NSE:{underlying}", client=client
                )).token
            u, o = await fetch(token), await fetch(meta["instrument_token"])
            cov = paired_session_coverage(
                u, o, start=args.start, end=args.end, interval_minutes=1,
                as_of=end, contract_kind=kind, option_expiry=expiry
            )
            keep = cov.pop("accepted_timestamps")
            shared["coverage"] = cov
            shared["bars"] = len(keep)
            if not keep:
                for mode in rows:
                    rows[mode].append({**shared, "skipped": "no complete paired sessions", "replay_complete": False})
                continue
            by_u, by_o = {x[0]: x for x in u}, {x[0]: x for x in o}
            ub = base._bars([by_u[t] for t in keep])
            ob = base._bars([by_o[t] for t in keep])
            shared["paired_tape_sha256"] = hashlib.sha256(json.dumps(
                [[by_u[t], by_o[t]] for t in keep], separators=(",", ":"), allow_nan=False
            ).encode()).hexdigest()
            closes = [
                paired_continuous_close(date.fromisoformat(s["day"]), kind=kind, expiry=expiry)
                for s in cov["sessions"] if s["complete"]
            ]
            for mode in rows:
                settings = {"trading_mode": mode}
                if args.ce_experiment and opt_type == "CE":
                    settings["allow_fade_down"] = True
                if args.option_only:
                    settings["hedge_mode"] = "none"
                cfg = base.validate(settings)
                earliest = min(closes)
                if cfg.scalp_square_off_minute > earliest.hour * 60 + earliest.minute:
                    rows[mode].append({**shared, "skipped": "strategy square-off exceeds shared session", "replay_complete": False})
                    continue
                def replay(policy):
                    return base.replay_intraday(
                        ub, ob, cfg, underlying, option_type=opt_type,
                        lot_size=lot_size, option_symbol=option, candidate_policy=policy
                    )
                baseline = research_variant_row(lambda: replay("baseline"), metadata=shared, policy="baseline")
                challenger = research_variant_row(lambda: replay(base.CHALLENGER_ID), metadata=shared, policy=base.CHALLENGER_ID)
                rows[mode].append({**baseline, "cost_feasible_challenger": challenger})
        except Exception as exc:
            for mode in rows:
                if not any(row["option"] == option for row in rows[mode]):
                    rows[mode].append({**shared, "error": type(exc).__name__, "replay_complete": False})
        print(underlying, option, shared.get("coverage", {}).get("complete_sessions", 0), flush=True)

    summary = {}
    for mode, results in rows.items():
        challengers = [r.get("cost_feasible_challenger", r) for r in results]
        paired = [
            (r, c) for r, c in zip(results, challengers)
            if r.get("replay_complete") is True and c.get("replay_complete") is True
            and "net_inr_exact" in r and "net_inr_exact" in c
        ]
        summary[mode] = {
            "baseline": mode_totals(results),
            "challenger": mode_totals(challengers),
            "paired_contracts": len(paired),
            "attempted_contracts": len(results),
            "paired_subset_baseline_trades": sum(r["trades"] for r, _ in paired),
            "paired_subset_challenger_trades": sum(c["trades"] for _, c in paired),
            "paired_subset_baseline_net_inr": round(sum(r["net_inr_exact"] for r, _ in paired), 6) if paired else None,
            "paired_subset_challenger_net_inr": round(sum(c["net_inr_exact"] for _, c in paired), 6) if paired else None,
            "paired_subset_delta_inr": round(sum(c["net_inr_exact"] - r["net_inr_exact"] for r, c in paired), 6) if paired else None,
            "profitability_certified": False,
        }
    report = {
        "policy": POLICY_VERSION, "promotion_eligible": False,
        "research_only": True, "start": args.start.isoformat(), "end": args.end.isoformat(),
        "ce_experiment": args.ce_experiment, "option_only": args.option_only,
        "frozen_report_sha256": hashlib.sha256(frozen_bytes).hexdigest(),
        "instrument_master": current_instrument_master_provenance(selected, datetime.now(base.IST).isoformat()),
        "limitations": ["retrospective universe; current metadata; incomplete sessions excluded",
                        "option-only simulated fills; no hedged portfolio or forward certification",
                        "direction experiment is exploratory, not an independent holdout",
                        "independent contract allocations are not a deployable portfolio"],
        "rows": rows, "summary": summary,
    }
    write_research_report_once(args.output, report)
    print(json.dumps(summary, indent=2, allow_nan=False))
    print("REPORT=" + str(args.output))


if __name__ == "__main__":
    asyncio.run(main(arguments()))
