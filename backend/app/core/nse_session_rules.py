"""Date-effective NSE continuous-session rules for ordinary trading days.

NSE CMTR/77355 and FAOP/77356 (2026-11-06), implementing SEBI
HO/47/11/11(3)2025-MRD-POD2/I/23843/2026 (2026-10-15).
Only NSE/NFO. No special-session, holiday, broker RMS or order authority.
Callers must separately establish a verified trading day and instrument metadata.
"""
from datetime import date, time
from typing import Literal

CAS_START = date(2026, 8, 3)
CAS_REVISION = date(2026, 12, 7)
POLICY_VERSION = "nse-cas-2026-12-07-v1"
ContractKind = Literal["index", "stock"]


def cash_continuous_close(day: date, *, cas_eligible: bool) -> time:
    if type(cas_eligible) is not bool:
        raise ValueError("explicit cash CAS eligibility required")
    if CAS_START <= day < CAS_REVISION and cas_eligible:
        return time(15, 15)
    return time(15, 30)


def derivative_continuous_close(
    day: date, *, kind: ContractKind, expiry: date
) -> time:
    if kind not in ("index", "stock"):
        raise ValueError("verified derivative kind required")
    if type(expiry) is not date or expiry < day:
        raise ValueError("valid non-expired contract expiry required")
    if day < CAS_START:
        return time(15, 30)
    if day < CAS_REVISION:
        return time(15, 40)
    if kind == "index" and expiry == day:
        return time(15, 30)
    return time(15, 45)


def paired_continuous_close(
    day: date, *, kind: ContractKind, expiry: date
) -> time:
    """Cash/index signal and derivative execution share only the overlap."""
    return min(
        cash_continuous_close(day, cas_eligible=kind == "stock"),
        derivative_continuous_close(day, kind=kind, expiry=expiry),
    )


def settlement_reference_window(day: date) -> tuple[time, time]:
    """Revised expiry reference window; not a settlement price calculator."""
    if day < CAS_REVISION:
        raise ValueError("revised VWAP window not applicable")
    return time(15, 0), time(15, 30)
