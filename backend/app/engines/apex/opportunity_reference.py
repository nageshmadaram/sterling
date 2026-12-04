"""Independent offline entry discovery; scores are not calibrated probabilities."""
from decimal import Decimal as D
from statistics import median

from .adaptive_reference import AdaptiveReplayEngine
from .live_signals import MAX_AGE_MS
from .scanner import _decimal

HORIZONS = (5000, 10000, 20000)


def entry_features(samples, *, side, entry, bid, tick, costs):
    """Use only past observations at or before each horizon boundary."""
    if side not in {"CE","PE"} or not samples:
        return None
    end = samples[-1]
    friction = entry-bid+costs+tick
    if friction <= 0:
        return None
    direction = D(1) if side == "CE" else D(-1)
    changes, stock_returns = [], []
    for horizon in HORIZONS:
        earlier = next((s for s in reversed(samples)
                        if s.ms <= end.ms-horizon),None)
        if earlier is None or end.ms-horizon-earlier.ms > MAX_AGE_MS:
            return None
        changes.append(end.bid-earlier.bid)
        stock_returns.append(direction*(end.spot/earlier.spot-1))
    return {"horizons_ms":list(HORIZONS),
            "bid_changes":[str(v) for v in changes],
            "directional_stock_returns":[str(v) for v in stock_returns],
            "movement_to_friction":str(median(changes)/friction),
            "median_directional_stock_return":str(median(stock_returns)),
            "entry_spread":str(entry-bid)}


class OpportunityReplayEngine(AdaptiveReplayEngine):
    """Independent causal momentum entry scenario plus adaptive risk.

    Baseline remains unchanged. A monotone sequence of qualifying observations
    creates one episode; no attempt to represent concurrent portfolio capital.
    """

    def __init__(self, universe, day, *, policy, on_signal, on_progress,
                 min_lot=1, minimum_score=D("1")):
        self.minimum_score = _decimal(minimum_score)
        if self.minimum_score <= 0 or policy.window_ms < max(HORIZONS)+MAX_AGE_MS:
            raise ValueError("invalid entry research parameters")
        self.qualifying = set()
        self.last_volume = {}
        self.pending_entry = {}
        super().__init__(universe,day,policy=policy,on_signal=on_signal,
                         on_progress=on_progress,min_lot=min_lot)

    def _register(self,row):
        # Baseline is a comparator, not a candidate generator.
        return self._baseline_signal(row)

    def _cancel_entry(self,token,reason):
        pending = self.pending_entry.pop(token,None)
        if pending is not None:
            self._skip(pending["sid"],reason)

    def _clear_option_history(self,token):
        self._cancel_entry(token,"ENTRY_COVERAGE_INTERRUPTED")
        super()._clear_option_history(token)
        self.qualifying.discard(token)
        self.last_volume.pop(token,None)

    def reset(self,reason="STREAM_RESET_OR_SHUTDOWN"):
        for token in list(self.pending_entry):
            self._cancel_entry(token,"ENTRY_STREAM_RESET")
        super().reset(reason=reason)
        self.qualifying.clear()
        self.last_volume.clear()

    def _observe_outcome(self,token,candidate,frame,now_ms):
        had_shadow = token in self.shadow_active
        previous = self.samples.get(token)
        stamp = frame.received_unix_ms
        volume = frame.snapshot.tick.get("volume_traded")
        prior_volume = self.last_volume.get(token)
        if (previous and not 0 <= stamp-previous[-1].ms <= MAX_AGE_MS
                or type(volume) is not int or volume < 0
                or prior_volume is not None and volume < prior_volume):
            self._clear_option_history(token)
            self._close(token,"COVERAGE_INTERRUPTED",reason="ENTRY_HISTORY_DISCONTINUITY")
            prior_volume = None
        super()._observe_outcome(token,candidate,frame,now_ms)
        h = self.samples.get(token)
        if not h:
            return
        if type(volume) is not int or volume < 0:
            self._clear_option_history(token)
            return
        self.last_volume[token] = volume
        c = candidate.contract
        entry,bid = candidate.depth.worst_buy,candidate.depth.worst_sell
        f = entry_features(h,side=c.option_type,entry=entry,bid=bid,
                           tick=c.tick,costs=self.policy.cost_points)
        if f is None:
            self._cancel_entry(token,"ENTRY_FEATURES_UNAVAILABLE")
            self.qualifying.discard(token)
            self.shadow_diagnostics["entry_warmup"] += 1
            return
        self.shadow_diagnostics["entry_feature_samples"] += 1
        # Explicit uncalibrated scenario: broad momentum, positive latest
        # horizon, directionally supportive cash stock and fresh volume.
        # No absolute spread ceiling, lot ranking or two-rising-leg rule.
        eligible = (D(f["movement_to_friction"]) >= self.minimum_score
                    and D(f["bid_changes"][0]) > 0
                    and D(f["median_directional_stock_return"]) > 0)
        if not eligible:
            self._cancel_entry(token,"ENTRY_MOMENTUM_INVALIDATED")
            self.qualifying.discard(token)
            self.shadow_diagnostics["entry_not_qualified"] += 1
            return
        pending = self.pending_entry.get(token)
        if pending is not None:
            elapsed = stamp-pending["stamp"]
            if not 0 <= elapsed <= self.policy.entry_deadline_ms:
                self._cancel_entry(token,"ENTRY_DELAY_DEADLINE")
            elif elapsed >= self.policy.entry_delay_ms:
                if entry > pending["ask"]+self.policy.max_entry_chase_points:
                    self._cancel_entry(token,"ENTRY_PRICE_CHASE")
                else:
                    self.pending_entry.pop(token)
                    self._admit(pending["sid"],{
                        "token":token,"timestamp_ms":stamp,"entry":str(entry),
                        "option_bid":str(bid),"entry_features":f,
                        "entry_decision_ms":pending["stamp"],"decision_ask":str(pending["ask"])})
            return
        if token in self.qualifying or had_shadow or token in self.shadow_active:
            return
        # A qualifying episode can wait for a new volume observation before
        # admission; never assert a volume increase from missing data.
        if prior_volume is None or volume <= prior_volume:
            self.shadow_diagnostics["entry_waiting_volume"] += 1
            return
        self.qualifying.add(token)
        sid = f"opportunity:{token}:{frame.sequence}:{stamp}"
        row = {"token":token,"timestamp_ms":stamp,"entry":str(entry),
               "option_bid":str(bid),"entry_features":f}
        if self.policy.entry_delay_ms:
            self.pending_entry[token] = {"sid":sid,"stamp":stamp,"ask":entry}
            self.shadow_diagnostics["entry_delay_requested"] += 1
        else:
            self._admit(sid,row)

    def advance_clock(self,now_ms):
        super().advance_clock(now_ms)
        for token,pending in list(self.pending_entry.items()):
            if not 0 <= now_ms-pending["stamp"] <= self.policy.entry_deadline_ms:
                self._cancel_entry(token,"ENTRY_DELAY_DEADLINE")

    def research_report(self):
        for token in list(self.pending_entry):
            self._cancel_entry(token,"ENTRY_TAPE_ENDED")
        report = super().research_report()
        report.update(policy="INDEPENDENT_MULTI_HORIZON_ENTRY_V1",
                      entry_scope="INDEPENDENT_RECORDED_UNIVERSE",
                      minimum_score=str(self.minimum_score),
                      score_semantics="HISTORICAL_MOVEMENT_TO_FRICTION_NOT_EXPECTANCY")
        return report
