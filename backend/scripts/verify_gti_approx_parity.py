"""Run GTI-Approx parity against an independently exported reference JSON."""
import argparse
import json
from pathlib import Path
from app.engines.gti_approx_parity import compare

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture",type=Path)
    args=parser.parse_args()
    if args.fixture.stat().st_size>12*1024*1024:
        parser.error("fixture exceeds 12 MiB")
    try:
        report=compare(json.loads(args.fixture.read_text(encoding="utf-8")))
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report["parity_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
