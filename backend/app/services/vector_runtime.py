"""Explicit in-process provisioning for quote-only VECTOR research.

Nothing auto-starts on import. A trusted server-side caller supplies the
reviewed playbook policies and evidence providers; this module exposes no
HTTP start or order route. Scope, login, and current credential generation
are checked before and after every provider request.
"""
import asyncio
from dataclasses import dataclass
from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
from app.core.state_paths import state_path
from app.core.runtime_identity import running_sha
from app.core.exchange_calendar import special_session
from app.services.kite_engine.market_hours import is_trading_day,continuous_close
from app.services.exchanges.kite import accounts
from app.engines.vector import _positive
from app.engines.vector.candles import Session
from app.engines.vector.journal import Journal,scope_key
from app.engines.vector.scanner import Scanner
from app.engines.vector.universe import discover_universe
from app.engines.vector.research_cycle import Cycle,_option_policy
from app.engines.vector.publication import Approval,signals as project_signals
from app.engines.vector.automatic_management import Provider as ManagementProvider
from app.services.vector_worker import Plan,Worker

IST=ZoneInfo("Asia/Kolkata")
_states={}
_lock=asyncio.Lock()


def journal():
    return Journal(state_path("data/vector-signals.sqlite3"))


def _active(owner,account):
    a=accounts.get_active(owner)
    if (a is None or a.user_id!=owner or str(a.id)!=account or a.is_paper
            or accounts.is_sim_account(a) or not a.connected or not a.token_is_live
            or type(a.last_login_at_ms) is not int or a.last_login_at_ms<=0):
        raise ValueError("verified active research account required")
    return a


class MarketReads:
    """Narrow interface for provider/cycle: no mutation or order methods."""
    def __init__(self,owner,account,client,stamp):
        self._owner=owner
        self._account=account
        self._client=client
        self._stamp=stamp

    def current(self):
        a=_active(self._owner,self._account)
        if (a.last_login_at_ms!=self._stamp
                or not accounts.client_is_current(self._client,user_id=self._owner)):
            raise ValueError("market-data identity changed")

    async def _read(self,method,*args):
        self.current()
        value=await getattr(self._client,method)(*args)
        self.current()
        return value

    async def get_apex_instrument_master(self,exchange):
        if exchange not in ("NSE","NFO"):
            raise ValueError("unsupported exchange")
        return await self._read("get_apex_instrument_master",exchange)

    async def get_quote(self,keys):
        return await self._read("get_quote",keys)

    async def get_historical(self,*args):
        return await self._read("get_historical",*args)


@dataclass
class Running:
    account:str
    stamp:int
    worker:Worker
    stop:asyncio.Event
    task:asyncio.Task
    missing:tuple[str,...]
    approval:Approval|None=None


async def start(owner,account,*,stocks,indices,last_holding_dates,strikes_per_side,
                max_tokens,scan_policy,management_policy,plan_factory,context_factory,
                management_provider,exit_buffer_seconds,quote_age_seconds,
                idle_seconds,worker_poll_seconds,history_poll_seconds,
                settle_seconds,management_seconds,active_limit,
                publication_approval:Approval|None=None,management_evidence_policy=None,
                clock=lambda:datetime.now(IST)):
    """Provision a single bounded in-process research worker.

    The factories must bind the verified universe and supplied read-only
    client to source evidence. They are not client-configurable callbacks.
    """
    async with _lock:
        if any(not s.task.done() or s.worker.cleanup_required for s in _states.values()):
            raise ValueError("existing VECTOR worker or cleanup required")
        a=_active(owner,account)
        stamp=a.last_login_at_ms
        client=await accounts.acquire_client(a)
        reads=MarketReads(owner,account,client,stamp)
        reads.current()
        now=clock().astimezone(IST)
        if publication_approval is not None and (not isinstance(publication_approval,Approval)
                or not publication_approval.valid(owner,account,running_sha(),now)):
            raise ValueError("signal publication approval does not match this release or scope")
        day=now.date()
        if special_session(day) is not None or not is_trading_day(day,"NFO"):
            raise ValueError("regular research session required")
        session=Session(datetime.combine(day,time(9,15),IST),
                        datetime.combine(day,continuous_close(day,"NFO"),IST))
        if not session.start<=now<session.end:
            raise ValueError("continuous session required")
        ledger=journal()
        active=ledger.open_entries(owner,account,limit=active_limit) if ledger.path.exists() else ()
        universe=await discover_universe(reads,stocks=stocks,indices=indices,
            last_holding_dates=last_holding_dates,strikes_per_side=strikes_per_side,
            max_tokens=max_tokens,max_age_seconds=quote_age_seconds,
            active_entries=active,clock=clock)
        reads.current()
        plans=tuple(plan_factory(universe,session))
        expected={b.token:b for b in universe.bindings}
        if not plans or any(expected.get(p.buffer.binding.token)!=p.buffer.binding for p in plans):
            raise ValueError("research plan does not match discovered universe")
        scanner=Scanner(ledger,owner,account,scan_policy)
        provider=context_factory(reads,universe,session)
        if management_provider is None:
            management_provider=ManagementProvider({p.buffer.binding.token:p.buffer for p in plans},
                                                   management_evidence_policy)
        cycle=Cycle(scanner,reads,plans,provider,management_provider,management_policy,
            clock=clock,poll_seconds=history_poll_seconds,settle_seconds=settle_seconds,
            management_seconds=management_seconds,max_quote_age_seconds=quote_age_seconds,
            active_limit=active_limit)
        async def sampled(*args):
            # Authoritative provider cycle is the only admission path.
            return None
        worker=Worker(Plan(owner,account,scan_policy.revision,universe.bindings,
            universe.contracts,session,quote_age_seconds,idle_seconds,
            worker_poll_seconds,exit_buffer_seconds=exit_buffer_seconds,
            expected_login_stamp=stamp),
            sampled,clock=clock,cycle=cycle)
        reads.current()
        if not session.start<=clock()<session.end:
            raise ValueError("session ended during discovery")
        stop=asyncio.Event()
        task=asyncio.create_task(worker.run(stop),name="vector-research")
        def consume_result(t):
            if not t.cancelled():
                t.exception()
        task.add_done_callback(consume_result)
        _states[owner]=Running(account,stamp,worker,stop,task,universe.missing,publication_approval)
        return status(owner,account)


def status(owner,account):
    s=_states.get(owner)
    if s is None or s.account!=account:
        return {"phase":"NOT_PROVISIONED","reason":"RESEARCH_PROVISIONING_REQUIRED"}
    try:
        if _active(owner,account).last_login_at_ms!=s.stamp:
            return {"phase":"BLOCKED","reason":"ACCOUNT_LOGIN_CHANGED"}
    except ValueError:
        return {"phase":"BLOCKED","reason":"ACCOUNT_LOGIN_CHANGED"}
    out=s.worker.status()
    cycle=s.worker.cycle
    out["counts"]={**out.get("counts",{}),**dict(cycle.counts)}
    out["universe_missing_count"]=len(s.missing)
    # READY from a task cancelled before first execution is not an active worker.
    if s.task.done() and out["phase"] in ("READY","STARTING","RUNNING"):
        out["phase"]="STOPPED"
        out["reason"]="RESEARCH_TASK_ENDED"
    out["approval_configured"]=s.approval is not None
    return out


def published(owner,account,rows,now):
    """Only expose approved rows from the actual live capture generation."""
    s=_states.get(owner)
    if s is None or s.account!=account or s.task.done() or s.approval is None:
        return None
    w=s.worker
    release=running_sha()
    if (w.state!="RUNNING" or w.cleanup_required or not w._same_account()
            or not w._session_open(now) or not s.approval.valid(owner,account,release,now)):
        return None
    transport=w.ticker.vector_capture_status(owner,account)
    if (transport.get("started") is not True or transport.get("connected") is not True
            or transport.get("epoch")!=w._capture_epoch or transport.get("dropped")!=w._capture_dropped):
        return None
    cycle=w.cycle
    age=w.plan.max_quote_age_seconds
    # No healthy publication claim when every paired option book is missing.
    if not any(w.feed.paired(token,now,max_age=age,
                max_skew=cycle.scanner.policy.max_pair_skew_seconds)[1]
                for token in w.feed.underlyings):
        return None
    policies={}
    for p in cycle.plans:
        for play in p.playbooks:
            setup=play.value if hasattr(play,"value") else play
            policies[(p.buffer.binding.symbol,setup)]=_option_policy(p,play)
    result=project_signals(owner,account,rows,approval=s.approval,release=release,
        now=now,feed=w.feed,scan_policy=cycle.scanner.policy,policies=policies,
        entry_allowed=w.entry_allowed(now),max_age_seconds=age)
    return {"mode":"SIGNALS","publication_ready":True,"capture_connected":True,
            "live_execution":False,"max_quote_age_ms":int(age*1000),
            "signals":result,"reason":None,"server_now_ms":int(now.timestamp()*1000)}


async def stop_all():
    async with _lock:
        for s in _states.values():
            s.stop.set()
        tasks=[s.task for s in _states.values() if not s.task.done()]
        if tasks:
            # Stop is cooperative; cancellation is bounded for shutdown.
            _,pending=await asyncio.wait(tasks,timeout=10)
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending,return_exceptions=True)
