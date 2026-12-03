"""Normalize the existing Kite capture into causal, paired research quotes.

No network calls, no signal publication. Reconnect, overflow, missing clocks,
partial packets and sequence gaps invalidate observations rather than fill them.
"""
from datetime import datetime, timezone
from . import _aware, _positive
from .kite_data import ListedOption, Underlying, option_book
from .scanner import Spot


class Feed:
    def __init__(self,underlyings: tuple[Underlying,...],contracts: tuple[ListedOption,...]):
        self.underlyings={x.token:x for x in underlyings}
        self.contracts={x.token:x for x in contracts}
        if (len(self.underlyings)!=len(underlyings) or len(self.contracts)!=len(contracts)
                or set(self.underlyings)&set(self.contracts)
                or not 1<=len(self.underlyings)+len(self.contracts)<=512):
            raise ValueError("invalid feed universe")
        self.epoch=None
        self.sequence=None
        self.spots={}
        self.books={}
        self.last_received=None
        self.discontinuities=0

    def invalidate(self):
        self.spots.clear()
        self.books.clear()
        self.discontinuities+=1

    def accept(self,frame) -> bool:
        """Accept one frame from the authenticated, account-bound capture."""
        s=frame.snapshot
        if (type(frame.sequence) is not int or frame.sequence<=0
                or type(s.epoch) is not int or s.epoch<0
                or type(frame.received_unix_ms) is not int or frame.received_unix_ms<=0):
            self.invalidate()
            return False
        if self.sequence is not None and frame.sequence<=self.sequence:
            self.invalidate()
            return False
        if (self.epoch!=s.epoch or (self.sequence is not None and frame.sequence!=self.sequence+1)
                or (self.last_received is not None and frame.received_unix_ms<self.last_received)):
            self.invalidate()
        self.epoch=s.epoch
        self.sequence=frame.sequence
        self.last_received=frame.received_unix_ms
        t=s.tick
        token=t.get("instrument_token")
        if type(token) is not int or token not in self.underlyings and token not in self.contracts:
            return False
        previous=self.spots.get(token) or self.books.get(token)
        self.spots.pop(token,None)
        self.books.pop(token,None)
        exchange=t.get("exchange_timestamp")
        if (type(exchange) is not int or exchange<=0
                or exchange*1000>frame.received_unix_ms or t.get("mode")!="full"):
            return False
        try:
            received=datetime.fromtimestamp(frame.received_unix_ms/1000,timezone.utc)
            stamped=datetime.fromtimestamp(exchange,timezone.utc)
        except (ValueError,OverflowError,OSError):
            return False
        if previous and stamped<previous.exchange_at:
            return False
        if token in self.underlyings:
            u=self.underlyings[token]
            if not _positive(t.get("last_price")):
                return False
            if t.get("tradable") is not (u.asset=="STOCK"):
                return False
            self.spots[token]=Spot(u.symbol,token,t["last_price"],received,stamped)
        else:
            if t.get("tradable") is not True:
                return False
            c=self.contracts[token]
            q=option_book(c,{**dict(t),"timestamp":stamped},received)
            if q is None:
                return False
            self.books[token]=q
        return True

    def paired(self,underlying_token: int,now: datetime,*,max_age: float,max_skew: float):
        """Return only fresh contemporaneous observed references."""
        if not _aware(now) or not _positive(max_age) or not _positive(max_skew):
            return None,()
        s=self.spots.get(underlying_token)
        if not s or not s.exchange_at<=s.observed_at<=now or (now-s.exchange_at).total_seconds()>max_age:
            return None,()
        return s,tuple(q for q in self.books.values()
                     if q.underlying==s.underlying and q.exchange_at<=q.observed_at<=now
                     and (now-q.exchange_at).total_seconds()<=max_age
                     and abs((q.exchange_at-s.exchange_at).total_seconds())<=max_skew)
