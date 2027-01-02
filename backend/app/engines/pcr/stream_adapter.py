"""Normalize persisted passive stream frames for the offline scalp evaluator.

Only server-owned archive batches should enter this adapter. Instrument
metadata and stock cash-token mapping must be verified by its caller.
Local sequence order is not an exchange message-sequence guarantee.
"""
from app.engines.pcr.scalp_research import Tick, validate_contract
from app.engines.pcr.execution_economics import EconomicsError
from app.engines.pcr.archive_evidence import positive, units


def _levels(value):
    if not isinstance(value,list) or not 1<=len(value)<=5:
        raise EconomicsError("Invalid decoded depth")
    result=[]
    padding=False
    for row in value:
        if not isinstance(row,dict):
            raise EconomicsError("Invalid decoded depth level")
        p,q,n=(row.get(k) for k in ("price","quantity","orders"))
        if p==0 and q==0 and n==0 and type(q) is int and type(n) is int:
            padding=True
            continue
        if padding or not positive(p) or not units(q) or not units(n):
            raise EconomicsError("Malformed or discontinuous depth")
        result.append({"price":p,"quantity":q,"orders":n})
    if not result:
        raise EconomicsError("Empty executable depth")
    return result


def _source(tick,receipt,max_lag):
    stamp=tick.get("exchange_timestamp")
    if not units(stamp) or not 0<=receipt-stamp*1000<=max_lag:
        raise EconomicsError("Missing, future or stale decoded exchange time")
    return stamp*1000


def scalp_ticks(rows,*,contract,stock_tokens,capture_id,max_lag_ms,per_cash_second=False):
    validate_contract(contract)
    token=stock_tokens.get(contract.underlying)
    if not units(token) or token==contract.token:
        raise EconomicsError("Verified cash stock token mapping required")
    if (not isinstance(capture_id,str) or len(capture_id)!=32
            or type(max_lag_ms) is not int or not 1<=max_lag_ms<=10000
            or not isinstance(rows,list) or not 1<=len(rows)<=2000):
        raise EconomicsError("Bounded persisted capture input required")
    result=[]
    spot=None
    previous_option=None
    previous=None
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("tick"),dict):
            raise EconomicsError("Malformed captured frame")
        seq,epoch,mono,receipt=(row.get(k) for k in ("sequence","epoch","callback_monotonic_ms","callback_unix_ms"))
        if not all(units(x) for x in (seq,epoch,mono,receipt)):
            raise EconomicsError("Missing capture provenance")
        if previous is not None and (seq!=previous[0]+1 or epoch!=previous[1] or mono<previous[2] or receipt<previous[3]):
            raise EconomicsError("Capture discontinuity; split at epoch or missing sequence")
        previous=(seq,epoch,mono,receipt)
        tick=row["tick"]
        instrument=tick.get("instrument_token")
        if instrument not in (token,contract.token):
            continue
        if tick.get("mode")!="full" or tick.get("tradable") is not True:
            raise EconomicsError("Full tradable stock/option observation required")
        source=_source(tick,receipt,max_lag_ms)
        if instrument==token:
            price=tick.get("last_price")
            if not positive(price) or (spot is not None and source<spot[1]):
                raise EconomicsError("Invalid or regressing stock source")
            spot=(price,source)
            continue
        if spot is None or not 0<=receipt-spot[1]<=max_lag_ms:
            raise EconomicsError("Prior aligned cash observation unavailable")
        depth=tick.get("depth")
        if not isinstance(depth,dict):
            raise EconomicsError("Missing option depth")
        buy,sell=_levels(depth.get("buy")),_levels(depth.get("sell"))
        if per_cash_second:
            if previous_option is not None and source<previous_option:
                raise EconomicsError("Regressing option source")
            previous_option=source
            # Raw frame continuity was checked above. Sequence below is the
            # decision sample ordinal, never an exchange packet number.
            if result and result[-1].spot_source_ms==spot[1]:
                continue
        result.append(Tick(contract,capture_id+":"+str(epoch),len(result),source,receipt,
                           spot[0],spot[1],buy[0]["price"],sell[0]["price"],buy,sell,"stream"))
    return result
