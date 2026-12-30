"""Read-only, account-bound PCR provider boundary; no fallback or orders.

Capabilities describe implemented operations, never entitlement. Rights remain
unknown unless a trusted caller supplies separately reviewed evidence. Native
quote/history payloads are tagged, not silently relabelled as strategy evidence.
"""
from app.services import scanner_reads
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from app.services.research_workspace import ResearchError


@dataclass(frozen=True)
class Scope:
    provider: str
    owner: str
    account: str

    def __post_init__(self):
        if self.provider not in ("kite","dhan","fyers","upstox","truedata") or any(
                not isinstance(v,str) or not 1<=len(v)<=128 for v in (self.owner,self.account)):
            raise ResearchError("Explicit single-provider account scope required")


@dataclass(frozen=True)
class Capabilities:
    master: bool
    quote: bool
    historical: bool
    passive_stream: bool
    oi_event_time: bool = False
    wire_receipt_time: bool = False
    raw_iv: bool = False
    entitlement_verified: bool = False
    retention_verified: bool = False


@dataclass(frozen=True)
class Payload:
    scope: Scope
    kind: str
    data: object
    # Decoded provider values still require their field/clock admission adapter.
    normalized_strategy_evidence: bool = False

    def require_scope(self, scope):
        if scope!=self.scope:
            raise ResearchError("PCR provider/account mixing refused")
        return self.data


class ResearchProvider(Protocol):
    scope: Scope
    capabilities: Capabilities
    async def master(self, venue: str) -> Payload: ...
    async def quote(self, instruments: tuple[str,...]) -> Payload: ...
    async def historical(self, token: int, interval: str, start: str, end: str) -> Payload: ...
    async def start_passive(self, tokens: tuple[int,...], *, capacity: int, duration_ms: int) -> Payload: ...


class KiteResearchProvider:
    """Wrap an already authenticated/account-checked client. No session creation.

    The trusted admission callback must recheck the scope before and after each
    acquisition. Passive streaming must be the existing bounded tap callback;
    this object has no broker subscribe or order method.
    """
    def __init__(self, scope, client, check, *, passive=None, stop_passive=None):
        if not isinstance(scope,Scope) or scope.provider!="kite" or not callable(check):
            raise ResearchError("Authenticated Kite provider binding required")
        if (passive is None)!=(stop_passive is None) or (passive is not None and (not callable(passive) or not callable(stop_passive))):
            raise ResearchError("Passive tap requires a reconciliation callback")
        self.scope,self._client,self._check,self._passive=scope,client,check,passive
        self._stop_passive=stop_passive
        self.capabilities=Capabilities(True,True,True,passive is not None)

    async def _read(self, kind, operation):
        await self._check(self.scope)
        data=await operation()
        await self._check(self.scope)
        return Payload(self.scope,kind,data)

    async def master(self, venue):
        if venue not in ("NSE","NFO","BSE","BFO"):
            raise ResearchError("Unsupported PCR master venue")
        return await self._read("master",lambda:self._client.get_pcr_instrument_master(venue))

    async def quote(self, instruments):
        if not isinstance(instruments,tuple) or not 1<=len(instruments)<=250 or len(set(instruments))!=len(instruments) or any(
                not isinstance(x,str) or len(x)>150 or x.split(":",1)[0] not in ("NSE","NFO","BSE","BFO") or ":" not in x or not x.split(":",1)[1] for x in instruments):
            raise ResearchError("Bounded exact provider quote identities required")
        return await self._read("quote",lambda:scanner_reads.quotes(self._client, instruments))

    async def historical(self, token, interval, start, end):
        if type(token) is not int or not 0<token<2**53 or interval!="5minute" or not all(isinstance(s,str) and 1<=len(s)<=40 for s in (start,end)):
            raise ResearchError("Explicit bounded historical context required")
        try:
            a,b=datetime.fromisoformat(start),datetime.fromisoformat(end)
            if not 0<=(b-a).total_seconds()<=31*86400:raise ValueError()
        except (TypeError,ValueError):
            raise ResearchError("Historical context must be an ordered range of at most 31 days") from None
        return await self._read("historical",lambda:scanner_reads.history(self._client, token,interval,start,end))

    async def start_passive(self, tokens, *, capacity, duration_ms):
        if (self._passive is None or not isinstance(tokens,tuple) or not 1<=len(tokens)<=64
                or len(set(tokens))!=len(tokens) or any(type(t) is not int or not 0<t<2**53 for t in tokens)
                or type(capacity) is not int or not 1<=capacity<=2048
                or type(duration_ms) is not int or not 1<=duration_ms<=300000):
            raise ResearchError("Approved existing-stream tap unavailable")
        await self._check(self.scope)
        data=await self._passive(self.scope,tokens,capacity=capacity,duration_ms=duration_ms)
        try:
            await self._check(self.scope)
        except BaseException:
            # The injected stop callback must stop ingress without writing new
            # unapproved observations and preserve unresolved capture evidence.
            await self._stop_passive(self.scope,data)
            raise
        return Payload(self.scope,"passive_stream",data)


def select(provider, *args, **kwargs):
    if provider!="kite":
        raise ResearchError("PCR provider adapter is not enabled; no fallback")
    return KiteResearchProvider(*args,**kwargs)
