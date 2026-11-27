"""Out-of-sample evidence for Apex; no fabricated model scores.

Each row represents one predeclared paper signal, including nonfills and
unresolved paths. Split by entire session, never by shuffled ticks.
This is a descriptive baseline, not a calibrated live probability.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Trial:
    session: date
    identity: str
    status: str
    gross_points: Decimal | None = None
    net_inr: Decimal | None = None

    def __post_init__(self):
        if not self.identity or self.status not in {"CLOSED","NO_FILL","UNRESOLVED","ABSTAIN"}:
            raise ValueError("invalid trial")
        if self.status == "CLOSED":
            if any(not isinstance(v,Decimal) or not v.is_finite()
                   for v in (self.gross_points,self.net_inr)):
                raise ValueError("closed trial lacks finite outcomes")
        elif self.gross_points is not None or self.net_inr is not None:
            raise ValueError("unobserved trial cannot have realized P&L")


def summarize(rows):
    rows = tuple(rows)
    ids = {(r.session,r.identity) for r in rows}
    if len(ids) != len(rows):
        raise ValueError("duplicate trial")
    closed = [r for r in rows if r.status == "CLOSED"]
    unresolved = sum(r.status == "UNRESOLVED" for r in rows)
    no_fill = sum(r.status == "NO_FILL" for r in rows)
    abstained = sum(r.status == "ABSTAIN" for r in rows)
    wins = sum(r.net_inr > 0 for r in closed)
    points = sum(r.gross_points >= 1 for r in closed)
    total = sum((r.net_inr for r in closed),Decimal(0))
    n = len(rows)
    return {"signals":n,"closed":len(closed),"no_fill":no_fill,
            "unresolved":unresolved,"abstained":abstained,"sessions":len({r.session for r in rows}),
            "profitable_closed":wins,"one_point_closed":points,
            "net_observed_inr":str(total),
            "observed_net_per_signal_inr":str(total/n) if n and not unresolved else None,
            "point_capture_lower":str(Decimal(points)/n) if n else None,
            "point_capture_upper":str(Decimal(points+unresolved)/n) if n else None,
            "calibrated":False,"live_eligible":False}


def holdout(rows, *, first_test_day: date):
    """Separate development and later test sessions; no optimization here."""
    rows = tuple(rows)
    development = tuple(r for r in rows if r.session < first_test_day)
    test = tuple(r for r in rows if r.session >= first_test_day)
    if not development or not test:
        raise ValueError("development and later test sessions required")
    return {"development":summarize(development),"holdout":summarize(test),
            "live_eligible":False}
