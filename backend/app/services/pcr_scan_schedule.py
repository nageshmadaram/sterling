"""Necessary timing bounds for serial PCR research acquisition.

No broker calls, grants, credentials, or orders. A feasible lower bound is
not a guarantee: provider and database latency still consume the budget.
"""
from dataclasses import dataclass

INTERVAL_SECONDS=35
MAX_EVALUATIONS=1024


@dataclass(frozen=True)
class Schedule:
    deadline_ms:int
    evaluations:int
    minimum_duration_ms:int


def admit(*,now_ms,plans,sweeps,delay_seconds,limit_seconds,grant_deadline_ms=None,session_deadline_ms=None):
    values=(now_ms,plans,sweeps,delay_seconds,limit_seconds)
    if (any(type(v) is not int for v in values) or now_ms<=0 or not 1<=plans<=1024
            or not 1<=sweeps<=32 or plans*sweeps>MAX_EVALUATIONS
            or not 0<=delay_seconds<=60 or not 1<=limit_seconds<=21600):
        raise ValueError("Explicit bounded serial scan schedule required")
    deadline=now_ms+limit_seconds*1000
    for d in (grant_deadline_ms,session_deadline_ms):
        if d is not None:
            if type(d) is not int or d<=now_ms:
                raise ValueError("Regular research session or authorization already ended")
            deadline=min(deadline,d)
    evaluations=plans*sweeps
    duration=(delay_seconds+(3*evaluations-1)*INTERVAL_SECONDS)*1000
    if now_ms+duration>=deadline:
        raise ValueError("Requested serial scan cannot fit remaining session or authorization budget; reduce plans, page size or sweeps")
    return Schedule(deadline,evaluations,duration)
