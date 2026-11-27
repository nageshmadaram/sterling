"""Join causal signal snapshots to observational labels by durable identity."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Iterable

from .calibration import Trial
from .labels import Outcome


@dataclass(frozen=True)
class ResearchRow:
    trial: Trial
    token: int
    features: dict
    paper_status: str


def assemble(run: str, session: date, events: Iterable[dict]) -> list[ResearchRow]:
    if not run or type(session) is not date:
        raise ValueError("invalid research run")
    signals, results = {}, {}
    for event in events:
        kind = event.get("kind")
        if kind not in {"PAPER_SIGNAL", "PAPER_RESULT"}:
            continue
        key = (event["token"], event["signal_sequence"])
        if any(type(x) is not int or x <= 0 for x in key):
            raise ValueError("invalid signal identity")
        index = signals if kind == "PAPER_SIGNAL" else results
        if key in index:
            raise ValueError("duplicate research event")
        if kind == "PAPER_RESULT" and key not in signals:
            raise ValueError("result without preceding signal")
        index[key] = event
    rows = []
    for (token, seq), signal in signals.items():
        snapshot = signal.get("feature_snapshot")
        if not isinstance(snapshot, dict) or snapshot.get("version") != 1 or snapshot.get("session") != session.isoformat():
            raise ValueError("missing or incompatible causal features")
        for name in ("option_bid_change", "underlying_return", "option_velocity", "acceleration", "spread"):
            try:
                value = Decimal(snapshot[name])
            except (KeyError, TypeError, InvalidOperation) as exc:
                raise ValueError("invalid feature") from exc
            if not value.is_finite():
                raise ValueError("nonfinite feature")
        for name in ("epoch", "receipt_ms", "volume_delta", "lot_size"):
            if type(snapshot.get(name)) is not int or snapshot[name] < 0:
                raise ValueError("invalid integer feature")
        if snapshot["lot_size"] == 0 or snapshot.get("option_type") not in {"CE","PE"} or not snapshot.get("underlying"):
            raise ValueError("invalid contract features")
        result = results.get((token, seq), {})
        label = result.get("target_observation")
        outcome = Outcome.CENSORED
        if label is not None:
            if not isinstance(label, dict) or label.get("version") != 1:
                raise ValueError("incompatible target observation")
            outcome = Outcome(label["outcome"])
        status = result.get("status", "UNRESOLVED")
        if status not in {"CLOSED", "NO_FILL", "UNRESOLVED"}:
            raise ValueError("invalid paper status")
        rows.append(ResearchRow(Trial(f"{run}:{token}:{seq}", session, outcome),
                                token, dict(snapshot), status))
    return rows
