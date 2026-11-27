"""Local, read-only Apex validation command: python -m app.engines.apex.validate_cli."""
import argparse
import json
import sqlite3
from pathlib import Path

from .journal import Journal
from .validation_workflow import evaluate_runs, parse_plan


class ReadOnlyJournal(Journal):
    def __init__(self,path):
        self.path = Path(path).resolve(strict=True)
        if not self.path.is_file():
            raise ValueError("journal must be a file")

    def connect(self):
        db = sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=5)
        db.execute("PRAGMA query_only=ON")
        return db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan",required=True,type=Path)
    parser.add_argument("--digest-only",action="store_true")
    parser.add_argument("--db")
    parser.add_argument("--owner")
    parser.add_argument("--account")
    parser.add_argument("--runs",nargs="+")
    args = parser.parse_args()
    with args.plan.open(encoding="utf-8") as f:
        plan = parse_plan(json.load(f))
    if args.digest_only:
        print(plan.digest)
        return 0
    if not all((args.db,args.owner,args.account,args.runs)):
        parser.error("db, owner, account and runs are required")
    report = evaluate_runs(ReadOnlyJournal(args.db),args.runs,args.owner,args.account,plan)
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    return 0 if report["status"]=="DESCRIPTIVE_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
