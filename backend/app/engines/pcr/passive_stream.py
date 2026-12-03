"""Passive research tap on the existing account-bound Kite stream.

No broker I/O, subscription changes, DB writes or strategy evaluation in the
reader. An explicit server-side consumer must enroll verified tokens, drain
and persist outside the reader. Not a public API or auto-start service.
"""
from dataclasses import dataclass
import secrets
import time

from app.engines.apex.capture import Capture

MAX_TAPS = 4
MAX_TOKENS = 64
MAX_BUFFER = 2048
MAX_DURATION_MS = 300_000


@dataclass
class Tap:
    owner: str
    account: str
    identity: str
    capture: Capture
    deadline_ms: int
    pending: tuple = ()
    invalidated: bool = False
    flushing: bool = False


_taps = {}


def start(owner, account, tokens, subscribed, *, connected, capacity=MAX_BUFFER, duration_ms=MAX_DURATION_MS):
    if not all(isinstance(x,str) and 0<len(x)<=128 for x in (owner,account)):
        raise ValueError("Account-bound research identity required")
    if (not isinstance(tokens,(tuple,list)) or not 1<=len(tokens)<=MAX_TOKENS
            or any(type(x) is not int or x<=0 for x in tokens) or len(set(tokens))!=len(tokens)
            or not set(tokens).issubset(subscribed)):
        raise ValueError("Only explicitly selected existing subscription tokens allowed")
    if type(capacity) is not int or not 1<=capacity<=MAX_BUFFER or type(duration_ms) is not int or not 1<=duration_ms<=MAX_DURATION_MS:
        raise ValueError("Invalid passive capture bounds")
    if connected is not True or owner in _taps or len(_taps)>=MAX_TAPS:
        raise ValueError("Passive capture unavailable or capacity reached")
    cap=Capture(tokens,capacity,forward_partial_ticks=True)
    cap.transition(True)
    tap=Tap(owner,account,secrets.token_hex(16),cap,time.monotonic_ns()//1_000_000+duration_ms)
    _taps[owner]=tap
    return status(owner,account)


def binding(owner,account):
    t=_taps.get(owner)
    if t is None or t.account!=account:
        raise ValueError("Passive capture account mismatch or unavailable")
    return t


def transition(owner,account,connected):
    t=_taps.get(owner)
    if t is not None and t.account==account and not t.invalidated:
        t.capture.transition(connected)


def invalidate(owner):
    t=_taps.get(owner)
    if t is not None:
        t.invalidated=True
        t.capture.transition(False)


def subscription_removed(owner,tokens):
    t=_taps.get(owner)
    if t is not None and t.capture.tokens.intersection(tokens):
        invalidate(owner)


def push(owner,account,ticks,*,received_ms,unix_ms):
    t=_taps.get(owner)
    if t is None or t.account!=account or t.invalidated:
        return
    if received_ms>=t.deadline_ms:
        invalidate(owner)
        return
    try:
        t.capture.push(ticks,received_ms=received_ms,unix_ms=unix_ms)
    except Exception:
        invalidate(owner)


def status(owner,account):
    t=binding(owner,account)
    if time.monotonic_ns()//1_000_000>=t.deadline_ms:
        invalidate(owner)
    return {"capture_id":t.identity,"account_id":account,**t.capture.status(),
            "invalidated":t.invalidated,"pending_persistence":len(t.pending),
            "new_subscriptions":0,"provider_capacity_verified":False,
            "wire_arrival_verified":False,"exchange_sequence_verified":False}


def stage(owner,account):
    """Retain the staged batch until the consumer confirms durable persistence."""
    t=binding(owner,account)
    if not t.pending:
        t.pending=t.capture.drain()
    return t.identity,t.pending


def acknowledge(owner,account,capture_id,frames):
    t=binding(owner,account)
    if t.identity!=capture_id or t.pending is not frames:
        raise ValueError("Passive capture acknowledgement mismatch")
    t.pending=()


def close(owner,account):
    t=binding(owner,account)
    invalidate(owner)
    if t.flushing or t.pending or t.capture.status()["buffered"]:
        raise ValueError("Persist buffered frames before closing")
    del _taps[owner]


def clear():
    """Test/reset hook; never called to silently discard running capture data."""
    _taps.clear()
