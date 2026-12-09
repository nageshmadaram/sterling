"""Offline fidelity comparison. Requires dated, real, synchronized candle data.

Run from backend: python -m app.engines.ort_verify INPUT.json
No broker calls, orders or synthetic substitution.
"""
import argparse
import json
from datetime import date
from pathlib import Path

from app.engines.ort_reference import Contract, parse_bars, replay

REQUIRED=("symbol","side","strike","expiry","timestamp_ms","entry","stop","target")


def compare(expected,rows,coverage):
    absent=[key for key in REQUIRED if expected.get(key) is None]
    if absent:
        return {"case_id":expected.get("case_id"),"status":"UNVERIFIABLE",
                "missing_expected_fields":absent}
    candidates=[r for r in rows if r["symbol"]==expected["symbol"]
                and r["timestamp_ms"]==expected["timestamp_ms"]]
    if len(candidates)!=1:
        return {"case_id":expected.get("case_id"),
                "status":"INCOMPLETE_DATA" if coverage else "MISMATCH",
                "matched_identity_count":len(candidates)}
    row=candidates[0]
    differences={key:{"expected":expected[key],"actual":row.get(key)}
                 for key in REQUIRED if expected[key]!=row.get(key)}
    return {"case_id":expected.get("case_id"),
            "status":"MISMATCH" if differences else "INCOMPLETE_DATA" if coverage else "MATCH",
            "differences":differences,"candidate_id":row["id"]}

 
def compare_annotation(case,rows,coverage):
    """Match only chart facts, not inferred fills. Never count as exact match."""
    expected=case.get("expected",{})
    ann=case.get("chart_annotations",{})
    identity={k:expected.get(k) for k in ("side","strike","expiry")}
    if not ann or any(v is None for v in identity.values()):
        return {"case_id":case.get("case_id"),"status":"ANNOTATION_UNVERIFIABLE"}
    fields={k:ann[k] for k in ("index_structure","ce_structure","pe_structure","divergence","range") if k in ann}
    candidates=[r for r in rows if all(r.get(k)==v for k,v in identity.items())]
    matches=[r for r in candidates if all(r.get(k)==v for k,v in fields.items())]
    # Approximate image levels/times are diagnostic differences only.
    diagnostics=[{"candidate_id":r["id"],"sweep_minute":r.get("sweep_minute"),
                  "model_one_level":r.get("model_one_level"),
                  "comparison_fields":{k:{"expected":v,"observed":r.get(k)} for k,v in fields.items()}}
                 for r in candidates]
    status=("ANNOTATION_MATCH_PARTIAL_COVERAGE" if coverage else "ANNOTATION_MATCH") if matches else (
        "ANNOTATION_INCOMPLETE_DATA" if coverage else "ANNOTATION_MISMATCH")
    return {"case_id":case.get("case_id"),"status":status,"matched_ids":[r["id"] for r in matches],
            "diagnostics":diagnostics,"exact_trade_verified":False}


def verify(payload):
    day=date.fromisoformat(payload["session_date"])
    cutoff=int(payload["cutoff_minute"])
    if cutoff%5 or not 560<=cutoff<=930:
        raise ValueError("Invalid closed-candle cutoff")
    if not payload.get("data_provenance") or not payload.get("contract_master_provenance"):
        raise ValueError("Historical candle and contemporaneous master provenance required")
    contracts=[Contract(**r) for r in payload["contracts"]]
    if len({r.token for r in contracts})!=len(contracts):
        raise ValueError("Duplicate historical contract token")
    spot=parse_bars(payload["spot"],day,cutoff)
    histories={int(k):parse_bars(v,day,cutoff) for k,v in payload["histories"].items()}
    gift=parse_bars(payload["gift"],day,cutoff) if payload.get("gift") is not None else None
    previous=payload.get("previous_session")
    prior_spot=prior_gift=None
    prior_histories=None
    if previous:
        prior_day=date.fromisoformat(previous["session_date"])
        if prior_day>=day or not previous.get("data_provenance"):
            raise ValueError("Invalid previous session provenance")
        prior_spot=parse_bars(previous["spot"],prior_day,930)
        prior_histories={int(k):parse_bars(v,prior_day,930) for k,v in previous["histories"].items()}
        prior_gift=parse_bars(previous["gift"],prior_day,930) if previous.get("gift") is not None else None
    rows,coverage,diagnostics=replay(spot,contracts,histories,day,cutoff,gift=gift,
                       previous_spot=prior_spot,previous_histories=prior_histories,previous_gift=prior_gift)
    comparisons=[compare(case,rows,coverage) for case in payload["expected_cases"]]
    annotated=[compare_annotation(case,rows,coverage) for case in payload.get("annotated_cases",[])
               if case.get("session_date")==day.isoformat()]
    return {"session_date":day.isoformat(),"coverage":coverage,"diagnostics":diagnostics,
            "candidate_count":len(rows),"comparisons":comparisons,"annotation_comparisons":annotated,
            "matched":sum(c["status"]=="MATCH" for c in comparisons),
            "total":len(comparisons),"author_verified":False,
            "note":"A case match does not establish complete strategy fidelity or profitability."}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    args=parser.parse_args()
    print(json.dumps(verify(json.loads(args.input.read_text())),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
