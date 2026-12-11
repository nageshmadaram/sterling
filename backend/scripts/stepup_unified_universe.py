"""Dated broker/exchange universe contract for isolated StepUp Next research.

The universe must be supplied from a dated, independently obtained instrument
listing and sector mapping. No hard-coded stock list is used in this mode.
Only indices with an existing calibrated stop-distance policy are tradable.
Other indices may be context-only and are explicitly reported.
"""
from datetime import date
import json
from pathlib import Path

from app.engines.stepup.engine import INDEX_STOP_DISTANCES, normalize_symbol


def read_spec(path: Path, day: date):
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("day") != day.isoformat():
        raise ValueError("universe must be dated to the replay session")
    if not isinstance(doc.get("source"), str) or not doc["source"].strip():
        raise ValueError("dated universe source required")
    symbols = doc.get("symbols")
    kinds = doc.get("instrument_types")
    sectors = doc.get("sector_by_symbol")
    indices = doc.get("index_symbols")
    if (not isinstance(symbols,list) or not symbols
            or any(not isinstance(s,str) or normalize_symbol(s)!=s for s in symbols)
            or len(set(symbols))!=len(symbols)
            or not isinstance(kinds,dict) or set(kinds)!=set(symbols)
            or any(t not in ("stock","index") for t in kinds.values())
            or not isinstance(indices,list) or len(set(indices))!=len(indices)
            or set(indices)!={s for s,t in kinds.items() if t=="index"}
            or not indices or not isinstance(sectors,dict)
            or set(sectors)!={s for s,t in kinds.items() if t=="stock"}
            or not sectors or any(not isinstance(v,str) or not v.strip() for v in sectors.values())):
        raise ValueError("invalid stock/index/sector membership")
    if any(kinds.get(s)=="stock" for s in INDEX_STOP_DISTANCES):
        raise ValueError("index cannot be classified as stock")
    unsupported = sorted(s for s in indices if s not in INDEX_STOP_DISTANCES)
    tradable = {s:t for s,t in kinds.items() if s not in unsupported}
    quote_keys = doc.get('quote_keys')
    option_exchanges = doc.get('option_exchanges')
    if quote_keys is not None:
        if (not isinstance(quote_keys,dict) or set(quote_keys)!=set(symbols)
                or any(not isinstance(k,str) or ':' not in k or k.split(':',1)[0] not in ('NSE','BSE') or not k.split(':',1)[1] for k in quote_keys.values())
                or len(set(quote_keys.values()))!=len(symbols)):
            raise ValueError('invalid dated underlying quote mapping')
    if option_exchanges is not None:
        if (not isinstance(option_exchanges,dict) or set(option_exchanges)!=set(tradable)
                or any(e not in ('NFO','BFO') for e in option_exchanges.values())):
            raise ValueError('invalid dated option exchange mapping')
    return {"symbols":tuple(symbols), "instrument_types":kinds,
            "tradable_types":tradable, "sector_by_symbol":sectors,
            "index_symbols":tuple(indices), "unsupported_index_policies":unsupported,
            "source":doc["source"], "quote_keys":quote_keys,
            "option_exchanges":option_exchanges}
