"""Offline comparison with independently exported default Pine GTI-Approx events.

This does not run Pine or derive expected events from Sterling. The operator
supplies identical aligned spot/futures inputs and a separate confirmed export.
A passing comparison applies only to the supplied dates, inputs and defaults.
"""
from datetime import date, datetime
from math import isfinite, isclose
from app.engines.gti_approx import Bar, IST, replay

SCHEMA="gti-pine-parity-v1"
FIELDS=("side","signal","zone","signal_at","status","entry","stop","target",
        "exit_bar","exit_reason","exit_price")
NUMERIC={"entry","stop","target","exit_price"}
LIMIT=30000

def instant(v):
    t=datetime.fromisoformat(v)
    if t.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return t.astimezone(IST)

def compare(document):
    if document.get("schema")!=SCHEMA or document.get("settings")!="pine_v6_defaults":
        raise ValueError("default Pine parity fixture required")
    interval=document["interval"]
    if interval not in (3,5):
        raise ValueError("unsupported interval")
    rows=document["bars"]
    expected=document["expected_sessions"]
    if not isinstance(rows,list) or not 0<len(rows)<=LIMIT or not isinstance(expected,list) or not expected:
        raise ValueError("bounded candles and expected sessions required")
    if not isinstance(document.get("reference_source"),str) or not document["reference_source"].strip():
        raise ValueError("independent reference source required")
    bars=[Bar(instant(r[0]),*r[1:]) for r in rows]
    result=replay(bars,interval=interval,as_of=instant(document["as_of"]))
    by_day={s["date"]:s for s in result["sessions"]}
    days=[date.fromisoformat(s["date"]).isoformat() for s in expected]
    if days!=sorted(set(days)) or any(d not in by_day for d in days):
        raise ValueError("duplicate, unordered or absent expected session")
    # Require every session from the first evaluated date to the last;
    # no cherry-picking profitable or otherwise matching signals.
    span=[d for d in by_day if days[0]<=d<=days[-1]]
    if span!=days:
        raise ValueError("reference session coverage incomplete")
    differences=[]
    matched=0
    count=0
    def mismatch(day,field,want,got,signal=None):
        differences.append(dict(date=day,signal=signal,field=field,expected=want,actual=got))
    for e in expected:
        day=e["date"]
        actual=by_day[day]
        if actual["atr"] is None or actual["weekly_profile"] is None:
            raise ValueError("reference comparison requires full daily and weekly warmup")
        for k in ("compression_count","bias","no_trade","skipped"):
            if k not in e:
                raise ValueError("missing reference context: "+k)
            if type(e[k])!=type(actual[k]) or e[k]!=actual[k]:
                mismatch(day,k,e[k],actual[k])
        if not isinstance(e.get("signals"),list):
            raise ValueError("missing expected signal list")
        exp=e["signals"]
        got=actual["signals"]
        count+=len(exp)
        if len(exp)!=len(got):
            mismatch(day,"signal_count",len(exp),len(got))
        for i,(a,b) in enumerate(zip(exp,got)):
            before=len(differences)
            for k in FIELDS:
                if k not in a:
                    raise ValueError("missing expected signal field: "+k)
                x,y=a[k],b.get(k)
                if k in NUMERIC and x is not None:
                    if type(x) not in (int,float) or not isfinite(x):
                        raise ValueError("invalid reference price")
                    same=type(y) in (int,float) and isfinite(y) and isclose(x,y,rel_tol=0,abs_tol=0.05)
                elif k in ("signal_at","exit_bar") and x is not None:
                    same=y is not None and instant(x)==instant(y)
                else:
                    same=x==y
                if not same:
                    mismatch(day,k,x,y,i)
            matched+=before==len(differences)
    return dict(schema=SCHEMA,reference_source=document["reference_source"],
        interval=interval,compared_sessions=len(days),reference_signals=count,matched_signals=matched,
        differences=differences,context_and_event_match=not differences,
        signal_evidence_present=count>0,parity_pass=not differences and count>0,
        scope="supplied_default_reference_only",reference_authenticity_independently_verified=False,
        research_only=True,live_execution=False,promotion_eligible=False)
