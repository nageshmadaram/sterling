"""Observed PHP benchmark with the same conditional paper execution policy.

Reference output is read only by this isolated comparator. It is NOT the
original PHP server code or its broker execution. The matched comparison
uses identical contracts, affordability, friction, initial premium-risk
threshold, exit timing and one-position budgets. Only signal admission
differs: observed PHP transitions versus independent confirmed exhaustion.
"""
from collections import Counter
from datetime import datetime
from scripts.evaluate_stepup_standalone import FreshTickerBook, ReferenceBook, IST, clock, ms
from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES

NAME = "php_observed_initial_conditional_v1"


class PairedReferenceSession:
    def __init__(self, day, contracts, capital, bps, emit):
        self.ref = ReferenceBook(day)
        self.prices = FreshTickerBook(day)
        self.contracts = contracts
        self.policy = ExhaustionPolicy(LANES[0], capital, bps,
                                       lambda e: emit({**e,"policy":NAME}))
        self.audit = Counter()
        self.last_source = None
        self.request_rows = None

    def rows(self, now):
        # The PHP comparator has no independent Next momentum gate.
        return {s:{**r,"status":"WATCH" if r["data_eligible"] else "WAIT"}
                for s,r in self.ref.rows(self.prices.rows(now),now).items()}

    def source(self, record):
        now = clock(record["response_received"])
        if now.date()!=self.ref.day or (self.last_source and now<self.last_source):
            raise ValueError("noncausal PHP observation")
        self.last_source=now
        if record.get("complete") is True:
            self.ref.observe(record)
        else:
            self.audit["incomplete_source_frames"]+=1
            self.ref.latest.clear()
        self.policy.check_intent(self.rows(now),ms(now),"observed_php_state_invalidated")

    def tick(self, symbol, sample):
        self.prices.observe(symbol,sample)
        self.policy.monitor(symbol,sample,self.prices)
        if self.policy.pending and self.policy.pending[2]["symbol"]==symbol:
            now=datetime.fromtimestamp(sample.received_ms/1000,IST)
            self.policy.check_intent(self.rows(now),sample.received_ms,"php_underlying_invalidated")

    def begin(self, started):
        if self.request_rows is not None:
            raise ValueError("overlapping PHP benchmark requests")
        self.request_rows=self.rows(started)
        self.policy.check_intent(self.request_rows,ms(started),"php_state_invalid_at_request")
        # Existing positions exit on underlying/depth/time, not missing PHP labels.
        self.policy.before_frame(self.prices.rows(started),started)

    def end(self, started, receipt, options):
        if self.request_rows is None:
            raise ValueError("missing PHP benchmark request")
        rows=self.rows(receipt)
        self.policy.receive(self.request_rows,rows,options,started,receipt)
        self.request_rows=None
        self.policy.decide(rows,self.contracts,receipt,options=options)

    def finish(self, stamp):
        if self.request_rows is not None:
            raise ValueError("unclosed PHP benchmark request")
        self.policy.finish(stamp)
        return {"policy":NAME,"premarket_baseline_symbols":len(self.ref.baseline),
                "observed_session_symbols":len(self.ref.last),
                "source_audit":dict(self.ref.stats+self.audit),
                "result":self.policy.result(),
                "qualification":"Observed PHP signals only; same conditional initial-only option execution as Next. Not PHP source parity."}
