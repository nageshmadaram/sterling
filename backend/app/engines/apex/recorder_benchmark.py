"""Offline recorder stress test using an existing finalized tape.

Paces scanner-delivered events at a chosen accelerated rate, not exchange
timestamps. Compares every event in order; never connects to a broker.
"""
import argparse
from datetime import date
from decimal import Decimal
import gzip
import json
from pathlib import Path
from time import monotonic, sleep

from .capture import Frame
from .research_tape import ResearchTape, VERSION, configured_max_bytes
from .scanner import Contract, Snapshot
from .universe import Universe


def benchmark(source_path, output_path, rate):
    source_path, output_path = Path(source_path), Path(output_path)
    if type(rate) is not int or not 100 <= rate <= 5000:
        raise ValueError("rate must be 100 to 5000 events/second")
    if not source_path.name.endswith(".jsonl.gz") or not output_path.name.endswith(".jsonl.gz"):
        raise ValueError("finalized tape paths required")
    if source_path.resolve() == output_path.resolve() or output_path.exists() or Path(str(output_path)+".part").exists():
        raise ValueError("benchmark requires a new output path")
    source_stat = source_path.stat()
    with gzip.open(source_path,"rt",encoding="utf-8") as source:
        header = json.loads(next(source))
        if header.get("kind")!="header" or header.get("version")!=VERSION:
            raise ValueError("unsupported tape")
        data = header["universe"]
        contracts = tuple(Contract(**{**r,"expiry":date.fromisoformat(r["expiry"]),
                                      "strike":Decimal(r["strike"]),"tick":Decimal(r["tick"])})
                          for r in data["contracts"])
        universe = Universe(contracts,data["stock_tokens"],data["eligible_contracts"],data["eligible_stocks"])
        tape = ResearchTape(output_path,universe,date.fromisoformat(header["date"]),
                            header["min_lot"],max_bytes=configured_max_bytes())
        count, footer, batch = 0,None,[]
        started = monotonic()

        def offer():
            if batch:
                tape.offer(batch)
                batch.clear()
                delay = started+count/rate-monotonic()
                if delay>0:
                    sleep(delay)
                if tape.failed.is_set():
                    raise RuntimeError("recorder stress failed: "+str(tape.report()))

        try:
            for line in source:
                event = json.loads(line)
                if footer is not None:
                    raise ValueError("events after footer")
                if event["kind"]=="footer":
                    footer = event
                    continue
                if event["kind"]=="frame":
                    r = event["frame"]
                    event["frame"] = Frame(r["sequence"],r["received_unix_ms"],
                                          Snapshot(r["tick"],r["received_ms"],r["epoch"]))
                elif event["kind"] not in {"sync","clock","reset"}:
                    raise ValueError("unknown event")
                batch.append(event)
                count += 1
                if len(batch)==64:
                    offer()
            offer()
            if footer is None or footer.get("complete") is not True or footer.get("events")!=count:
                raise ValueError("incomplete source tape")
        except BaseException:
            tape.abort("BENCHMARK_SOURCE_OR_LOAD_FAILED")
            raise
        finally:
            report = tape.close(timeout=30)
        elapsed = monotonic()-started
    if not report["finished"] or report["offered"]!=count or report["written"]!=count or report["dropped"]:
        raise RuntimeError("recorder stress incomplete: "+str(report))
    from itertools import zip_longest
    with gzip.open(source_path,"rt",encoding="utf-8") as original, gzip.open(output_path,"rt",encoding="utf-8") as recorded:
        for i,(a,b) in enumerate(zip_longest(original,recorded)):
            if a is None or b is None or json.loads(a)!=json.loads(b):
                raise ValueError("record mismatch at line "+str(i+1))
    final_stat = source_path.stat()
    if (source_stat.st_size,source_stat.st_mtime_ns,source_stat.st_ino)!=(final_stat.st_size,final_stat.st_mtime_ns,final_stat.st_ino):
        raise ValueError("source changed during benchmark")
    return {**report,"events":count,"elapsed_seconds":round(elapsed,3),
            "requested_events_per_second":rate,"achieved_events_per_second":round(count/elapsed,2),
            "event_parity":True,"source_bytes":source_stat.st_size,
            "output_bytes":output_path.stat().st_size,
            "scope":"OFFLINE_RECORDER_ONLY_NOT_CONCURRENT_PRODUCTION_LOAD"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--rate",type=int,default=2000)
    args = p.parse_args()
    print(json.dumps(benchmark(args.source,args.output,args.rate),indent=2))


if __name__=="__main__":
    main()
