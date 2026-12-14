"""Bounded, opt-in scanner evidence. Never routes orders or claims fills.

A tape contains events delivered to SignalEngine, not the entire exchange feed.
The producer never performs disk I/O. Any queue loss, capacity limit, writer
failure, or incomplete footer invalidates exact replay. No automatic deletion.
"""
from dataclasses import asdict
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import json
import os
import subprocess
import sys
from pathlib import Path
from queue import Empty, Full, Queue
from shutil import disk_usage
from threading import Event, Thread

from .capture import Frame
from .scanner import Contract, Snapshot
from .universe import Universe

VERSION = 1
DEFAULT_MAX_BYTES = 256 * 1024 * 1024
MAX_CONFIGURED_BYTES = 2 * 1024 * 1024 * 1024
MIN_FREE_BYTES = 2 * 1024 * 1024 * 1024
FOOTER_RESERVE = 4096
DEFAULT_QUEUE_BATCHES = 512
MAX_WRITE_BATCHES = 16


def _source_identity():
    """Record reproducible source selection, not broker fills or code attestation."""
    try:
        from app.services.snapback_identity import build_sha
        commit = build_sha()
        root = Path(__file__).resolve().parents[4]
        clean = subprocess.run(['git','diff','--quiet',commit,'--','backend/app'],
                               cwd=root,timeout=3,capture_output=True)
        tree = subprocess.check_output(['git','rev-parse',commit+':backend/app'],
                                       cwd=root,timeout=3,stderr=subprocess.DEVNULL,text=True).strip()
        if clean.returncode == 0 and len(commit) == len(tree) == 40:
            return {'runtime_commit':commit,'app_tree':tree,'python':sys.version.split()[0]}
    except (OSError,subprocess.SubprocessError,ValueError):
        pass
    return None


_SOURCE_IDENTITY = _source_identity()
# Capture already owns a deepcopy of decoded ticks. Restrict the tape to fields
# used by the scanner so unrelated account or broker fields cannot leak.
TICK_FIELDS = ("instrument_token", "mode", "tradable", "exchange_timestamp",
               "last_price", "volume_traded", "depth")


def _json_default(value):
    if isinstance(value, (Decimal, date)):
        return str(value)
    raise TypeError("unsupported research evidence type")


def _line(record):
    return (json.dumps(record, default=_json_default, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _event(record):
    if record["kind"] != "frame":
        return record
    frame = record["frame"]
    snapshot = frame.snapshot
    tick = {key: snapshot.tick[key] for key in TICK_FIELDS if key in snapshot.tick}
    if isinstance(tick.get("depth"), dict):
        # The scanner uses only quantity and price, not order identifiers.
        tick["depth"] = {
            side: [{key: level[key] for key in ("price", "quantity") if key in level}
                   for level in levels] if isinstance(levels, list) else levels
            for side, levels in tick["depth"].items() if side in ("buy", "sell")
        }
    return {**record, "frame": {
        "sequence": frame.sequence, "received_unix_ms": frame.received_unix_ms,
        "received_ms": snapshot.received_ms, "epoch": snapshot.epoch, "tick": tick}}


def configured_max_bytes():
    """Explicit bounded per-run quota; never consume the disk reserve."""
    raw = os.environ.get("STERLING_APEX_RESEARCH_TAPE_MAX_MIB")
    if raw is None:
        return DEFAULT_MAX_BYTES
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 4:
        raise ValueError("invalid research tape quota")
    size = int(raw)*1024*1024
    if not DEFAULT_MAX_BYTES <= size <= MAX_CONFIGURED_BYTES:
        raise ValueError("research tape quota outside allowed range")
    return size


class TapeByteLimit(OverflowError):
    pass


class TapeFreeSpaceLimit(OSError):
    pass


class ResearchTape:
    """Single producer, bounded batch queue, single writer; partial stays partial."""

    def __init__(self, path, universe, day, min_lot, *, max_bytes=DEFAULT_MAX_BYTES,
                 min_free_bytes=MIN_FREE_BYTES, queue_batches=DEFAULT_QUEUE_BATCHES):
        if (type(max_bytes) is not int or max_bytes < 2 * FOOTER_RESERVE
                or max_bytes > MAX_CONFIGURED_BYTES
                or type(min_free_bytes) is not int or min_free_bytes < 0
                or type(queue_batches) is not int or not 1 <= queue_batches <= DEFAULT_QUEUE_BATCHES):
            raise ValueError("invalid tape limits")
        self.path = Path(path)
        self.partial = self.path.with_suffix(self.path.suffix + ".part")
        self.header = {"kind": "header", "version": VERSION, "date": day.isoformat(),
                       "min_lot": min_lot, "universe": asdict(universe)}
        if _SOURCE_IDENTITY is not None:
            self.header['source_identity'] = dict(_SOURCE_IDENTITY)
        self.max_bytes, self.min_free_bytes = max_bytes, min_free_bytes
        self.queue = Queue(maxsize=queue_batches)
        self.closing = Event()
        self.failed = Event()
        self.offered = self.dropped = self.written = 0
        self.compressed_bytes = 0
        self.queue_high_water = 0
        self.failure = None
        self.finished = False
        self.thread = Thread(target=self._write, daemon=True, name="apex-research-tape")
        self.thread.start()

    def offer(self, events):
        """Never wait for disk or queue capacity. Caller owns a completed batch."""
        if not events:
            return
        if len(events) > 64:
            raise ValueError("research batch exceeds bound")
        self.offered += len(events)
        if self.failed.is_set() or self.closing.is_set():
            self.dropped += len(events)
            return
        try:
            self.queue.put_nowait(tuple(events))
            self.queue_high_water = max(self.queue_high_water,self.queue.qsize())
        except Full:
            self.dropped += len(events)
            # Once a gap occurs the tape is not eligible for exact replay.
            self.failure = "QUEUE_OVERFLOW"
            self.failed.set()

    def abort(self, reason):
        self.failure = self.failure or reason
        self.failed.set()

    def close(self, timeout=5):
        self.closing.set()
        self.thread.join(timeout)
        return self.report()

    def report(self):
        return {"offered": self.offered, "written": self.written,
                "dropped": self.dropped, "finished": self.finished,
                "failure": self.failure,
                "writer_alive": self.thread.is_alive(),
                "compressed_bytes_written":self.compressed_bytes,
                "max_bytes":self.max_bytes,"min_free_bytes":self.min_free_bytes,
                "queued_batches":self.queue.qsize(),
                "queue_high_water_batches":self.queue_high_water,
                "queue_capacity_batches":self.queue.maxsize,
                "unwritten_events":max(0,self.offered-self.written)}

    def _write(self):
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self.path.exists():
                raise FileExistsError("tape already exists")
            fd = os.open(self.partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                size = 0

                def write(records, reserve):
                    nonlocal size
                    chunk = gzip.compress(b"".join(_line(r) for r in records),
                                          compresslevel=1, mtime=0)
                    if size + len(chunk) + reserve > self.max_bytes:
                        raise TapeByteLimit("tape byte limit")
                    if disk_usage(self.path.parent).free < self.min_free_bytes + len(chunk) + reserve:
                        raise TapeFreeSpaceLimit("tape free-space reserve")
                    out.write(chunk)
                    size += len(chunk)
                    self.compressed_bytes = size

                write([self.header], FOOTER_RESERVE)
                while not self.failed.is_set():
                    try:
                        batch = self.queue.get(timeout=.1)
                    except Empty:
                        if self.closing.is_set():
                            break
                        continue
                    # Amortize gzip headers, compression setup and filesystem
                    # reserve checks over a bounded group of already queued
                    # batches. No waiting for a group to fill, no reordering.
                    group = list(batch)
                    for _ in range(MAX_WRITE_BATCHES-1):
                        try:
                            group.extend(self.queue.get_nowait())
                        except Empty:
                            break
                    write([_event(event) for event in group], FOOTER_RESERVE)
                    self.written += len(group)
                if self.failed.is_set() or self.written != self.offered:
                    return
                write([{"kind": "footer", "events": self.written,
                        "complete": True}], 0)
                out.flush()
                os.fsync(out.fileno())
            os.replace(self.partial, self.path)
            self.finished = True
        except TapeByteLimit:
            self.abort("BYTE_CAP_REACHED")
        except TapeFreeSpaceLimit:
            self.abort("FREE_SPACE_RESERVE_REACHED")
        except OSError:
            self.abort("WRITER_IO_FAILURE")
        except (OverflowError, ValueError, TypeError, ArithmeticError, KeyError):
            self.abort("WRITER_SERIALIZATION_FAILURE")
        finally:
            # Failed evidence is already ineligible. Release retained frames
            # and stop the writer rather than polling until scanner shutdown.
            if self.failed.is_set():
                while True:
                    try:
                        self.queue.get_nowait()
                    except Empty:
                        break


def replay(path, *, adaptive_policy=None, independent_entry_score=None, require_original_source=False):
    """Replay recorded scanner decisions, not orders or exchange executions.

    Only a finalized tape with a matching footer may produce a result. Capture
    losses and stale ticks remain explicit events and retain original behavior.
    Uses the currently imported engine; a changed policy is a challenger,
    not proof of parity with the original release. No live-history callbacks.
    """
    from .live_signals import SignalEngine

    if independent_entry_score is not None and adaptive_policy is None:
        raise ValueError("independent entry requires an adaptive risk policy")
    path = Path(path)
    if path.name.endswith(".part"):
        raise ValueError("partial research tape")
    signals, progress = {}, {}

    def signal(row):
        payload = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
        sid = sha256(payload.encode()).hexdigest()
        signals[sid] = {**row, "signal_id": sid}
        return sid

    def update(sid, row):
        progress[sid] = {"signal_id": sid, **row}

    with gzip.open(path, "rt", encoding="utf-8") as source:
        header = json.loads(next(source))
        if header.get("kind") != "header" or header.get("version") != VERSION:
            raise ValueError("unsupported research tape")
        recorded_source = header.get('source_identity')
        source_matches = (isinstance(recorded_source,dict) and _SOURCE_IDENTITY is not None
                          and all(recorded_source.get(k)==_SOURCE_IDENTITY.get(k)
                                  for k in ('app_tree','python')))
        if require_original_source and (not source_matches or adaptive_policy is not None):
            raise ValueError("original policy source unavailable or mismatched")
        data = header["universe"]
        contracts = tuple(Contract(**{**row, "expiry": date.fromisoformat(row["expiry"]),
                                      "strike": Decimal(row["strike"]),
                                      "tick": Decimal(row["tick"])})
                          for row in data["contracts"])
        universe = Universe(contracts, data["stock_tokens"],
                            data["eligible_contracts"], data["eligible_stocks"])
        if adaptive_policy is None:
            engine = SignalEngine(universe, date.fromisoformat(header["date"]),
                                  min_lot=header["min_lot"], on_signal=signal, on_progress=update)
        elif independent_entry_score is None:
            from .adaptive_reference import AdaptiveReplayEngine
            engine = AdaptiveReplayEngine(universe, date.fromisoformat(header["date"]),
                                          policy=adaptive_policy, min_lot=header["min_lot"],
                                          on_signal=signal, on_progress=update)
        else:
            from .opportunity_reference import OpportunityReplayEngine
            engine = OpportunityReplayEngine(universe, date.fromisoformat(header["date"]),
                                             policy=adaptive_policy, min_lot=header["min_lot"],
                                             minimum_score=independent_entry_score,
                                             on_signal=signal, on_progress=update)
        count, footer = 0, None
        for line in source:
            event = json.loads(line)
            if footer is not None:
                raise ValueError("events after tape footer")
            kind = event["kind"]
            if kind == "footer":
                footer = event
                continue
            count += 1
            if kind == "frame":
                raw = event["frame"]
                frame = Frame(raw["sequence"], raw["received_unix_ms"],
                              Snapshot(raw["tick"], raw["received_ms"], raw["epoch"]))
                engine.consume(frame, now_ms=event["now_ms"],
                               connected=event["connected"], epoch=event["epoch"])
            elif kind == "sync":
                engine.sync_stream(event["connected"], event["epoch"])
            elif kind == "clock":
                engine.advance_clock(event["now_ms"])
            elif kind == "reset":
                engine.reset(reason=event["reason"])
            else:
                raise ValueError("unknown tape event")
        if footer is None or footer.get("complete") is not True or footer.get("events") != count:
            raise ValueError("incomplete research tape")
    result = {"signals": list(signals.values()), "progress": list(progress.values()), "events": count,
              "diagnostics": dict(engine.diagnostics),
              "execution": "NOT_MODELED", "scope": "SCANNER_DELIVERED_EVENTS"}
    result['source_provenance'] = {
        'recorded':recorded_source,'replay':_SOURCE_IDENTITY,
        'original_policy_source_matches':bool(source_matches and adaptive_policy is None),
        'original_output_parity_verified':False,
    }
    if adaptive_policy is not None:
        report = engine.research_report()
        report["recorded_universe_min_lot"] = header["min_lot"]
        report["unrestricted_lot_coverage"] = header["min_lot"] == 1
        result["adaptive_reference"] = report
    return result
