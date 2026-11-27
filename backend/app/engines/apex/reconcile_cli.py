"""Local PAPER-only abandonment. Never sends orders or changes economic evidence."""
import argparse
import json
from pathlib import Path

from .journal import Journal
from .validate_cli import ReadOnlyJournal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True,type=Path)
    parser.add_argument("--owner",required=True)
    parser.add_argument("--account",required=True)
    parser.add_argument("--run",required=True)
    parser.add_argument("--acknowledge-paper-abandonment",action="store_true")
    parser.add_argument("--worker-stopped",action="store_true")
    parser.add_argument("--digest")
    parser.add_argument("--next-experiment")
    parser.add_argument("--reason")
    args = parser.parse_args()
    path = args.db.resolve(strict=True)
    if not path.is_file():
        parser.error("existing journal required")
    if args.acknowledge_paper_abandonment:
        if not args.worker_stopped or not all((args.digest,args.next_experiment,args.reason)):
            parser.error("stop worker, review digest and explicitly declare successor and reason")
        journal = Journal(path)
        result = journal.abandon_paper_run(args.run,args.owner,args.account,
            expected_digest=args.digest,next_experiment=args.next_experiment,reason=args.reason)
        result["paper_abandonment_recorded"] = True
    else:
        # Opening old journals read-only must not migrate them. Older databases
        # without the boundary table require an offline schema upgrade first.
        result = ReadOnlyJournal(path).inspect_abandonment(args.run,args.owner,args.account)
    print(json.dumps(result,sort_keys=True,indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
