"""Private, restart-safe research journal. No credentials or order execution.

One database per operator-controlled research directory; all reads are scoped
by a server-generated run ID and authenticated owner/account. SQLite WAL is
for a single-host worker, not a distributed database.
"""
import json
import sqlite3
import uuid
from hashlib import sha256
from datetime import date, datetime, timezone
from decimal import Decimal
from .capital import session_budget
from contextlib import closing
from pathlib import Path

from .capture import Frame
from .experiment import experiment_key, require_same
from app.core.storage_capacity import require_capacity

CAPTURE_BOUNDARY_PROTOCOL = 1
BOUNDARY_REASONS = frozenset({"feed_disconnected", "worker_stopped"})


class Journal:
    def __init__(self, path):
        p = Path(path)
        require_capacity(((p.parent, 16 * 1024**2),))
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not p.exists():
            p.touch(mode=0o600, exist_ok=True)
        self.path = p
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, account TEXT NOT NULL,
                    config TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'OPEN');
                CREATE TABLE IF NOT EXISTS frames (
                    run TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
                    epoch INTEGER NOT NULL, receipt INTEGER NOT NULL,
                    unix INTEGER NOT NULL, tick TEXT NOT NULL,
                    PRIMARY KEY(run,seq));
                CREATE TABLE IF NOT EXISTS frame_admission (
                    run TEXT NOT NULL, seq INTEGER NOT NULL,
                    admitted INTEGER NOT NULL CHECK(admitted IN (0,1)),
                    PRIMARY KEY(run,seq),
                    FOREIGN KEY(run,seq) REFERENCES frames(run,seq));
                CREATE TABLE IF NOT EXISTS capture_boundaries (
                    run TEXT NOT NULL REFERENCES runs(id),
                    after_seq INTEGER NOT NULL CHECK(after_seq>=0),
                    reason TEXT NOT NULL,
                    PRIMARY KEY(run,after_seq,reason));
                CREATE TABLE IF NOT EXISTS paper_abandonments (
                    run TEXT PRIMARY KEY REFERENCES runs(id),
                    digest TEXT NOT NULL, next_experiment TEXT NOT NULL,
                    reason TEXT NOT NULL, recorded_utc TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    run TEXT NOT NULL REFERENCES runs(id), event_id TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY(run,event_id));
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def encode(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def create_run(self, owner, account, config):
        if not owner or not account:
            raise ValueError("missing authenticated scope")
        config = dict(config)
        if "session_capital_evidence" in config:
            raise ValueError("Session capital evidence must be journal-derived")
        carry = config.get("capital_carry_protocol")
        if carry is not None and (type(carry) is not int or carry != 1):
            raise ValueError("unsupported capital carry protocol")
        if carry and "research_experiment_id" not in config:
            raise ValueError("Capital carry requires declared experiment identity")
        cumulative = Decimal(0)
        prior_count = 0
        experiment = None
        if "research_experiment_id" in config:
            experiment = experiment_key(config)
            config["research_fingerprint"] = experiment[1]
        elif "research_fingerprint" in config:
            raise ValueError("fingerprint requires experiment identity")
        run = uuid.uuid4().hex
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            day = config.get("settings", {}).get("session_date")
            if not isinstance(day, str):
                raise ValueError("missing research session date")
            if carry:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError("invalid research session date")
            for old_run,old,state in db.execute(
                    "SELECT id,config,state FROM runs WHERE owner=? AND account=?",
                    (owner,account)):
                previous = json.loads(old)
                if previous.get("settings", {}).get("session_date") == day:
                    raise ValueError("Apex allows one paper run per account per session")
                evidence = self._economic_evidence(db,old_run,previous)
                unresolved = evidence["unresolved"]
                ack = db.execute("SELECT digest,next_experiment FROM paper_abandonments WHERE run=?",
                                 (old_run,)).fetchone()
                # An existing acknowledgement remains binding even if modified
                # evidence now makes the old run appear economically resolved.
                if state != "CLOSED" or unresolved or ack:
                    if not ack:
                        raise ValueError("Unresolved Apex exposure requires operator reconciliation"
                                         if unresolved else "Previous Apex run requires operator reconciliation")
                    if state == "OPEN" or ack[0] != self._abandonment_snapshot(db,old_run,state,previous)["digest"]:
                        raise ValueError("Invalid paper abandonment evidence")
                    if experiment is None or experiment[0] == previous.get("research_experiment_id"):
                        raise ValueError("Abandoned run requires a different declared experiment")
                    # The authorization names a single successor experiment.
                    # Later experiments are allowed only after that successor exists.
                    successor = any(json.loads(row[0]).get("research_experiment_id")==ack[1]
                                    for row in db.execute("SELECT config FROM runs WHERE owner=? AND account=?",
                                                          (owner,account)))
                    if experiment[0] != ack[1] and not successor:
                        raise ValueError("Paper abandonment requires declared successor experiment")
                if experiment is not None and previous.get("research_experiment_id") == experiment[0]:
                    require_same(experiment, previous)
                    if carry:
                        if date.fromisoformat(previous["settings"]["session_date"]) >= date.fromisoformat(day):
                            raise ValueError("Paper experiment sessions must advance chronologically")
                        if state != "CLOSED" or unresolved or ack:
                            raise ValueError("Incomplete capital carry evidence")
                        cumulative += Decimal(evidence["net_observed_inr"])
                        prior_count += 1
            if carry:
                initial = Decimal(str(config["capital_inr"]))
                daily_limit = Decimal(str(config["daily_loss_limit_inr"]))
                available, loss_limit = session_budget(initial,daily_limit,cumulative)
                config["session_capital_evidence"] = {
                    "initial_inr":str(initial),"prior_net_inr":str(cumulative),
                    "opening_inr":str(available),"daily_loss_limit_inr":str(loss_limit),
                    "prior_sessions":prior_count}
            db.execute("INSERT INTO runs(id,owner,account,config) VALUES(?,?,?,?)",
                       (run,owner,account,self.encode(config)))
        return run

    def session_capital(self,run,owner,account):
        with closing(self.connect()) as db:
            self.authorize(db,run,owner,account)
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            evidence = cfg.get("session_capital_evidence")
            if cfg.get("capital_carry_protocol") != 1 or not isinstance(evidence,dict):
                raise ValueError("Missing persisted session capital evidence")
            return evidence

    @staticmethod
    def authorize(db, run, owner, account, writing=False):
        row = db.execute("SELECT state FROM runs WHERE id=? AND owner=? AND account=?",
                         (run,owner,account)).fetchone()
        if row is None or (writing and row[0] != "OPEN"):
            raise ValueError("unknown or closed research run")
        return row[0]

    def append(self, run, owner, account, frames, *, admission=None):
        rows = []
        frames = tuple(frames)
        if admission is not None:
            if set(admission) != {f.sequence for f in frames} or any(type(v) is not bool for v in admission.values()):
                raise ValueError("invalid frame admission evidence")
        for f in frames:
            if not isinstance(f, Frame):
                raise ValueError("invalid capture frame")
            s = f.snapshot
            # Explicit whitelist: no broker secrets or unrelated payload fields.
            tick = {k:s.tick[k] for k in (
                "instrument_token","mode","tradable","exchange_timestamp",
                "last_price","volume_traded","oi","depth") if k in s.tick}
            rows.append((run,f.sequence,s.epoch,s.received_ms,
                         f.received_unix_ms,self.encode(tick)))
        require_capacity(((self.path.parent,
                           2 * sum(len(row[-1].encode("utf-8")) + 512 for row in rows) + 1024**2),))
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize(db,run,owner,account,True)
            for row in rows:
                old = db.execute("SELECT run,seq,epoch,receipt,unix,tick FROM frames WHERE run=? AND seq=?",
                                 row[:2]).fetchone()
                if old is not None:
                    if old != row:
                        raise ValueError("conflicting frame identity")
                else:
                    db.execute("INSERT INTO frames VALUES(?,?,?,?,?,?)",row)
                if admission is not None:
                    flag = int(admission[row[1]])
                    old_flag = db.execute("SELECT admitted FROM frame_admission WHERE run=? AND seq=?",row[:2]).fetchone()
                    if old_flag is not None and old_flag[0] != flag:
                        raise ValueError("conflicting admission evidence")
                    if old_flag is None:
                        db.execute("INSERT INTO frame_admission VALUES(?,?,?)",(*row[:2],flag))

    def record_boundary(self, run, owner, account, after_sequence, reason):
        """Persist an observed external interruption after the consumed prefix."""
        if type(after_sequence) is not int or after_sequence < 0 or reason not in BOUNDARY_REASONS:
            raise ValueError("invalid capture boundary")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize(db,run,owner,account,True)
            last = db.execute("SELECT coalesce(max(seq),0) FROM frames WHERE run=?",(run,)).fetchone()[0]
            if last != after_sequence:
                raise ValueError("capture boundary must match durable frame prefix")
            db.execute("INSERT OR IGNORE INTO capture_boundaries VALUES(?,?,?)",
                       (run,after_sequence,reason))

    def replay_boundaries(self, run, owner, account, *, limit=10000):
        """Read external interruption markers from a normally closed run."""
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError("invalid boundary limit")
        with closing(self.connect()) as db:
            if self.authorize(db,run,owner,account) != "CLOSED":
                raise ValueError("boundaries require normally closed run")
            config = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            version = config.get("capture_boundary_protocol")
            if version is None:
                return None
            if type(version) is not int or version != CAPTURE_BOUNDARY_PROTOCOL:
                raise ValueError("unsupported capture boundary protocol")
            rows = db.execute("SELECT after_seq,reason FROM capture_boundaries WHERE run=? "
                              "ORDER BY after_seq,reason LIMIT ?",(run,limit+1)).fetchall()
            last = db.execute("SELECT coalesce(max(seq),0) FROM frames WHERE run=?",(run,)).fetchone()[0]
            if (len(rows)>limit or any(reason not in BOUNDARY_REASONS or not 0<=seq<=last
                                      for seq,reason in rows)
                    or [(seq,reason) for seq,reason in rows if reason=="worker_stopped"]
                       != [(last,"worker_stopped")]):
                raise ValueError("incomplete capture boundary evidence")
            return tuple(rows)

    def event(self, run, owner, account, event_id, payload):
        encoded = self.encode(payload)
        require_capacity(((self.path.parent, 2 * len(encoded.encode("utf-8")) + 1024**2),))
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize(db,run,owner,account,True)
            old = db.execute("SELECT payload FROM events WHERE run=? AND event_id=?",
                             (run,event_id)).fetchone()
            if old is not None and old[0] != encoded:
                raise ValueError("conflicting event identity")
            if old is None:
                db.execute("INSERT INTO events VALUES(?,?,?)",(run,event_id,encoded))

    @classmethod
    def _abandonment_snapshot(cls,db,run,state,config):
        """Bind the acknowledgement to immutable terminal evidence, not a P&L adjustment."""
        digest = sha256()
        digest.update(cls.encode([run,state,config]).encode())
        counts = {}
        for table,sql in (
            ("frames","SELECT seq,epoch,receipt,unix,tick FROM frames WHERE run=? ORDER BY seq"),
            ("admission","SELECT seq,admitted FROM frame_admission WHERE run=? ORDER BY seq"),
            ("boundaries","SELECT after_seq,reason FROM capture_boundaries WHERE run=? ORDER BY after_seq,reason"),
            ("events","SELECT event_id,payload FROM events WHERE run=? ORDER BY event_id")):
            digest.update(table.encode()+b"\n")
            count = 0
            for row in db.execute(sql,(run,)):
                digest.update(cls.encode(row).encode()+b"\n")
                count += 1
            counts[table] = count
        return {"run":run,"state":state,"digest":digest.hexdigest(),
                "previous_experiment":config.get("research_experiment_id"),
                "counts":counts,"evidence":cls._economic_evidence(db,run,config)}

    def inspect_abandonment(self,run,owner,account):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            state = self.authorize(db,run,owner,account)
            if state == "OPEN":
                raise ValueError("Cannot abandon an open run")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            return self._abandonment_snapshot(db,run,state,cfg)

    def abandon_paper_run(self,run,owner,account,*,expected_digest,next_experiment,reason):
        """Local operator acknowledgement only; never settles a position or changes results."""
        if (not isinstance(next_experiment,str) or not next_experiment.strip()
                or len(next_experiment)>128 or next_experiment.strip()!=next_experiment
                or not isinstance(reason,str) or not 12<=len(reason.strip())<=500):
            raise ValueError("Explicit successor experiment and reason required")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self.authorize(db,run,owner,account)
            if state == "OPEN" or db.execute(
                "SELECT 1 FROM runs WHERE owner=? AND account=? AND state='OPEN'",(owner,account)).fetchone():
                raise ValueError("Cannot abandon while account has an open run")
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
            snapshot = self._abandonment_snapshot(db,run,state,cfg)
            if snapshot["digest"] != expected_digest:
                raise ValueError("Paper abandonment evidence digest mismatch")
            if state == "CLOSED" and not snapshot["evidence"]["unresolved"]:
                raise ValueError("Resolved run does not require abandonment")
            existing = db.execute("SELECT digest,next_experiment,reason FROM paper_abandonments WHERE run=?",(run,)).fetchone()
            if existing:
                if existing != (expected_digest,next_experiment,reason.strip()):
                    raise ValueError("Paper abandonment is immutable")
                return snapshot
            if next_experiment == cfg.get("research_experiment_id") or any(
                json.loads(row[0]).get("research_experiment_id")==next_experiment
                for row in db.execute("SELECT config FROM runs WHERE owner=? AND account=?",(owner,account))):
                raise ValueError("Successor experiment must be new")
            db.execute("INSERT INTO paper_abandonments VALUES(?,?,?,?,?)",
                       (run,expected_digest,next_experiment,reason.strip(),datetime.now(timezone.utc).isoformat()))
            return snapshot

    def report(self, run, owner, account, limit=100):
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("invalid report limit")
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            state = self.authorize(db,run,owner,account)
            config = json.loads(db.execute("SELECT config FROM runs WHERE id=?", (run,)).fetchone()[0])
            count, admitted, unknown, first, last = db.execute(
                "SELECT count(*),coalesce(sum(a.admitted=1),0),"
                "coalesce(sum(a.admitted IS NULL),0),min(f.seq),max(f.seq) "
                "FROM frames f LEFT JOIN frame_admission a ON a.run=f.run AND a.seq=f.seq "
                "WHERE f.run=?", (run,)).fetchone()
            provenance = None
            if "research_experiment_id" in config:
                key, digest = experiment_key(config)
                provenance = {"experiment_id":key,"fingerprint":digest,
                              "recorded_at_creation":"research_fingerprint" in config}
            coverage = {"admitted_frames":admitted,"unknown_admission":unknown,
                        "internal_sequence_gaps":last-first+1-count if count else 0,
                        "complete_exchange_coverage":False}
            events = db.execute("SELECT payload FROM events WHERE run=? ORDER BY rowid DESC LIMIT ?",
                                (run,limit)).fetchall()
            evidence = self._economic_evidence(db,run,config)
            # The persisted frame timestamp is the observed signal time, not a fill time.
            last_signal_ms = db.execute(
                "SELECT max(f.unix) FROM events e JOIN frames f ON f.run=e.run "
                "AND f.seq=json_extract(e.payload, '$.signal_sequence') "
                "WHERE e.run=? AND json_extract(e.payload, '$.kind')='PAPER_SIGNAL'", (run,)).fetchone()[0]
            ack = db.execute("SELECT digest,next_experiment,reason,recorded_utc FROM paper_abandonments WHERE run=?",
                             (run,)).fetchone()
            abandonment = dict(zip(("digest","next_experiment","reason","recorded_utc"),ack)) if ack else None
        return {"run":run,"state":state,"recorded_frames":count,
                "session_date":config["settings"]["session_date"],"last_signal_frame_ms":last_signal_ms,
                "provenance":provenance,"capture_coverage":coverage,
                "recent_events":[json.loads(x[0]) for x in events],
                "evidence":evidence,"paper_abandonment":abandonment,
                "session_capital":config.get("session_capital_evidence")}

    def economic_evidence(self, run, owner, account):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            self.authorize(db,run,owner,account)
            config = json.loads(db.execute("SELECT config FROM runs WHERE id=?",
                                           (run,)).fetchone()[0])
            return self._economic_evidence(db,run,config)

    @staticmethod
    def _economic_evidence(db, run, config):
        """Use the caller's already-authorized transaction and snapshot."""
        from datetime import date
        from decimal import Decimal
        from .validation import Trial, summarize
        from .paper import evidence_status

        day = date.fromisoformat(config["settings"]["session_date"])
        records = db.execute("SELECT payload FROM events WHERE run=? ORDER BY rowid",
                             (run,)).fetchall()
        signals, results = {}, {}
        for (raw,) in records:
            e = json.loads(raw)
            if e.get("kind") not in {"PAPER_SIGNAL","PAPER_RESULT"}:
                continue
            key = (e["token"],e["signal_sequence"])
            target = signals if e["kind"] == "PAPER_SIGNAL" else results
            if key in target:
                raise ValueError("duplicate economic event")
            target[key] = e
        if results.keys() - signals.keys():
            raise ValueError("result without originating signal")
        trials = []
        for key in signals:
            event = results.get(key)
            status = evidence_status(event["status"], event.get("reason")) if event else "UNRESOLVED"
            trials.append(Trial(day,str(key),status,
                Decimal(event["gross_points"]) if status == "CLOSED" else None,
                Decimal(event["net_inr"]) if status == "CLOSED" else None))
        # Results are inserted in settlement order, not originating signal order.
        # Drawdown is realized-only; unresolved exposure is never valued at zero.
        summary = summarize(trials)
        running = peak = drawdown = gross = costs = Decimal(0)
        priced = 0
        excursions = []
        closed_by_key = {key: event for key, event in results.items()
                         if evidence_status(event["status"], event.get("reason")) == "CLOSED"}
        for key, event in closed_by_key.items():
            net = Decimal(event["net_inr"])
            running += net
            peak = max(peak, running)
            drawdown = max(drawdown, peak - running)
            observation = event.get("observed_bid_excursion")
            if isinstance(observation, dict) and observation.get("version") == 1:
                mae, mfe = (Decimal(observation[k]) for k in ("mae_points", "mfe_points"))
                if (type(observation.get("samples")) is int and observation["samples"] > 0
                        and all(v.is_finite() and v >= 0 for v in (mae, mfe))):
                    excursions.append((mae, mfe))
            qty = signals[key].get("lot_size")
            if type(qty) is int and qty > 0:
                amount = Decimal(event["gross_points"]) * qty
                gross += amount
                costs += amount - net
                priced += 1
        closed_count = summary["closed"]
        summary.update(
            gross_observed_inr=str(gross) if closed_count and priced == closed_count else None,
            modeled_charges_inr=str(costs) if closed_count and priced == closed_count else None,
            realized_drawdown_inr=str(drawdown) if closed_count else None,
            closed_win_rate=str(Decimal(summary["profitable_closed"])/closed_count) if closed_count else None,
            mean_closed_net_inr=str(running/closed_count) if closed_count else None,
            excursion_sample_count=len(excursions),
            mean_observed_mae_points=str(sum((x[0] for x in excursions), Decimal(0))/len(excursions)) if excursions else None,
            mean_observed_mfe_points=str(sum((x[1] for x in excursions), Decimal(0))/len(excursions)) if excursions else None,
            economic_coverage="PARTIAL" if summary["unresolved"] else "RESOLVED",
            complete_exchange_coverage=False,
        )
        return summary

    def replay_frames(self, run, owner, account, *, after_sequence=0, limit=1000):
        """Read bounded terminal-run pages, preserving original admission.

        Legacy frames have an unknown (None) admission, not inferred approval.
        """
        from .scanner import Snapshot

        if type(after_sequence) is not int or after_sequence < 0 or type(limit) is not int or not 1 <= limit <= 5000:
            raise ValueError("invalid replay page")
        with closing(self.connect()) as db:
            if self.authorize(db,run,owner,account) == "OPEN":
                raise ValueError("replay requires terminal run")
            rows = db.execute(
                "SELECT f.seq,f.epoch,f.receipt,f.unix,f.tick,a.admitted "
                "FROM frames f LEFT JOIN frame_admission a ON a.run=f.run AND a.seq=f.seq "
                "WHERE f.run=? AND f.seq>? ORDER BY f.seq LIMIT ?",
                (run,after_sequence,limit)).fetchall()
        return [(Frame(seq,unix,Snapshot(json.loads(tick),receipt,epoch)),
                 None if admitted is None else bool(admitted))
                for seq,epoch,receipt,unix,tick,admitted in rows]

    def calibration_dataset(self, owner, account, experiment_id):
        """Return owner-scoped terminal-run research rows, never a live model.

        The operator must assign one predeclared experiment ID to comparable
        sessions. Unfinished signal paths remain censored.
        """
        from datetime import date
        from .dataset import assemble

        if not owner or not account or not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError("missing research scope or experiment identity")
        rows = []
        experiment = None
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            runs = db.execute("SELECT id,config FROM runs WHERE owner=? AND account=? "
                              "AND state IN ('CLOSED','FAILED','INTERRUPTED') ORDER BY rowid",
                              (owner,account)).fetchall()
            for run, raw in runs:
                config = json.loads(raw)
                if config.get("research_experiment_id") != experiment_id:
                    continue
                experiment = require_same(experiment, config)
                day = date.fromisoformat(config["settings"]["session_date"])
                records = db.execute("SELECT payload FROM events WHERE run=? ORDER BY rowid",
                                     (run,)).fetchall()
                rows.extend(assemble(run,day,(json.loads(x[0]) for x in records)))
        return rows

    def recover_interrupted(self, owner, account):
        """Call only under the application's exclusive single-process lease.

        A crash can occur between raw-frame persistence and result persistence.
        Never reconstruct a successful fill from such a partial journal.
        """
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id FROM runs WHERE owner=? AND account=? AND state='OPEN'",
                (owner,account)).fetchall()
            for (run,) in rows:
                db.execute("UPDATE runs SET state='INTERRUPTED' WHERE id=?", (run,))
            return [r[0] for r in rows]

    def latest(self, owner, account):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT id FROM runs WHERE owner=? AND account=? ORDER BY rowid DESC LIMIT 1",
                (owner,account)).fetchone()
        return row[0] if row else None

    def history(self, owner, account, limit=50):
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("invalid history limit")
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT id,state FROM runs WHERE owner=? AND account=? ORDER BY rowid DESC LIMIT ?",
                (owner,account,limit)).fetchall()
        return [{"run":run,"state":state} for run,state in rows]

    def close(self, run, owner, account, state="CLOSED"):
        if state not in {"CLOSED","FAILED","INTERRUPTED"}:
            raise ValueError("invalid terminal state")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize(db,run,owner,account,True)
            if state == "CLOSED":
                cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?",(run,)).fetchone()[0])
                if cfg.get("capture_boundary_protocol") is not None:
                    last = db.execute("SELECT coalesce(max(seq),0) FROM frames WHERE run=?",(run,)).fetchone()[0]
                    stopped = db.execute("SELECT after_seq FROM capture_boundaries WHERE run=? "
                                         "AND reason='worker_stopped'",(run,)).fetchall()
                    if cfg["capture_boundary_protocol"] != CAPTURE_BOUNDARY_PROTOCOL or stopped != [(last,)]:
                        raise ValueError("normal close requires final capture boundary")
            db.execute("UPDATE runs SET state=? WHERE id=?",(state,run))


class ReadOnlyJournal(Journal):
    def __init__(self,path):
        self.path = Path(path).resolve(strict=True)
        if not self.path.is_file():
            raise ValueError("journal must be a file")

    def connect(self):
        db = sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=5)
        db.execute("PRAGMA query_only=ON")
        return db
