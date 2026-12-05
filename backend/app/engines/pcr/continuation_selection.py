"""Matched continuation and strike-comparison decision, research only.

The original fixed-ATM challenger is preserved. Comparative scenario economics
cannot rescue a failed positioning gate. No future replay data is accepted.
"""
from app.engines.pcr.continuation import discover, context
from app.engines.pcr.strike_comparison import compare, validate
from app.engines.pcr.sampled_replay import ReplayError

VERSION="pcr-continuation-strike-selection-v1"


def select(frames,curve,*,expiry,rules,min_spot_bps,min_imbalance,session_allowed,forward_method="futures"):
    if not isinstance(frames,list) or len(frames)!=3:
        raise ReplayError("Exactly three ordered decision observations required")
    validate(rules,expiry)
    baseline=discover(frames,expiry=expiry,min_spot_bps=min_spot_bps,
                      min_imbalance=min_imbalance,session_allowed=session_allowed)
    result={"version":VERSION,"qualified":False,"status":"wait","reason":None,
            "atm_baseline":baseline,"comparison":None,"rows":[],"eligible_ranked_strikes":[],
            "selected_strike":None,"market_wide":False,"receipt_causality_verified":False,
            "performance_verified":False}
    if not baseline["challenger_candidate"]:
        result["reason"]="Original PCR continuation gate failed"
        return result
    side=baseline["side"]
    comparison=compare(frames[-1],curve,expiry=expiry,mode=side,rules=rules,
                       session_allowed=session_allowed,forward_method=forward_method)
    previous=context(frames[-2],expiry,session_allowed)
    latest=context(frames[-1],expiry,session_allowed)
    eligible=set()
    for row in comparison["rows"]:
        k=row["strike"]
        # The original ATM premium condition is not transferable to a
        # different strike. Require the selected contract's own confirmation.
        confirms=latest["rows"][k][side]["price"]>previous["rows"][k][side]["price"]
        passed=confirms and row["status"]=="candidate"
        result["rows"].append({"strike":k,"status":"candidate" if passed else "wait",
                               "premium_confirmation":confirms,"economic_status":row["status"],
                               "reason":None if passed else
                               "Selected contract premium did not increase" if not confirms else row["reason"]})
        if passed:
            eligible.add(k)
    ranked=[k for k in comparison["scenario_ranked_strikes"] if k in eligible]
    result.update(comparison=comparison,eligible_ranked_strikes=ranked,
                  selected_strike=ranked[0] if ranked else None,
                  status="candidate" if ranked else "wait",
                  reason=None if ranked else "No strike passed both contract confirmation and economic gates")
    return result
