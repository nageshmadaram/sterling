"""Coverage-aware GTI archived option economics; separate volume bases."""
from math import isfinite
from datetime import timedelta
from app.services import gti_approx_archive as archive, gti_approx_research as research
from app.services.gti_approx_roll import BASIS

VOLUME_BASES={BASIS,"single_listed_future_proxy_not_continuous"}

def metrics(trades):
    values=[t["net_pnl"] for t in trades]
    if any(type(v) not in (int,float) or not isfinite(v) for v in values):
        raise ValueError("invalid net P&L")
    gains=sum(v for v in values if v>0)
    losses=-sum(v for v in values if v<0)
    equity=peak=drawdown=0
    for v in values:
        equity+=v
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
    total=sum(values)
    pf=gains/losses if losses else None
    if not all(isfinite(v) for v in (gains,losses,total,drawdown)) or (pf is not None and not isfinite(pf)):
        raise ValueError("nonfinite performance aggregate")
    return dict(trades=len(values),net_pnl=total,wins=sum(v>0 for v in values),
                losses=sum(v<0 for v in values),breakeven=sum(v==0 for v in values),
                win_rate=sum(v>0 for v in values)/len(values) if values else None,
                profit_factor=pf,
                net_expectancy=total/len(values) if values else None,
                closed_trade_drawdown=drawdown,
                premium_stop_count=sum(t["exit_reason"]=="PREMIUM_SL" for t in trades))

def report(key,start,end,interval,fees,slippage,regular):
    if interval not in (3,5) or not 0<=(end-start).days<=89:
        raise ValueError("invalid research range")
    if any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in (fees,slippage)):
        raise ValueError("invalid research costs")
    sessions=[]
    grouped={}
    day=start
    while day<=end:
        if regular(day):
            row=dict(date=str(day),status="UNAVAILABLE")
            try:
                doc=archive.load(key,day,interval)
                if doc is None:
                    raise ValueError("session archive missing")
                snap=research.load(key,day)
                basis=doc["base"]["volume_basis"]
                if basis not in VOLUME_BASES:
                    raise ValueError("unknown volume basis")
                result=archive.evaluate(doc,snap,fees,slippage)
                if result["complete_net_pnl"] is None:
                    raise ValueError("unresolved modeled premium")
                trades=[r["result"] for r in result["rows"]]
                trades.sort(key=lambda t:t["entry_at"])
                if len(trades)!=len(doc["base"]["session"]["signals"]):
                    raise ValueError("signal and premium outcome count mismatch")
                if any(a["exit_at"]>b["entry_at"] for a,b in zip(trades,trades[1:])):
                    raise ValueError("overlapping modeled positions")
                m=metrics(trades)
                if m["net_pnl"]!=result["complete_net_pnl"]:
                    raise ValueError("inconsistent modeled P&L")
                row.update(status="COMPLETE",volume_basis=basis,trade_count=len(trades),net_pnl=m["net_pnl"])
                grouped.setdefault(basis,[]).extend(trades)
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                row["reason"]=str(exc)
            sessions.append(row)
        day+=timedelta(days=1)
    complete=sum(r["status"]=="COMPLETE" for r in sessions)
    return dict(start=str(start),end=str(end),interval=interval,expected_sessions=len(sessions),
                complete_sessions=complete,missing_sessions=len(sessions)-complete,
                complete_range=(bool(sessions) and complete==len(sessions) and len(grouped)==1),
                by_volume_basis={k:metrics(v) for k,v in grouped.items()},
                sessions=sessions,fees_per_round_trip=fees,slippage_points_each_side=slippage,
                research_only=True,live_execution=False,promotion_eligible=False,
                executable_fill_verified=False)


def sensitivity(key,start,end,interval,fees,slippage,regular):
    """Predeclared cost stresses; never compare changing evidence cohorts.

    Costs include the supplied total round-trip fees, plus per-side premium
    slippage. Re-evaluate stops as the modeled entry changes. These are not
    estimates of statutory charges or execution quality.
    """
    scenarios=(("base",fees,slippage),
               ("slippage_plus_0_5",fees,slippage+0.5),
               ("slippage_plus_1",fees,slippage+1),
               ("fees_plus_25pct",fees*1.25,slippage),
               ("combined_stress",fees*1.5,slippage+1))
    reports=[]
    baseline=None
    for label,f,s in scenarios:
        r=report(key,start,end,interval,f,s,regular)
        cohort=tuple((row["date"],row.get("volume_basis"),row.get("trade_count"))
                     for row in r["sessions"] if row["status"]=="COMPLETE")
        if baseline is None:
            baseline=cohort
        same=bool(baseline) and cohort==baseline
        reports.append(dict(scenario=label,fees_per_round_trip=f,slippage_points_each_side=s,
             complete_sessions=r["complete_sessions"],missing_sessions=r["missing_sessions"],
             matched_base_cohort=same,complete_range=r["complete_range"],
             by_volume_basis=r["by_volume_basis"] if same else {},
             reason=None if same else "empty or changed evidence cohort"))
    return dict(expected_sessions=r["expected_sessions"],scenarios=reports,
                all_scenarios_comparable=all(r["matched_base_cohort"] for r in reports),
                research_only=True,live_execution=False,promotion_eligible=False)
