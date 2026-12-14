"""Coverage-aware GTI archived option economics; separate volume bases."""
from math import isfinite
from datetime import timedelta
from app.services import gti_approx_archive as archive, gti_approx_research as research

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
    return dict(trades=len(values),net_pnl=sum(values),wins=sum(v>0 for v in values),
                losses=sum(v<0 for v in values),breakeven=sum(v==0 for v in values),
                win_rate=sum(v>0 for v in values)/len(values) if values else None,
                profit_factor=gains/losses if losses else None,
                net_expectancy=sum(values)/len(values) if values else None,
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
                result=archive.evaluate(doc,snap,fees,slippage)
                if result["complete_net_pnl"] is None:
                    raise ValueError("unresolved modeled premium")
                trades=[r["result"] for r in result["rows"]]
                trades.sort(key=lambda t:t["entry_at"])
                row.update(status="COMPLETE",volume_basis=basis,trade_count=len(trades),net_pnl=result["complete_net_pnl"])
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
