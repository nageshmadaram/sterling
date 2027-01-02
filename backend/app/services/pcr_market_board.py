"""Three synchronous, user-initiated Kite samples. No raw data retention."""
from app.services import scanner_reads
import asyncio
import logging
import time
from collections import Counter
from urllib.parse import quote_plus
from dataclasses import fields
from datetime import datetime

from app.engines.pcr.archive_evidence import positive
from app.engines.pcr.execution_economics import planning_levels, EconomicsError
from app.engines.pcr.sampled_replay import ReplayError
from app.engines.pcr.strike_comparison import Rules
from app.services import pcr_universe_scan as universe, pcr_foreground_monitor as monitor
from app.services import research_workspace as store, pcr_card_intelligence
from app.services.exchanges.kite.client import _research_quote_source_ms, _research_book
from app.services.kite_engine import market_hours as calendar
from app.services.research_calendar import covers, regular


def allowed(stamp, venue):
    t = datetime.fromtimestamp(stamp/1000,store.IST)
    if venue not in ('NFO','BFO') or not regular(t.date(),venue):
        return False
    return t.hour*60+t.minute<930 and calendar.is_market_open(t,exchange=venue,include_special=False)


def permission(owner,account):
    g=universe.permission(owner,account)
    if (g.get('allow_full_sweep') is not True or g.get('include_all_listed_stocks') is not True
        or set(g['classes'])!={'index','stock'} or g['assumptions']['forward_method']!='parity'):
        raise store.ResearchError('Full index and stock scope with parity assumptions required')
    return g


class Basket:
    covers = staticmethod(covers)
    regular = staticmethod(regular)

    def __init__(self):
        self.items=[]

    def add(self,row,spot,token,pairs):
        self.items.append(dict(row=row,spot=spot,token=token,pairs=pairs))


# Provider symbology only. Every alias still needs a unique index quote token
# and eligible exchange-qualified options in today's authenticated masters.
ALIASES = {
    ("NFO","MIDCPNIFTY"):"NIFTY MID SELECT",
    ("NFO","NIFTYNXT50"):"NIFTY NEXT 50",
    ("NFO","NIFTYFPI"):"NIFTY FPI 150",
    ("BFO","FOCIT"):"BSE FOCUSED IT",
    ("BFO","SENSEX50"):"SNSX50",
}


def discover(masters,day,venues):
    basket=Basket()
    indices=list(universe.load_cfg().get("indices",[]))
    configured={(i["option_exchange"],i["option_name"]) for i in indices}
    listed={(v,r.get("name")) for v in venues for r in masters[v] if isinstance(r,dict)}
    for (venue,name),symbol in ALIASES.items():
        if (venue,name) in listed and (venue,name) not in configured:
            indices.append(dict(option_exchange=venue,option_name=name,spot_symbol=symbol))
    catalog=universe.catalog(masters,today=day,classes=['index','stock'],cfg={"indices":indices},
                             include_all_listed_stocks=True,board=basket)
    items=[x for x in basket.items if x['row']['exchange'] in venues]
    excluded=[{k:r[k] for k in ('exchange','underlying','instrument_class','reason')}
              for r in catalog['rows'] if r['exchange'] in venues and r['status']!='eligible' and r['listed_contracts']]
    if not items:
        raise store.ResearchError('No verified paired options available for these exchanges')
    from app.services.pcr_mode_rotation import discover as mode_series
    from app.services import pcr_btst_public
    now=datetime.now(store.IST)
    check={venue:pcr_btst_public.precheck(masters.get(cash),now,venue)
           for venue,cash in (("NFO","NSE"),("BFO","BSE")) if venue in venues}
    return dict(btst_check=check,series=mode_series(masters,day,venues),items=items,excluded=excluded,universe_id=catalog['universe_id'],date=day.isoformat())


class MissingReading(ReplayError):
    """A new, complete response may repair this observation."""


def quote(quotes,name,token,now):
    q=quotes.get(name)
    if q is None:
        raise MissingReading("Quote absent from provider response")
    if not isinstance(q,dict) or type(q.get("instrument_token")) is not int or q.get('instrument_token')!=token:
        raise ReplayError('Quote missing or contract identity changed')
    if not positive(q.get('last_price')):
        raise MissingReading("Last price unavailable")
    stamp=_research_quote_source_ms(q.get('timestamp'),now)
    if stamp is not None and stamp>now:
        raise ReplayError("Quote timestamp in the future")
    if stamp is None or now-stamp>30000:
        raise MissingReading('Stale or missing quote timestamp')
    return q,stamp


def freeze(basket,quotes,now):
    for item in basket['items']:
        pairs=item.pop('pairs')
        try:
            spot,_=quote(quotes,item['spot'],item['token'],now)
            item['selected']=sorted(pairs,key=lambda p:(abs(p[0]-spot['last_price']),p[0]))[:5]
        except ReplayError as exc:
            item['failure']=str(exc)


def contracts(item):
    return [item['spot']]+[item['row']['exchange']+':'+leg[1]
        for _,legs in item['selected'] for leg in legs]


def initial_frame(item, quotes, now):
    """Freeze a smaller contiguous ATM basket only before any observations exist."""
    try:
        return frame(item,quotes,now)
    except MissingReading:
        pairs=item["selected"]
        if item.get("frames") or len(pairs)<=3:
            raise
        # The initial selection is ordered by distance to spot. Remove only
        # peripheral pairs. Never skip an inner strike or join two responses.
        for length in range(len(pairs)-1,2,-1):
            reduced=pairs[:length]
            try:
                reading=frame(dict(item,selected=reduced),quotes,now)
            except MissingReading:
                continue
            item["selected"]=reduced
            item["reduced"]=True
            return reading
        raise


def frame(item,quotes,now):
    r=item['row']
    try:
        spot,stamp=quote(quotes,item['spot'],item['token'],now)
    except MissingReading as exc:
        raise MissingReading(f"Spot: {exc}") from exc
    rows=[]
    stamps=[stamp]
    for strike,legs in item['selected']:
        row={'strike':strike}
        for kind,name,token,lot,tick in legs:
            try:
                q,t=quote(quotes,r['exchange']+':'+name,token,now)
            except MissingReading as exc:
                raise MissingReading(f"{kind}: {exc}") from exc
            stamps.append(t)
            book=_research_book(q.get('depth'))
            oi=q.get('oi')
            if type(oi) is not int or not 0<=oi<=2**53-1:
                raise ReplayError('Open interest unavailable')
            prefix='call_' if kind=='CE' else 'put_'
            values=dict(symbol=name,token=token,units=lot,tick_size=tick,asof_ms=t,oi=oi,
                price=q['last_price'],volume=q.get('volume'),iv=None,depth=book,
                bid=book['buy'][0]['price'] if book else None,ask=book['sell'][0]['price'] if book else None)
            row.update({prefix+k:v for k,v in values.items()})
        rows.append(row)
    if not min(x['strike'] for x in rows)<=spot['last_price']<=max(x['strike'] for x in rows):
        raise ReplayError('Spot outside the frozen strike range')
    return dict(kind='chain',provider='kite',quote_evidence_version=1,underlying=r['underlying'],
        exchange=r['exchange'],spot=spot['last_price'],spot_asof_ms=stamp,asof_ms=min(stamps),
        expiries=[dict(expiry=r['expiry'],rows=rows)])


# Keep each spot and its entire frozen family in one authenticated response.
# Bound both the provider count and encoded GET size for long contract names.
MAX_KEYS = 250


def _groups(items):
    keys, members, size = [], [], 0
    for item in items:
        names = contracts(item)
        cost = sum(3 + len(quote_plus(name)) for name in names)
        if keys and (len(keys)+len(names)>MAX_KEYS or size+cost>7400):
            yield keys, members
            keys, members, size = [], [], 0
        keys.extend(names)
        members.append(item)
        size += cost
    if keys:
        yield keys, members


async def acquire(reader,venues,basket):
    batches = scanner_reads.QuoteBatches(MAX_KEYS, 1.05)
    started = time.monotonic()

    async def read(chunk):
        return (await reader.quote(tuple(chunk))).require_scope(reader.scope)

    async def fetch(keys):
        return await batches.collect(keys, read)

    if basket is None:
        masters={v:(await reader.master(v)).require_scope(reader.scope) for v in ('NSE','BSE','NFO','BFO')}
        basket=await asyncio.to_thread(discover,masters,datetime.now(store.IST).date(),venues)
        del masters
        quotes=await fetch(list(dict.fromkeys(x['spot'] for x in basket['items'])))
        now = universe.now_ms()
        missing = []
        for item in basket['items']:
            try:
                quote(quotes, item['spot'], item['token'], now)
            except MissingReading:
                missing.append(item['spot'])
            except ReplayError:
                pass  # freeze reports invalid identity without retrying
        if missing and time.monotonic()-started < 20:
            quotes.update(await fetch(list(dict.fromkeys(missing))[:MAX_KEYS]))
        freeze(basket,quotes,universe.now_ms())

    # Earlier failed samples cannot form a three-frame series this sweep.
    # Keep them visible in results, but don't spend later quote slots on them.
    active = [x for x in basket['items'] if 'selected' in x and 'failure' not in x]
    # In the last round serve previously lagging families closer to the
    # evaluation point. Keep the public row order and frozen strikes intact.
    if active and all(len(x.get('frames', ())) == 2 for x in active):
        active.sort(key=lambda x: x.get('last_lag_ms', 0))
    retry = []
    final = any(len(x.get('frames', ())) == 2 for x in active)

    async def sample(keys, items, again=False):
        quotes = await fetch(keys)
        now = universe.now_ms()
        for item in items:
            try:
                reading = initial_frame(item, quotes, now)
            except MissingReading as exc:
                item['failure'] = str(exc)
                if not again:
                    retry.append(item)
            except ReplayError as exc:
                item['failure'] = str(exc)
            else:
                # No mixing legs, replacing successful frames or relaxing age.
                item.setdefault('frames', []).append(reading)
                item.pop('failure', None)
                item['last_lag_ms'] = now - reading.get('asof_ms', now)

        if final and basket.get("_plans"):
            # Evaluate at receipt while the complete set is fresh. Keep the actual
            # evaluation time, even if later symbols take longer to arrive.
            complete=[x for x in items if "failure" not in x]
            if complete:
                decisions=await asyncio.to_thread(results,{"items":complete},basket["_plans"],
                                                  3,universe.now_ms(),aggregate=False)
                for item,row in zip(complete,decisions):
                    item["_decision"]=row

    for keys, items in _groups(active):
        await sample(keys, items)
    # The first batches can expire while the rest of the market loads.
    # Discard only expired observations, then reacquire the entire family.
    # A retry is never counted as a fourth sample.
    oldest = None
    if final:
        now = universe.now_ms()
        for item in active:
            if 'failure' in item or '_decision' in item:
                continue
            stamp = item['frames'][-1]['asof_ms']
            if now-stamp>30000:
                item['frames'].pop()
                item['failure'] = 'Final reading expired before evaluation'
                retry.append(item)
            elif oldest is None or stamp < oldest:
                oldest = stamp

    # At most four paced repair reads in early rounds, two on the last.
    # Leave time for evaluation and avoid aging valid final samples out.
    for i, (keys, items) in enumerate(_groups(retry)):
        if i >= (2 if final and not basket.get("_plans") else 4) or time.monotonic()-started >= 50:
            break
        if final and oldest is not None and universe.now_ms()-oldest >= 22000:
            break
        await sample(keys, items, again=True)
        if final:
            for item in items:
                if 'failure' not in item and '_decision' not in item:
                    stamp = item['frames'][-1]['asof_ms']
                    oldest = stamp if oldest is None else min(oldest, stamp)
    return basket


def results(basket,plans,cycle,now,*,aggregate=True):
    rows=[]
    for item in basket['items']:
        r=item['row']
        if cycle==3 and aggregate and "_decision" in item:
            decision=item.pop("_decision")
            if not 0<=now-decision["evaluated_ms"]<=65000:
                raise store.ResearchError("Invalid market batch chronology")
            rows.append(decision)
            continue
        p=plans[(r['exchange'],r['underlying'])]
        row={k:r[k] for k in ('exchange','underlying','instrument_class','expiry')}
        row.update(mode='continuation',state='collecting',reason=None,card=None,evaluated_ms=now)
        rows.append(row)
        if 'failure' in item:
            row.update(state='incomplete',reason=item['failure'])
            continue
        if cycle<3:
            continue
        frames=item['frames']
        try:
            if len(frames)!=3:
                raise ReplayError('Missing observation in three-reading window')
            if not 0<=now-frames[-1]['asof_ms']<=30000:
                raise ReplayError('Final reading expired before evaluation')
            rules=Rules(**{f.name:now+p.scenario_seconds*1000 if f.name=='scenario_ms' else getattr(p,f.name)
                           for f in fields(Rules)})
            result=monitor.evaluate(frames,None,expiry=p.expiry,rules=rules,now=now,
                min_spot_bps=p.min_spot_bps,min_imbalance=p.min_imbalance,session_allowed=allowed,
                forward_method='parity')
            card=result['card']
            if card:
                card['dynamic_levels']=pcr_card_intelligence.dynamic_levels(frames,card)
                card['planning']=planning_levels(debit=card['debit'],size=card['quantity'],
                    round_trip_cost=p.cost_rupees,target_rupees=p.target_rupees,
                    stop_rupees=p.planning_stop_rupees,overnight=False)
                if p.planning_stop_rupees is not None and card['planning']['stop_reference'] is None:
                    raise ReplayError('Stop reference unavailable for this contract')
                try:
                    card['intelligence']=pcr_card_intelligence.build(frames,card,session_allowed=allowed)
                except ReplayError:
                    card['intelligence']=None
            row.update(state=result['status'],reason=result['reason'],card=card)
        except (ReplayError,EconomicsError) as exc:
            row.update(state='incomplete',reason=str(exc))
    if cycle == 3 and aggregate:
        # Only aggregate counts. Do not log quotes, symbols or account data.
        reduced=sum(1 for item in basket["items"] if item.get("reduced"))
        logging.getLogger(__name__).info("PCR initial basket reductions=%d",reduced)
        counts = Counter(r['state'] for r in rows)
        reasons = Counter(r['reason'] if r['reason'] in {
            'Final reading expired before evaluation', 'Missing observation in three-reading window',
            'Open interest unavailable', 'Spot outside the frozen strike range',
            'Parity identity or source-time alignment unavailable',
            'Spot: Stale or missing quote timestamp', 'CE: Stale or missing quote timestamp',
            'PE: Stale or missing quote timestamp',
        } else 'other' for r in rows if r['state']=='incomplete')
        logging.getLogger(__name__).info("PCR board coverage states=%s gaps=%s", dict(counts), dict(reasons))
    return rows
