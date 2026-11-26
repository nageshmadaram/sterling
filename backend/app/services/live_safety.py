"""Fail-closed live execution safety primitives."""
from __future__ import annotations
import hashlib,json,logging,math,time,uuid
from dataclasses import dataclass,field
from typing import Any,Dict,List,Optional

log=logging.getLogger(__name__)

_KILL_SWITCH={"enabled":False,"reason":"","set_ts_ms":0}; _IDEMPOTENCY_CACHE={}; _IDEMPOTENCY_TTL_MS=60000; _RETRY_QUEUE={}

def kill_switch_state(): return dict(_KILL_SWITCH)

def effective_kill_switch_state() -> Dict[str, Any]:
    """The kill switch as the order path enforces it, for anything that displays it.

    The in-memory flag starts False on every restart, while a durable global HALT
    in ``execution_control`` keeps blocking every entry (``assert_safe_to_trade``
    checks it first). Showing only the flag told traders "Disarmed" for days while
    nothing could trade. An unreadable control plane reads as engaged: the order
    path refuses in that case too.
    """
    ks = kill_switch_state()
    ks["halts"] = []
    from app.services import db
    try:
        if not db.is_available():
            return {**ks, "enabled": True,
                    "reason": "durable execution control database unavailable",
                    "source": "control_plane"}
        rows = db.halted_execution_controls()
        descriptions = [db.describe_halt(r) for r in rows]
    except Exception as exc:
        # A failed control-plane read must never be presented as "disarmed".
        # Orders themselves remain subject to their separate fail-closed gate.
        return {**ks, "enabled": True,
                "reason": f"execution control unreadable: {type(exc).__name__}",
                "source": "control_plane"}
    ks["halts"] = descriptions
    glob = [r for r in rows if (r.get("scope"), r.get("uid"), r.get("account_id")) == ("global", "default", "default")]
    if glob and not ks.get("enabled"):
        r = glob[-1]
        ks.update({"enabled": True, "reason": r.get("reason") or "halted", "set_ts_ms": int(r.get("updated_ms") or 0),
                   "actor": r.get("actor") or "", "source": "control_plane"})
    return ks
def set_kill_switch(enabled: bool, reason: str = "", uid: str = "default", reason_code: str = "kill_switch"):
    _KILL_SWITCH.update({"enabled": bool(enabled), "reason": reason or ("manual halt" if enabled else ""), "set_ts_ms": int(time.time() * 1000)})
    from app.services import db
    if not db.is_available():
        if enabled:
            raise db.ControlPlaneUnavailableError("Cannot set kill switch: Durable database unavailable")
        log.warning("Database unavailable while disabling kill switch")
        return dict(_KILL_SWITCH)
    try:
        db.set_operator_state(
            operator_state="HALTED" if enabled else "RUNNING",
            reason=reason or ("manual halt" if enabled else ""),
            reason_code=reason_code,
            uid=uid,
            actor="operator",
        )
    except Exception as exc:
        if enabled:
            raise db.ControlPlaneUnavailableError(f"Failed to persist durable kill switch state: {exc}") from exc
        log.warning("Failed to persist durable kill switch state: %s", exc)
    return dict(_KILL_SWITCH)

@dataclass
class DailyLossConfig:
    enabled:bool=True
    soft_warn_inr:float=-1000.0
    hard_halt_inr:float=-1500.0
    soft_warn_usd:Optional[float]=None
    hard_halt_usd:Optional[float]=None
    # Opt-in: once realized + unrealized reaches ``hard_halt_inr``, the engine also
    # requests exits for its open positions through the normal exit path. Off by
    # default -- the halt itself only ever blocks NEW entries; exits are never blocked.
    flatten_on_breach:bool=False
    def __post_init__(self):
        if self.soft_warn_usd is not None:self.soft_warn_inr=float(self.soft_warn_usd)
        if self.hard_halt_usd is not None:self.hard_halt_inr=float(self.hard_halt_usd)
        if self.hard_halt_inr>=0 or self.soft_warn_inr>=0 or self.soft_warn_inr<self.hard_halt_inr:raise ValueError("daily-loss thresholds must be negative with soft_warn >= hard_halt")
    def as_dict(self)->Dict[str,Any]:
        return {"enabled":bool(self.enabled),"soft_warn_inr":float(self.soft_warn_inr),"hard_halt_inr":float(self.hard_halt_inr),"flatten_on_breach":bool(self.flatten_on_breach)}
_DAILY_LOSS_CFG=DailyLossConfig()
_DAILY_LOSS_KEY="daily_loss_cfg_"

def configure_daily_loss(cfg,uid:str|None=None):
    """Set the daily-loss thresholds, for one account or for the fallback.

    Without ``uid`` this replaces the process-wide default -- the value every
    account falls back to and the only thing that existed before thresholds were
    per-account. With ``uid`` it is persisted against that account and applies to
    it alone.
    """
    if uid:
        from app.services import db
        db.set_config(f"{_DAILY_LOSS_KEY}{uid}",json.dumps(cfg.as_dict()));return cfg
    global _DAILY_LOSS_CFG;_DAILY_LOSS_CFG=cfg;return cfg

def has_daily_loss_override(uid:str)->bool:
    """Whether this account has thresholds of its own, or is on the default."""
    if not uid:return False
    from app.services import db
    return bool(db.get_config(f"{_DAILY_LOSS_KEY}{uid}"))

def clear_daily_loss(uid:str)->None:
    """Drop one account's override so it falls back to the shipped default."""
    from app.services import db
    db.set_config(f"{_DAILY_LOSS_KEY}{uid}","")

def _is_sim_uid(uid:str|None)->bool:
    return isinstance(uid,str) and uid.startswith("sim:")

def _parse_daily_loss(raw:str|None)->DailyLossConfig|None:
    """A stored threshold row, or None when absent or unusable (never repaired)."""
    if not raw:return None
    try:
        d=json.loads(raw)
        return DailyLossConfig(enabled=bool(d["enabled"]),soft_warn_inr=float(d["soft_warn_inr"]),hard_halt_inr=float(d["hard_halt_inr"]),flatten_on_breach=bool(d.get("flatten_on_breach",False)))
    except Exception as exc:                                       # noqa: BLE001
        log.warning("stored daily-loss thresholds are unusable and are ignored: %s",exc)
        return None

def own_daily_loss_config(uid:str)->DailyLossConfig|None:
    """The limit the account set for itself, if any (before the administrator's limit)."""
    if not uid:return None
    from app.services import db
    return _parse_daily_loss(db.get_config(f"{_DAILY_LOSS_KEY}{uid}"))

# ── Administrator limit per Sterling user ────────────────────────────────────
# The designated administrator sets the most a user may lose in a day. The user
# may set a stricter limit of their own, never a looser one; the stricter of the
# two is in force. Simulation tenants size their limits from virtual capital and
# are outside this scheme.
_DAILY_LOSS_CEILING_KEY="daily_loss_ceiling_"
_DAILY_LOSS_LATCH_KEY="daily_loss_latch_"
_DAILY_LOSS_RESUME_KEY="daily_loss_resume_"

def _now_ms()->int:return int(time.time()*1000)

def _ist_day(ms:int|None=None)->str:
    from datetime import datetime,timezone,timedelta
    ist=timezone(timedelta(hours=5,minutes=30))
    return datetime.fromtimestamp((ms if ms is not None else _now_ms())/1000,ist).strftime("%Y-%m-%d")

def _ist_day_end_ms(ms:int|None=None)->int:
    from datetime import datetime,timezone,timedelta
    ist=timezone(timedelta(hours=5,minutes=30))
    start=datetime.fromtimestamp((ms if ms is not None else _now_ms())/1000,ist).replace(hour=0,minute=0,second=0,microsecond=0)
    return int((start+timedelta(days=1)).timestamp()*1000)

def _json_config(key:str)->dict|None:
    from app.services import db
    raw=db.get_config(key)
    if not raw:return None
    try:
        value=json.loads(raw)
        return value if isinstance(value,dict) else None
    except Exception:                                              # noqa: BLE001
        return None

def daily_loss_ceiling_record(uid:str)->dict|None:
    """The administrator's stored limit for this user, or None (shipped default applies).

    Before this scheme an account's own limit was the only one. A user limit
    looser than the shipped default could only have been set with administrator
    authority, so it is carried over once as the administrator's limit: nobody's
    limit in force changes when this ships.
    """
    if not uid:return None
    key=f"{_DAILY_LOSS_CEILING_KEY}{uid}"
    record=_json_config(key)
    if record is None and not _is_sim_uid(uid):
        own=own_daily_loss_config(uid)
        if own is not None and own.enabled and own.hard_halt_inr<_DAILY_LOSS_CFG.hard_halt_inr:
            record={**own.as_dict(),"enabled":True,"reason":"carried over from the account's own limit","actor_id":"migration","updated_at_ms":_now_ms()}
            from app.services import db
            db.set_config(key,json.dumps(record))
    return record

def daily_loss_ceiling(uid:str)->DailyLossConfig:
    """The administrator's limit in force now; disabled only until the end of the day it was switched off."""
    record=daily_loss_ceiling_record(uid)
    cfg=_parse_daily_loss(json.dumps(record)) if record else None
    cfg=cfg or _DAILY_LOSS_CFG
    until=(record or {}).get("disabled_until_ms")
    if isinstance(until,int) and until>_now_ms():
        return DailyLossConfig(enabled=False,soft_warn_inr=cfg.soft_warn_inr,hard_halt_inr=cfg.hard_halt_inr,flatten_on_breach=cfg.flatten_on_breach)
    return DailyLossConfig(enabled=True,soft_warn_inr=cfg.soft_warn_inr,hard_halt_inr=cfg.hard_halt_inr,flatten_on_breach=cfg.flatten_on_breach)

def stricter_daily_loss(a:DailyLossConfig,b:DailyLossConfig)->DailyLossConfig:
    """The limit that stops trading first. Thresholds are negative: closer to zero is stricter."""
    return DailyLossConfig(enabled=True,soft_warn_inr=max(a.soft_warn_inr,b.soft_warn_inr),hard_halt_inr=max(a.hard_halt_inr,b.hard_halt_inr),flatten_on_breach=bool(a.flatten_on_breach or b.flatten_on_breach))

def looser_than_ceiling(uid:str,cfg:DailyLossConfig)->bool:
    """Would ``cfg`` let the user lose more before the halt than the administrator allows?"""
    ceiling=daily_loss_ceiling(uid)
    if not ceiling.enabled:return False
    return (not cfg.enabled) or float(cfg.hard_halt_inr)<float(ceiling.hard_halt_inr)

def _write_audited(key:str,value:str,*,actor_id:str,target_id:str,action:str,before:dict,after:dict)->None:
    """Persist one administrator risk decision and its audit event in one transaction."""
    from app.services import db
    from app.services.auth import account_policy
    with db._conn() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",(key,value))
        account_policy.audit(c,actor_id,target_id,action,before,after,_now_ms())

def set_daily_loss_ceiling(uid:str,cfg:DailyLossConfig|None,*,actor_id:str,reason:str)->None:
    """Set (or with ``cfg=None`` reset to the shipped default) the administrator's limit for one user."""
    before=daily_loss_ceiling_record(uid) or {}
    after={} if cfg is None else {**cfg.as_dict(),"enabled":True,"reason":reason,"actor_id":actor_id,"updated_at_ms":_now_ms()}
    _write_audited(f"{_DAILY_LOSS_CEILING_KEY}{uid}",json.dumps(after) if after else "",actor_id=actor_id,target_id=uid,
                   action="daily_loss.limit_reset" if cfg is None else "daily_loss.limit_set",before=before,after=after)

def disable_daily_loss_today(uid:str,*,actor_id:str,reason:str)->int:
    """Switch the administrator's limit off until the end of today (IST). Returns the expiry."""
    record=daily_loss_ceiling_record(uid) or {}
    until=_ist_day_end_ms()
    after={**record,"disabled_until_ms":until,"disabled_reason":reason,"disabled_by":actor_id}
    _write_audited(f"{_DAILY_LOSS_CEILING_KEY}{uid}",json.dumps(after),actor_id=actor_id,target_id=uid,
                   action="daily_loss.disabled_today",before=record,after=after)
    return until

def _latch_active(uid:str,day:str)->bool:
    latch=_json_config(f"{_DAILY_LOSS_LATCH_KEY}{uid}")
    if not latch or latch.get("day")!=day:return False
    resume=_json_config(f"{_DAILY_LOSS_RESUME_KEY}{uid}")
    if resume and resume.get("day")==day and int(resume.get("at_ms") or 0)>=int(latch.get("at_ms") or 0):
        return False
    return True

def _set_latch(uid:str,day:str)->None:
    from app.services import db
    db.set_config(f"{_DAILY_LOSS_LATCH_KEY}{uid}",json.dumps({"day":day,"at_ms":_now_ms()}))

def resume_daily_loss_today(uid:str,*,actor_id:str,reason:str)->None:
    """Administrator lifts today's daily-loss halt. It re-engages if the loss reaches the limit again."""
    before=_json_config(f"{_DAILY_LOSS_RESUME_KEY}{uid}") or {}
    after={"day":_ist_day(),"at_ms":_now_ms(),"actor_id":actor_id,"reason":reason}
    _write_audited(f"{_DAILY_LOSS_RESUME_KEY}{uid}",json.dumps(after),actor_id=actor_id,target_id=uid,
                   action="daily_loss.resumed_today",before=before,after=after)

def daily_loss_customised(uid:str)->bool:
    """Has anyone chosen this user's limit (the administrator, or the user being stricter)?"""
    record=daily_loss_ceiling_record(uid) or {}
    return bool(record.get("hard_halt_inr")) or has_daily_loss_override(uid)

def daily_loss_halted_today(uid:str)->bool:
    """Has this user's daily-loss halt engaged today and not been lifted by the administrator?"""
    return bool(uid) and not _is_sim_uid(uid) and _latch_active(uid,_ist_day())

def daily_loss_config(uid:str|None=None)->DailyLossConfig:
    """The thresholds in force for one account: the stricter of the administrator's
    limit for the user and the user's own limit.

    Simulation tenants keep their own capital-sized limits unchanged.
    """
    if not uid:return _DAILY_LOSS_CFG
    if _is_sim_uid(uid):return _legacy_daily_loss_config(uid)
    ceiling=daily_loss_ceiling(uid)
    own=own_daily_loss_config(uid)
    if own is None or not own.enabled:return ceiling
    if not ceiling.enabled:return own
    return stricter_daily_loss(ceiling,own)

def _legacy_daily_loss_config(uid:str|None=None)->DailyLossConfig:
    """The thresholds in force for one simulation tenant.

    A stored row that will not validate must never become a trading config, so a
    bad one falls back to the default rather than being repaired into something
    nobody chose. The fallback is the tighter of the two in the shipped case, and
    tighter is the safe direction to fail: it halts earlier than intended rather
    than later. ``db.get_config`` already swallows a read failure into its
    default, so an unreachable store lands here too.
    """
    if not uid:return _DAILY_LOSS_CFG
    from app.services import db
    raw=db.get_config(f"{_DAILY_LOSS_KEY}{uid}")
    if not raw:return _DAILY_LOSS_CFG
    try:
        d=json.loads(raw)
        return DailyLossConfig(enabled=bool(d["enabled"]),soft_warn_inr=float(d["soft_warn_inr"]),hard_halt_inr=float(d["hard_halt_inr"]),flatten_on_breach=bool(d.get("flatten_on_breach",False)))
    except Exception as exc:                                       # noqa: BLE001
        log.warning("daily-loss config for %s is unusable, falling back to the default: %s",uid,exc)
        return _DAILY_LOSS_CFG

def _today_start_ms_ist():
    from datetime import datetime,timezone,timedelta
    ist=timezone(timedelta(hours=5,minutes=30)); n=datetime.now(ist); return int(n.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1000)

def daily_realized_pnl_inr(positions):
    """Today's realised P&L across the supplied positions.

    The field cascade accepts ``realized_pnl_usd`` for records created before
    the INR schema migration. Omitting it made every such position contribute
    0.00, so the daily-loss breaker read "clear" no matter how much the book had
    lost -- a realised -600 against a -500 halt threshold was allowed through. A
    risk read that cannot see a loss must not be treated as no loss.

    The threshold is whatever ``DailyLossConfig`` was given (it already accepts
    either ``*_inr`` or ``*_usd`` and stores one number), so a book must be
    configured in its own currency. Mixed-currency books need separate
    thresholds; that is a pre-existing limitation of the single-threshold config,
    not something this cascade can resolve.
    """
    total=0.0; start=_today_start_ms_ist()
    for p in positions:
        ts=getattr(p,"exit_timestamp_ms",None) or getattr(p,"closed_ms",None)
        pnl=getattr(p,"realized_pnl_inr",None)
        if pnl is None:pnl=getattr(p,"realized_pnl",None)
        if pnl is None:pnl=getattr(p,"realized_pnl_usd",None)
        if ts and pnl is not None and int(ts)>=start:total+=float(pnl)
    return round(total,2)

def daily_realized_pnl(positions):
    total=0.0
    for p in positions:
        ts=getattr(p,"exit_timestamp_ms",None) or getattr(p,"closed_ms",None); pnl=getattr(p,"realized_pnl_usd",None)
        if ts and pnl is not None and int(ts)>=_today_start_ms_ist():total+=float(pnl)
    return round(total,2)

def _account_daily_pnl_inr(uid:str|None)->float|None:
    if not uid:return None
    from app.services.kite_engine import state
    # The strict accessor deliberately propagates DB/JSON failures. A failed risk-state
    # read must never be interpreted as a zero loss and allow a new live order.
    return float(state.daily_realized_pnl_strict(uid))

# ── Unrealized MTM of open positions ─────────────────────────────────────────
# The daily-loss halt used to read realized P&L only, so an open book could sit
# far beyond ``hard_halt_inr`` in mark-to-market loss and still be allowed to
# add exposure. The broker's own position book (``get_positions_raw()["net"]``,
# the same source the /kite/positions panel shows) is the MTM source. Reading it
# needs the async client, so callers that hold one refresh a per-account snapshot
# (``refresh_open_mtm``) and the synchronous safety check reads it back.
_OPEN_MTM:Dict[str | tuple[str, str],tuple]={}
#: A snapshot older than this is not a mark: it is treated as absent.
OPEN_MTM_MAX_AGE_MS=5*60*1000

def _valid_mtm(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False

def _mtm_key(uid: str, account_id: str | None = None):
    if account_id is None:
        return uid
    if not isinstance(account_id, str) or not account_id.strip() or account_id != account_id.strip():
        raise ValueError("invalid MTM account identity")
    return (uid, account_id)

def record_open_mtm(uid:str,mtm_inr:float,*,ts_ms:int|None=None,account_id:str|None=None)->None:
    if not uid:
        return
    key = _mtm_key(uid, account_id)
    now = int(time.time()*1000)
    stamp = now if ts_ms is None else ts_ms
    if (type(stamp) is not int or not 0 < stamp <= now
            or not _valid_mtm(mtm_inr)):
        _OPEN_MTM.pop(key, None)
        raise ValueError("invalid MTM snapshot")
    previous = _OPEN_MTM.get(key)
    if previous is not None and stamp < previous[0]:
        return  # a delayed observation must not replace a newer mark
    _OPEN_MTM[key] = (stamp, float(mtm_inr))

def open_mtm_inr(uid:str|None,*,now_ms:int|None=None,account_id:str|None=None)->float|None:
    """Return a fresh mark for the exact scope, never falling back across accounts."""
    if not uid:
        return None
    e = _OPEN_MTM.get(_mtm_key(uid, account_id))
    if not isinstance(e, tuple) or len(e) != 2:
        return None
    stamp, value = e
    now = int(time.time()*1000) if now_ms is None else now_ms
    if (type(now) is not int or type(stamp) is not int or stamp <= 0
            or not 0 <= now-stamp <= OPEN_MTM_MAX_AGE_MS
            or not _valid_mtm(value)):
        return None
    return float(value)

def unrealized_from_net_positions(net)->float:
    """Calculate open-position MTM; incomplete broker evidence is not zero."""
    if not isinstance(net, list):
        raise ValueError("invalid broker net position book")
    total = 0.0
    for row in net:
        if not isinstance(row, dict):
            raise ValueError("invalid broker position row")
        qty = row.get("quantity")
        if type(qty) is not int or abs(qty) > 2**63 - 1:
            raise ValueError("invalid broker position quantity")
        if qty == 0:
            continue
        # P&L/m2m include realised P&L. Use only the unrealised leg.
        value = row.get("unrealised")
        if value is None:
            last = row.get("last_price")
            average = row.get("average_price")
            multiplier = row.get("multiplier", 1.0)
            if (not all(_valid_mtm(v) for v in (last, average, multiplier))
                    or last < 0 or average <= 0 or multiplier <= 0):
                raise ValueError("incomplete broker position mark")
            value = (float(last) - float(average)) * qty * float(multiplier)
        if not _valid_mtm(value):
            raise ValueError("invalid broker unrealised MTM")
        total += float(value)
        if not math.isfinite(total):
            raise ValueError("broker MTM total overflow")
    return round(total, 2)

async def refresh_open_book(uid:str,client)->tuple:
    """Read one complete book; invalidate failed evidence without erasing newer marks."""
    import inspect

    account_id = getattr(client, "_account_id", None)
    key = _mtm_key(uid, account_id)
    started = int(time.time()*1000)
    try:
        reader = client.get_positions_raw
        # Real Kite clients expose strict=True; retain legacy typed doubles.
        parameters = inspect.signature(reader).parameters
        raw = await (reader(strict=True) if "strict" in parameters else reader())
        if not isinstance(raw, dict) or not isinstance(raw.get("net"), list):
            raise ValueError("invalid broker net position book")
        net = raw["net"]
        mtm = unrealized_from_net_positions(net)
        if not 0 <= int(time.time()*1000) - started <= OPEN_MTM_MAX_AGE_MS:
            raise ValueError("broker position read expired")
        previous = _OPEN_MTM.get(key)
        if previous is not None and previous[0] > started:
            raise ValueError("broker position read superseded")
        record_open_mtm(uid, mtm, ts_ms=started, account_id=account_id)
        if account_id is not None:
            # Legacy UID view remains for unmigrated monitoring callers.
            record_open_mtm(uid, mtm, ts_ms=started)
        return mtm, net
    except Exception:
        previous = _OPEN_MTM.get(key)
        if previous is None or previous[0] <= started:
            _OPEN_MTM.pop(key, None)
        if account_id is not None:
            legacy = _OPEN_MTM.get(uid)
            if legacy is None or legacy[0] <= started:
                _OPEN_MTM.pop(uid, None)
        raise

async def refresh_open_mtm(uid:str,client)->float:
    """Read the broker book and record the account's unrealized MTM. Raises on a
    failed read; the caller decides whether that blocks the entry."""
    return (await refresh_open_book(uid,client))[0]

#: Equity-segment exchanges whose cash is the ``margins("equity")`` opening balance.
_EQUITY_SEGMENT_EXCHANGES=frozenset({"NSE","BSE","NFO","BFO"})

def carried_equity_adjustment_inr(net)->float:
    """What ``opening_balance + realized + unrealised`` misses for legs carried in
    from an earlier session (Kite ``overnight_quantity``).

    The broker's opening balance is cash after yesterday's settlement, so a long
    option (or delivery) bought on an earlier day has already left it, while
    ``unrealised``/``pnl`` are measured against the buy price: day-2 equity would
    read lower by the carried premium. A futures leg is the mirror case: its MTM
    up to yesterday's close is already settled into the opening balance and is
    counted again by ``unrealised``.

    Per row, using Kite's two P&L references (``m2m`` vs ``close_price`` for the
    carried leg, ``pnl`` vs ``average_price``):

    * every row: ``m2m - pnl`` = carried qty x (carried buy price - previous close),
      i.e. removes the already-settled part (0 when nothing is carried);
    * full-value rows (options, delivery; not ``…FUT``): ``+ overnight_quantity x
      close_price x multiplier``, the carried leg's value at the previous close.

    Together a carried long option contributes its cost basis back (so a flat
    overnight carry is flat equity) and a short one its premium liability. A row
    without the needed fields, or with no previous close (the simulator reports 0),
    adds nothing: equity then reads lower, which only makes the breaker stricter.
    """
    total=0.0
    for r in net or []:
        try:
            ovn=int(r.get("overnight_quantity") or 0)
            if ovn==0 or str(r.get("exchange") or "").upper() not in _EQUITY_SEGMENT_EXCHANGES:
                continue
            close=float(r.get("close_price") or 0.0)
            m2m,pnl=r.get("m2m"),r.get("pnl")
            if close<=0 or m2m is None or pnl is None:
                continue
            adj=float(m2m)-float(pnl)
            if not str(r.get("tradingsymbol") or "").upper().endswith("FUT"):
                adj+=ovn*close*float(r.get("multiplier") or 1.0)
            if math.isfinite(adj):
                total+=adj
        except (TypeError,ValueError,AttributeError):
            continue
    return round(total,2)

def daily_loss_state(positions=None, *, uid:str|None=None, unrealized_inr:float|None=None, account_id:str|None=None):
    """Today's loss level from realized P&L PLUS unrealized MTM of open positions.

    ``unrealized_inr`` is the caller's fresh MTM when it has one; otherwise the
    selected account's latest snapshot is used when account_id is supplied.
    Realized P&L and the daily halt remain UID-wide. Missing MTM is reported
    by mtm_known=False; live entry admission requires separate fresh evidence.
    """
    pnl_pos = daily_realized_pnl_inr(positions or [])
    if uid:
        pnl_acct = _account_daily_pnl_inr(uid)
        realized = min(pnl_acct, pnl_pos) if pnl_acct is not None else pnl_pos
    else:
        realized = pnl_pos
    if account_id is not None:
        _mtm_key(uid, account_id)  # validate even when an explicit mark is supplied
    mtm = unrealized_inr
    if mtm is None:
        mtm = open_mtm_inr(uid) if account_id is None else open_mtm_inr(uid, account_id=account_id)
    mtm_known = mtm is not None
    pnl = round(float(realized) + float(mtm or 0.0), 2)
    # The account's own thresholds when it has any, the process default otherwise.
    # Read per call rather than cached: this runs a few times a minute at most, and
    # a threshold someone has just tightened has to bind on the next order, not
    # after a restart.
    cfg=daily_loss_config(uid)
    level="clear"
    if cfg.enabled:
        if pnl<=cfg.hard_halt_inr:level="halt"
        elif pnl<=cfg.soft_warn_inr:level="warning"
    live_level=level
    halted_today=False
    # Once the halt engages it holds for the rest of the IST day: a recovering
    # mark or a loosened limit does not reopen entries; only the administrator's
    # "Resume today" does. Exits are never affected.
    if uid and not _is_sim_uid(uid) and cfg.enabled:
        day=_ist_day()
        halted_today=_latch_active(uid,day)
        if level=="halt" and not halted_today:
            try:
                _set_latch(uid,day);halted_today=True
            except Exception as exc:                               # noqa: BLE001
                log.warning("daily-loss halt for %s could not be recorded: %s",uid,exc)
        if halted_today:level="halt"
    return {"live_level":live_level,"halted_today":halted_today,"pnl_inr":pnl,"pnl_usd":pnl,"realized_pnl_inr":round(float(realized),2),"unrealized_pnl_inr":round(float(mtm or 0.0),2),"mtm_known":mtm_known,"level":level,"enabled":cfg.enabled,"soft_warn_inr":cfg.soft_warn_inr,"hard_halt_inr":cfg.hard_halt_inr,"soft_warn_usd":cfg.soft_warn_inr,"hard_halt_usd":cfg.hard_halt_inr,"flatten_on_breach":bool(cfg.flatten_on_breach)}

def make_idempotency_key(*parts):return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]
# An in-flight marker is written BEFORE the broker call so a second identical click
# that lands while the first is still awaiting the broker is refused instead of
# placing a second order. It outlives the 60s completed-order window (a slow broker
# round-trip must not let a duplicate through) but is bounded so a crashed request
# cannot pin the key forever.
IDEMPOTENCY_IN_FLIGHT="IN-FLIGHT"; _IDEMPOTENCY_IN_FLIGHT_TTL_MS=300000
def _idem_entry(key):
    if not key:return None
    e=_IDEMPOTENCY_CACHE.get(key)
    if not e:return None
    ttl=_IDEMPOTENCY_IN_FLIGHT_TTL_MS if e[1]==IDEMPOTENCY_IN_FLIGHT else _IDEMPOTENCY_TTL_MS
    if int(time.time()*1000)-e[0]>ttl:_IDEMPOTENCY_CACHE.pop(key,None);return None
    return e
def check_idempotency(key):
    e=_idem_entry(key)
    return e[1] if e else None
def record_idempotency(key,order_id):
    if key:_IDEMPOTENCY_CACHE[key]=(int(time.time()*1000),order_id)
def reserve_idempotency(key):
    """Claim ``key`` before sending. Returns None when reserved, else the prior
    order id (or ``IDEMPOTENCY_IN_FLIGHT``). Synchronous with no await, so it is
    atomic with respect to other coroutines on the event loop."""
    prior=check_idempotency(key)
    if prior:return prior
    if key:_IDEMPOTENCY_CACHE[key]=(int(time.time()*1000),IDEMPOTENCY_IN_FLIGHT)
    return None
def release_idempotency(key):
    """Drop an in-flight reservation after a failed send; a completed order id stays."""
    e=_IDEMPOTENCY_CACHE.get(key) if key else None
    if e and e[1]==IDEMPOTENCY_IN_FLIGHT:_IDEMPOTENCY_CACHE.pop(key,None)
def forget_idempotency(key):
    """Drop a recorded order for ``key``: only for an order the broker proved dead
    with nothing filled (REJECTED, or CANCELLED at zero), so a retry is not a duplicate."""
    if key:_IDEMPOTENCY_CACHE.pop(key,None)
def is_in_flight(prior):return prior==IDEMPOTENCY_IN_FLIGHT
def duplicate_message(key,prior=None):
    """Human text for a refused duplicate: which order, and how long ago."""
    e=_idem_entry(key)
    prior=prior if prior is not None else (e[1] if e else None)
    age=max(0,int((int(time.time()*1000)-e[0])/1000)) if e else 0
    if is_in_flight(prior):
        return f"An identical order is already being submitted (started {age}s ago); wait for its result before retrying"
    return f"Duplicate of order {prior} submitted {age}s ago; identical orders are refused for {_IDEMPOTENCY_TTL_MS//1000}s"

@dataclass
class RetryItem:
    id:str; payload:Dict[str,Any]; attempt:int=0; max_attempts:int=3; last_error:str=""; enqueued_ms:int=field(default_factory=lambda:int(time.time()*1000)); last_attempt_ms:int=0; poison:bool=False

def enqueue_retry(payload,error,max_attempts=3):
    x=RetryItem(uuid.uuid4().hex[:10].upper(),dict(payload),0,max_attempts,error);_RETRY_QUEUE[x.id]=x;return x
def list_retries(include_poison=True):return sorted(list(_RETRY_QUEUE.values()) if include_poison else [x for x in _RETRY_QUEUE.values() if not x.poison],key=lambda x:x.enqueued_ms)
def mark_attempt(rid,error=""):
    x=_RETRY_QUEUE.get(rid)
    if not x:return None
    x.attempt+=1;x.last_attempt_ms=int(time.time()*1000);x.last_error=error;x.poison=x.attempt>=x.max_attempts;return x
def remove_retry(rid):return _RETRY_QUEUE.pop(rid,None) is not None
def clear_retries():_RETRY_QUEUE.clear()

@dataclass
class SafetyDecision:
    allowed:bool; reason:str=""; code:str=""
    def to_dict(self):return {"allowed":self.allowed,"reason":self.reason,"code":self.code}

def assert_safe_to_trade(positions, idempotency_key=None, *, check_daily_loss=True, uid: str | None = None, account_id: str | None = None, exposure_effect: str = "INCREASE_EXPOSURE", ignore_intent_keys: tuple[str, ...] = ()):
    try:
        from app.services import db
        u = uid or "default"
        acct = account_id or "default"
        is_exposure_increasing = exposure_effect == "INCREASE_EXPOSURE"

        scopes_to_check = [
            ("global", "default", "default"),
        ]
        if u != "default":
            scopes_to_check.append(("global", u, "default"))
            scopes_to_check.append(("user", u, "default"))
        if acct != "default":
            scopes_to_check.append(("global", u, acct))
            scopes_to_check.append(("account", u, acct))

        if is_exposure_increasing:
            # The durable operator switch, checked here so that every path into the
            # broker inherits it. It used to be consulted only by Snapback capacity,
            # which meant an operator could engage safe mode and still watch another
            # engine place an order.
            from app.services.safe_mode import SafeModeService
            from app.services.safety_supervisor import safe_mode_path

            safe_state = SafeModeService(safe_mode_path()).read()
            if safe_state.active:
                return SafetyDecision(
                    False,
                    f"SAFE_MODE engaged ({', '.join(safe_state.triggers) or 'operator'}): {safe_state.reason}",
                    "safe_mode",
                )

            from app.services.kite_engine import order_journal
            unresolved = order_journal.unresolved(u, account_id=acct)
            # The canonical executor re-asks this question with its own intent
            # already claimed and therefore SUBMITTING. That intent is the order
            # being decided, not a stray one, so it cannot be its own blocker.
            if ignore_intent_keys:
                unresolved = [i for i in unresolved if i.intent_key not in ignore_intent_keys]
            if any(i.state in ("SUBMITTING", "UNKNOWN") or i.reconciliation_required for i in unresolved):
                return SafetyDecision(False, f"Unresolved journal intent present for {u}/{acct} (broker reconciliation pending)", "recovery_required")

            for scope, tgt_uid, tgt_acct in scopes_to_check:
                ctrl = db.get_execution_control(scope=scope, uid=tgt_uid, account_id=tgt_acct)
                op_state = ctrl.get("operator_state") or ctrl.get("state", "RUNNING")
                rec_state = ctrl.get("recovery_state", "CLEAN")

                # A narrower scope with no row of its own is an absent override, not
                # an unreconciled account: it inherits the global state, which is
                # checked first. Only the global default scope must exist, because
                # that is the one startup recovery writes.
                is_root_scope = (scope, tgt_uid, tgt_acct) == ("global", "default", "default")
                if not int(ctrl.get("initialized", 1) or 0) and not is_root_scope:
                    continue

                if rec_state == "RECOVERY_REQUIRED":
                    return SafetyDecision(False, f"Durable control plane RECOVERY_REQUIRED at {scope} scope (broker reconciliation pending)", "recovery_required")
                if op_state == "HALTED":
                    code = ctrl.get("reason_code") or "durable_halt"
                    return SafetyDecision(False, f"Durable control plane HALTED at {scope} scope: {ctrl.get('reason') or 'Halted'}", code)

            if kill_switch_state().get("enabled"):
                return SafetyDecision(False, f"Kill switch active: {kill_switch_state().get('reason') or 'manual halt'}", "kill_switch")
            if check_daily_loss:
                dl = (daily_loss_state(positions, uid=uid, account_id=account_id)
                      if account_id not in (None, "default")
                      else daily_loss_state(positions, uid=uid))
                if dl["level"] == "halt":
                    try:  # once per account per IST day; never affects the decision
                        from app.services.notifications import system_alerts

                        system_alerts.daily_loss_halt(u, dl["pnl_inr"], dl["hard_halt_inr"])
                    except Exception:  # noqa: BLE001
                        pass
                    if dl.get("live_level", "halt") != "halt":
                        return SafetyDecision(False, "Daily loss limit was reached earlier today: new entries stay blocked until tomorrow unless the administrator resumes today", "daily_loss_halt")
                    return SafetyDecision(False, f"Daily loss circuit breaker: INR {dl['pnl_inr']:.2f} <= INR {dl['hard_halt_inr']:.2f}", "daily_loss_halt")

        if idempotency_key:
            prior = check_idempotency(idempotency_key)
            if prior:
                return SafetyDecision(False, f"Duplicate order — already placed as {prior}", "duplicate_order")
        return SafetyDecision(True)
    except Exception as exc:
        return SafetyDecision(False, f"Safety evaluation failed closed: {exc}", "safety_unknown")


def reset_all_for_tests():
    _KILL_SWITCH.update({"enabled":False,"reason":"","set_ts_ms":0});_IDEMPOTENCY_CACHE.clear();_RETRY_QUEUE.clear();_OPEN_MTM.clear()
    global _DAILY_LOSS_CFG;_DAILY_LOSS_CFG=DailyLossConfig()
    try:
        from app.services import db
        if db._available:
            with db._conn() as c:
                c.execute("DELETE FROM execution_control")
                # A day-long halt, a resume or an administrator limit from one
                # test must not carry into the next one sharing this database.
                c.execute("DELETE FROM system_config WHERE key LIKE 'daily_loss_latch_%' "
                          "OR key LIKE 'daily_loss_resume_%' OR key LIKE 'daily_loss_ceiling_%'")
            # An empty table is now RECOVERY_REQUIRED, which is the right answer
            # for a real machine and the wrong starting point for a test: every
            # order would refuse before reaching what the test asserts. Reset to
            # the state a completed startup recovery leaves behind.
            db.set_execution_control(
                operator_state="RUNNING",
                recovery_state="CLEAN",
                reason_code="test_reset",
                reason="reset_all_for_tests",
                actor="tests",
            )
    except Exception:
        pass

