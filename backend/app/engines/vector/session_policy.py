"""Calendar-derived exit supervision timing, separate from chart evidence.

No default exit buffer is invented. The caller must provide an explicit
research policy, and the worker validates its session against the existing
exchange calendar. Unknown or special sessions fail closed.
"""
from dataclasses import dataclass
from datetime import datetime,time,timedelta,date
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .candles import Session

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Timing:
    sessions_held:int
    entry_session_ending:bool
    intraday_exit_deadline:bool


@dataclass(frozen=True)
class SessionPolicy:
    session:Session
    exit_buffer_seconds:float

    def verify(self,*,trading_day,close_time,special):
        s=self.session
        if (not _aware(s.start) or not _aware(s.end)
                or not _positive(self.exit_buffer_seconds)):
            raise ValueError("invalid research session policy")
        a,b=s.start.astimezone(IST),s.end.astimezone(IST)
        if (a.date()!=b.date() or a.time()!=time(9,15)
                or special(a.date()) is not None
                or trading_day(a.date(),"NFO") is not True
                or b.time()!=close_time(a.date(),"NFO")
                or not 0<self.exit_buffer_seconds<(b-a).total_seconds()):
            raise ValueError("unverified regular derivative session")

    def timing(self,entry_timestamp_ms:int,now:datetime,*,trading_day,special):
        if (type(entry_timestamp_ms) is not int or entry_timestamp_ms<=0
                or not _aware(now) or not self.session.start<=now<self.session.end):
            raise ValueError("invalid supervision time")
        first=datetime.fromtimestamp(entry_timestamp_ms/1000,IST)
        today=now.astimezone(IST).date()
        if first>now or (today-first.date()).days>730:
            raise ValueError("unverified holding interval")
        sessions=0
        for i in range((today-first.date()).days+1):
            d=first.date()+timedelta(days=i)
            if special(d) is not None:
                raise ValueError("special-session holding interval unverified")
            active=trading_day(d,"NFO")
            if type(active) is not bool:
                raise ValueError("calendar coverage unknown")
            if d in (first.date(),today) and not active:
                raise ValueError("entry or current date not a trading session")
            sessions+=int(active)
        deadline=now>=self.session.end-timedelta(seconds=self.exit_buffer_seconds)
        return Timing(sessions,sessions==1 and deadline,deadline)
