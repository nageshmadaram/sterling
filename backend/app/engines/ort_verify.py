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
    rows,coverage,diagnostics=replay(spot,contracts,histories,day,cutoff)
    comparisons=[compare(case,rows,coverage) for case in payload["expected_cases"]]
    return {"session_date":day.isoformat(),"coverage":coverage,"diagnostics":diagnostics,
            "candidate_count":len(rows),"comparisons":comparisons,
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
