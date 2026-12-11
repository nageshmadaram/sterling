"""Seven matched StepUp Next qualification lanes, on real recorded ticks/quotes.

All lanes inherit the same option-depth gate, entry timing, stop/target and
premium protection. A lane manages one position to isolate selection effects.
No orders. No fabricated or interpolated prices.
"""
from collections import deque
from datetime import datetime, time
from math import isfinite
from dataclasses import fields

from app.services.stepup_unified_rank import Config, Observation, qualify
from app.services.stepup_research_book import IST, MAX_TRADE_LAG_MS
from scripts.evaluate_stepup_standalone import NO_ENTRY_AFTER, clock, ms
from scripts.stepup_next_paper_session import ConditionalPolicy

POLICIES = ("unfiltered", "majority", "market", "sector", "stock", "strict", "adaptive")


class RecordedContext:
    def __init__(self, spec, settings):
        if set(settings) != {"lookback_ms", "config"}:
            raise ValueError("freeze explicit lookback_ms and context config")
        if set(settings["config"]) != {f.name for f in fields(Config)}:
            raise ValueError("all context configuration parameters required")
        self.cfg = Config(**settings["config"])
        self.lookback = settings["lookback_ms"]
        if type(self.lookback) is not int or not 0 < self.lookback <= 3600000:
            raise ValueError("invalid context lookback")
        if not 0 < self.cfg.max_observation_age_ms < self.lookback:
            raise ValueError("bounded freshness required for observed-time replay")
        self.symbols = set(spec["symbols"])
        self.stocks = tuple(spec["sector_by_symbol"])
        self.indices = spec["index_symbols"]
        self.sectors = spec["sector_by_symbol"]
        self.history = {}
        self.cache = None

    def observe(self, symbol, sample):
        if symbol not in self.symbols or sample.source != "ticker" or sample.from_post_close_feed:
            return
        at, epoch, price = sample.received_ms, sample.ts_s, sample.ltp
        if (type(at) is not int or type(epoch) is not int or
                not 0 <= at-epoch*1000 <= MAX_TRADE_LAG_MS or
                type(price) not in (int,float) or not isfinite(price) or price <= 0):
            return
        actual = datetime.fromtimestamp(epoch, IST)
        receipt = datetime.fromtimestamp(at/1000, IST)
        if (actual.date() != receipt.date() or actual.strftime("%H:%M:%S") != sample.hms
                or not time(9,15) <= actual.time() < time(15,30)
                or receipt.time() >= time(15,30)):
            return
        hist = self.history.setdefault(symbol, deque())
        if hist and (at < hist[-1][0] or epoch < hist[-1][1]):
            return
        # Do not turn a repeated exchange timestamp into a fresh observation.
        if hist and epoch == hist[-1][1] and price == hist[-1][2]:
            return
        if hist and at == hist[-1][0]:
            hist.pop()
        hist.append((at, epoch, price))
        cutoff = at-self.lookback-self.cfg.max_observation_age_ms
        while hist and hist[0][0] < cutoff:
            hist.popleft()
        self.cache = None

    def observations(self, stamp):
        if self.cache is not None and self.cache[0] == stamp:
            return self.cache[1]
        start = stamp-self.lookback
        obs = {}
        for symbol,hist in self.history.items():
            old = next((v for v in reversed(hist) if v[0] <= start),None)
            new = next((v for v in reversed(hist) if v[0] <= stamp),None)
            if old is None or new is None or old[0] >= new[0]:
                continue
            # Both endpoint receipts and exchange timestamps must be fresh.
            age = self.cfg.max_observation_age_ms
            if not (0 <= start-old[1]*1000 <= age and 0 <= stamp-new[1]*1000 <= age):
                continue
            obs[symbol] = Observation(old[0],new[0],new[0],old[2],new[2])
        self.cache = (stamp,obs)
        return obs

    def select(self, rows, stamp, policy, mode, limit):
        return qualify(universe=self.stocks, sector_by_symbol=self.sectors,
            index_symbols=self.indices, observations=self.observations(stamp),
            candidates=rows, start_ms=stamp-self.lookback,end_ms=stamp,
            as_of_ms=stamp,cfg=self.cfg,policy=policy,mode=mode,limit=limit)


class ContextPolicy(ConditionalPolicy):
    def __init__(self, policy, context, capital, slippage_bps, emit, *, mode="unified"):
        if policy not in POLICIES or mode not in ("unified","sectoral"):
            raise ValueError("invalid comparison lane")
        self.lane = "context_" + mode + "_" + policy + "_v1"
        super().__init__("standalone_confirmed_5",capital,slippage_bps,
                         lambda e: emit({**e,"policy":self.lane}))
        self.policy = policy
        self.mode = mode
        self.context = context

    def candidate(self,row,stamp):
        if not self.eligible(row):
            return None
        try:
            received = ms(clock(row["received_at"]))
        except (KeyError,TypeError,ValueError):
            return None
        rr = row.get("reward_risk")
        if type(rr) not in (int,float) or not isfinite(rr) or rr <= 0:
            return None
        return {"symbol":row["symbol"],"side":"CE" if row["direction"]=="BUY" else "PE",
                "received_ms":received,"expires_ms":received+self.context.cfg.max_observation_age_ms,
                "reward_risk":rr,"execution_eligible":True}

    def check_intent(self, rows, stamp, reason):
        super().check_intent(rows,stamp,reason)
        if self.pending is None:
            return
        _,ident,contract,_ = self.pending
        row = rows.get(contract["symbol"])
        if row is None:
            return
        candidate = self.candidate(row,stamp)
        if candidate is None or not self.context.select([candidate],stamp,self.policy,self.mode,1)["ranked"]:
            self.cancel(stamp,"context_invalidated")

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        if self.position is not None or self.pending is not None or receipt.time() >= NO_ENTRY_AFTER:
            return
        stamp = ms(receipt)
        admitted, source = [], {}
        for row in rows.values():
            candidate = self.candidate(row,stamp)
            if candidate is None:
                continue
            ident = (row["symbol"],row["transitions"])
            c = contracts.get((row["symbol"],candidate["side"]))
            if ident in self.used or c is None:
                continue
            if self.standalone_depth((options or {}).get(c["key"]),c,receipt) is None:
                self.audit["depth_cost_or_capital_rejected"] += 1
                continue
            admitted.append(candidate)
            source[(row["symbol"],candidate["side"])] = (row,ident,c)
        decision = self.context.select(admitted,stamp,self.policy,self.mode,5 if self.mode=="unified" else 2)
        for r in decision["rejected"]:
            self.audit["qualification_"+r["reason"]] += 1
        if not decision["ranked"]:
            return
        selected = decision["ranked"][0]
        row,ident,c = source[(selected["symbol"],selected["side"])]
        self.used.add(ident)
        self.pending = (row,ident,c,stamp)
        self.audit["entry_decisions"] += 1
        self._event("ENTRY_INTENT",stamp,contract=self._contract(c),signal_id=list(ident),
                    underlying=row["ltp"],underlying_stop=row["stop"],underlying_target=row["target"],
                    reward_risk=row["reward_risk"],regime=decision["regime"],
                    qualified_count=len(decision["ranked"]),context_policy=self.policy)
