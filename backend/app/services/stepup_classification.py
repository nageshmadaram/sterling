"""Dated operator-supplied security/sector classification evidence.

The Kite trading master does not supply a dependable sector classification.
No static sector list or guessed membership. A source reference records
provenance, not an independently verified signature. Research use only.
"""
from datetime import datetime
from hashlib import sha256
import json

from app.services.stepup_market_breadth import valid_isin


def aware(value):
    t=datetime.fromisoformat(value)
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("classification timestamp must include timezone")
    return t


def validate_document(doc, now):
    if not isinstance(doc,dict) or set(doc)!={"source","known_at","valid_until","rows"}:
        raise ValueError("invalid classification document")
    if not isinstance(doc["source"],str) or not doc["source"].strip() or len(doc["source"])>500:
        raise ValueError("classification source required")
    start,end=aware(doc["known_at"]),aware(doc["valid_until"])
    if not start<=now<end:
        raise ValueError("classification is future-dated or expired")
    if not isinstance(doc["rows"],list) or not 1<=len(doc["rows"])<=50000:
        raise ValueError("classification rows required")
    seen=set()
    by_isin={}
    rows=[]
    for r in doc["rows"]:
        if not isinstance(r,dict) or set(r)!={"key","isin","sector"}:
            raise ValueError("expected key, isin, sector")
        key=r["key"]
        sector=r["sector"]
        isin=valid_isin(r["isin"])
        if (not isinstance(key,str) or not key.startswith(("NSE:","BSE:")) or len(key)>200
                or key in seen or not isin or not isinstance(sector,str)
                or not sector.strip() or len(sector)>120):
            raise ValueError("invalid or duplicate security classification")
        sector=" ".join(sector.split()).upper()
        if isin in by_isin and by_isin[isin]!=sector:
            raise ValueError("conflicting sector for same economic security")
        by_isin[isin]=sector
        seen.add(key)
        rows.append({"key":key,"isin":isin,"sector":sector})
    return {"source":doc["source"].strip(),"known_at":start.isoformat(),
            "valid_until":end.isoformat(),"rows":sorted(rows,key=lambda r:r["key"])}


def enrich(catalog, doc):
    result={k:dict(v) for k,v in catalog.items()}
    for r in doc["rows"]:
        item=result.get(r["key"])
        if item is None or item["kind"]!="stock":
            continue
        broker_id=valid_isin(item.get("isin"))
        if broker_id and broker_id!=r["isin"]:
            raise ValueError("classification contradicts broker identity")
        item["isin"]=r["isin"]
        item["sector"]=r["sector"]
    return result


def digest(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(",",":")).encode()).hexdigest()
