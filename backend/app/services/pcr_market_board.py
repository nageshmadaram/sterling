"""Three synchronous, user-initiated Kite samples. No raw data retention."""
import asyncio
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

# Research only. NSE/FAOP/78112 and BSE notice 20261222-8. No special sessions.
CLOSED_2027 = {'01-26','03-10','03-22','03-26','04-14','04-15','04-19','05-17','06-16','10-29'}


def covers(day):
    return calendar.calendar_covers(day) or day.year == 2027


def regular(day, venue):
    if calendar.calendar_covers(day):
        return calendar.is_trading_day(day,venue) and calendar.special_session(day) is None
    return day.year == 2027 and day.weekday()<5 and day.strftime('%m-%d') not in CLOSED_2027


def allowed(stamp, venue):
    t = datetime.fromtimestamp(stamp/1000,store.IST)
    if venue not in ('NFO','BFO') or not regular(t.date(),venue):
        return False
    if calendar.calendar_covers(t.date()):
        return t.hour*60+t.minute<930 and calendar.is_market_open(t,exchange=venue,include_special=False)
    return 555<=t.hour*60+t.minute<930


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
    return dict(items=items,excluded=excluded,universe_id=catalog['universe_id'],date=day.isoformat())


def quote(quotes,name,token,now):
    q=quotes.get(name)
    if not isinstance(q,dict) or type(q.get("instrument_token")) is not int or q.get('instrument_token')!=token or not positive(q.get('last_price')):
        raise ReplayError('Quote missing or contract identity changed')
    stamp=_research_quote_source_ms(q.get('timestamp'),now)
    if stamp is None or not 0<=now-stamp<=30000:
        raise ReplayError('Stale or missing quote timestamp')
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


def frame(item,quotes,now):
    r=item['row']
    spot,stamp=quote(quotes,item['spot'],item['token'],now)
    rows=[]
    stamps=[stamp]
    for strike,legs in item['selected']:
        row={'strike':strike}
        for kind,name,token,lot,tick in legs:
            q,t=quote(quotes,r['exchange']+':'+name,token,now)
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


async def acquire(reader,venues,basket):
    next_read = 0.0
    loop = asyncio.get_running_loop()
    async def fetch(keys):
        nonlocal next_read
        result={}
        for start in range(0,len(keys),180):
            await asyncio.sleep(max(0,next_read-loop.time()))
            next_read = loop.time()+1.05
            data=(await reader.quote(tuple(keys[start:start+180]))).require_scope(reader.scope)
            result.update(data)
        return result

    if basket is None:
        masters={v:(await reader.master(v)).require_scope(reader.scope) for v in ('NSE','BSE','NFO','BFO')}
        basket=await asyncio.to_thread(discover,masters,datetime.now(store.IST).date(),venues)
        del masters
        quotes=await fetch(list(dict.fromkeys(x['spot'] for x in basket['items'])))
        freeze(basket,quotes,universe.now_ms())
    # A family and its spot must share one quote response.
    groups=[]
    for item in basket['items']:
        if 'selected' not in item:
            continue
        keys=contracts(item)
        if not groups or len(groups[-1][0])+len(keys)>180:
            groups.append(([],[]))
        groups[-1][0].extend(keys)
        groups[-1][1].append(item)
    for keys,items in groups:
        quotes=await fetch(keys)
        now=universe.now_ms()
        for item in items:
            if 'failure' in item:
                continue
            try:
                item.setdefault('frames',[]).append(frame(item,quotes,now))
            except ReplayError as exc:
                item['failure']=str(exc)
    return basket


def results(basket,plans,cycle,now):
    rows=[]
    for item in basket['items']:
        r=item['row']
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
            if len(frames)!=3 or not 0<=now-frames[-1]['asof_ms']<=30000:
                raise ReplayError('Incomplete or stale observation window')
            rules=Rules(**{f.name:now+p.scenario_seconds*1000 if f.name=='scenario_ms' else getattr(p,f.name)
                           for f in fields(Rules)})
            result=monitor.evaluate(frames,None,expiry=p.expiry,rules=rules,now=now,
                min_spot_bps=p.min_spot_bps,min_imbalance=p.min_imbalance,session_allowed=allowed,
                forward_method='parity')
            card=result['card']
            if card:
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
    return rows
