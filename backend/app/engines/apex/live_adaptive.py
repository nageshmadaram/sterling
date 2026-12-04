"""Opt-in live, quote-only adaptation of the validated C5 research candidate.

No broker order route, fills, capital reservation or trade authorization.
Baseline signal callbacks remain independent. Admission and terminal evidence
are durably stored in a separate account-scoped history.
"""
import os
from decimal import Decimal as D

from .adaptive_reference import Policy
from .opportunity_reference import OpportunityReplayEngine
from .live_signals import MAX_AGE_MS


def configured_policy():
    if os.environ.get("STERLING_APEX_ADAPTIVE_PREVIEW") != "1":
        return None
    # No implicit financial budget or assumed cost in a live preview.
    risk = os.environ.get("STERLING_APEX_PREVIEW_RISK_RUPEES")
    cost = os.environ.get("STERLING_APEX_PREVIEW_COST_POINTS")
    if risk is None or cost is None:
        raise ValueError("explicit preview research risk and cost required")
    try:
        return Policy(D(risk),D(cost),profit_mode="net_floor",
                      entry_delay_ms=1000,minimum_movement_to_risk=D(".50"))
    except (ValueError,ArithmeticError,TypeError) as exc:
        raise ValueError("invalid preview research policy") from exc


class LiveAdaptivePreview(OpportunityReplayEngine):
    """Reuse C5, retain only bounded active state; persist evidence via callbacks."""
    def __init__(self,universe,day,*,policy,on_signal,on_progress,
                 on_preview_signal,on_preview_progress):
        self.on_preview_signal = on_preview_signal
        self.on_preview_progress = on_preview_progress
        super().__init__(universe,day,policy=policy,on_signal=on_signal,
                         on_progress=on_progress,min_lot=1,minimum_score=D("1"))

    def _skip(self,sid,reason):
        # A continuous scanner must not accumulate every rejected episode.
        self.shadow_diagnostics["not_admitted_"+reason.lower()] += 1

    def _admit(self,sid,row):
        super()._admit(sid,row)
        token = row["token"]
        active = self.shadow_active.get(token)
        if active is None or active["signal_id"] != sid:
            return sid
        c = self.contracts[token]
        observed = self.display_options.get(token,{})
        ltp = observed.get("ltp") if observed.get("quote_ms")==row["timestamp_ms"] else None
        emission = {
            "symbol":c.symbol,"underlying":c.underlying,"token":token,
            "side":c.option_type,"exchange":c.exchange,"strike":str(c.strike),
            "expiry":c.expiry.isoformat(),"lot_size":c.lot_size,
            "entry":str(active["entry"]),"stop":str(active["initial_stop"]),
            "target":str(active["net_target"]),"targets":[str(active["net_target"])],
            "active_stop":str(active["initial_stop"]),
            "structure_level":str(active["structure_level"]),
            "planned_risk_rupees":str(active["planned_risk_rupees"]),
            "cost_points":str(self.policy.cost_points),
            "spot_at_signal":str(self.samples[token][-1].spot),
            "option_ltp":ltp,"last_observed_option_ltp":ltp,
            "option_bid":row["option_bid"],
            "timestamp_ms":row["timestamp_ms"],"last_quote_ms":row["timestamp_ms"],
            "sequence":int(sid.split(":")[2]),"target_reached":0,
            "outcome_state":"OBSERVING","signal_policy":"APEX_C5_PREVIEW_V1",
            "entry_features":row.get("entry_features",{}),
            "entry_decision_ms":row.get("entry_decision_ms",row["timestamp_ms"]),
            "execution":"NOT_MODELED",
        }
        try:
            identity = self.on_preview_signal(emission)
            if not isinstance(identity,str) or not identity:
                raise ValueError("missing durable preview identity")
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
            raise OSError("Apex preview admission persistence failed") from exc
        active["durable_id"] = identity
        active["emission"] = emission
        return sid

    def _close(self,token,state,*,bid=None,stamp=None,reason=None):
        row = self.shadow_active.get(token)
        if row is None:
            return
        sid, identity = row["signal_id"], row.get("durable_id")
        super()._close(token,state,bid=bid,stamp=stamp,reason=reason)
        result = self.shadow_results.pop(sid)
        if identity is None:
            # Failed admission was never acknowledged; do not invent a row.
            return
        progress = {"outcome_state":state,
                    "target_reached":int(result["target_observed"]),
                    "last_quote_ms":result["last_quote_ms"],
                    "outcome_at_ms":result["outcome_at_ms"],
                    "active_stop":result["stop"]}
        if reason is not None:
            progress["coverage_end_reason"] = reason
        if bid is not None:
            progress.update(exit_reference=result["exit_reference"],
                            option_bid=result["exit_reference"],
                            net_points=result["net_points"],
                            net_rupees=result["net_rupees"])
        observed = self.display_options.get(token,{})
        if observed.get("quote_ms") == result["last_quote_ms"]:
            progress["last_observed_option_ltp"] = observed.get("ltp")
        try:
            self.on_preview_progress(identity,progress)
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
            raise OSError("Apex preview outcome persistence failed") from exc

    def snapshot(self,now_ms,connected):
        result = super().snapshot(now_ms,connected)
        result["adaptive_preview"] = {
            "policy":"APEX_C5_PREVIEW_V1","execution":"NOT_MODELED",
            "diagnostics":dict(self.shadow_diagnostics),
            "active":[{**r["emission"],"signal_id":r["durable_id"],
                       "active_stop":str(r["stop"]),
                       "target_reached":int(r["target_observed"]),
                       "last_quote_ms":r["last_quote_ms"]}
                      for r in self.shadow_active.values()
                      if connected and "durable_id" in r
                      and 0 <= now_ms-r["last_quote_ms"] <= MAX_AGE_MS]}
        return result
