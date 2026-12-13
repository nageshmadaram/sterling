"""Structural checks only. No market prices or trading outcomes are fabricated."""
import unittest
from unittest.mock import Mock, patch, AsyncMock
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.stepup_next_dynamic_ticker import DynamicNextTickerBook, observe_record, drain, on_stream_status, _collectors
from app.services.stepup_next_qualification import select_original
from app.services.stepup_next import StepUpNextBook
from app.services.stepup_unified_coverage import issues_for_coverage

IST=ZoneInfo("Asia/Kolkata")


class OriginalIntegration(unittest.TestCase):
    def test_original_no_observation_is_not_a_signal(self):
        book=StepUpNextBook("2026-12-11",instrument_types={"RELIANCE":"stock"})
        result=book.snapshot(datetime(2026,12,11,10,0,tzinfo=IST),market_open=True)
        self.assertEqual(result["watch_count"],0)
        self.assertEqual(len(result["rows"]),1)
        self.assertFalse(result["rows"][0]["data_eligible"])
        self.assertFalse(result["live_execution"])

    def test_exchange_identity_and_unsupported_index(self):
        catalog={
            "NSE:RELIANCE":{"key":"NSE:RELIANCE","quote_key":"NSE:RELIANCE",
                            "symbol":"RELIANCE","kind":"stock","instrument_token":1},
            "BSE:RELIANCE":{"key":"BSE:RELIANCE","quote_key":"BSE:RELIANCE",
                            "symbol":"RELIANCE","kind":"stock","instrument_token":2},
            "NSE:OTHER INDEX":{"key":"NSE:OTHER INDEX","quote_key":"NSE:OTHER INDEX",
                            "symbol":"OTHER INDEX","kind":"index","instrument_token":3},
        }
        plan={"candidates":{"one":"NSE:RELIANCE","two":"BSE:RELIANCE","three":"NSE:OTHER INDEX"}}
        book=DynamicNextTickerBook("2026-12-11",catalog,plan)
        self.assertEqual(book.token_to_key,{1:"NSE:RELIANCE",2:"BSE:RELIANCE"})
        self.assertIsNot(book.books["NSE:RELIANCE"][1],book.books["BSE:RELIANCE"][1])
        self.assertEqual(book.unsupported["NSE:OTHER INDEX"],"NO_ORIGINAL_LADDER_POLICY")
        result=book.snapshot(datetime(2026,12,11,10,0,tzinfo=IST),market_open=True)
        self.assertEqual(result["observed"],0)
        self.assertFalse(any(r["data_eligible"] for r in result["rows"].values()))

    def test_no_context_or_watches_cannot_create_opportunities(self):
        result=select_original({}, {}, {"candidates":{},"references":{}},
                               {"references":{},"coverage":None},{"coverage":None},
                               trackers={},at=0)
        self.assertEqual(result["raw_watches"],[])
        self.assertEqual(result["unified"],[])
        self.assertEqual(result["sectoral"],[])
        self.assertTrue(all(not rows for rows in result["lanes"].values()))
        self.assertFalse(result["live_execution"])

    def test_absent_original_ticker_evidence_is_flagged(self):
        report={"signal_source":"original","coverage":{
            "candidate_observations":0,"fresh_candidate_observations":0,
            "paired_candidate_observations":0,"reference_observations":0,
            "ready_reference_observations":0,"sector_mapping_coverage":None,
            "identity_quarantined":0,"invalid_option_depth":0,
            "option_sides":{"CE":{"requested":0},"PE":{"requested":0}}
        },"ticker_supported":0,"ticker_seeded":0,"ticker_observations":0}
        issues=issues_for_coverage(report)
        self.assertIn("ORIGINAL_TICKER_EVIDENCE_ABSENT",issues)
        self.assertIn("ORIGINAL_TICKER_OPENING_COVERAGE_LOW",issues)


    def test_binary_epoch_clock_conversion_with_synthetic_price(self):
        # Parser-only fixture; no broker observation or trading outcome.
        book=Mock(day="2026-12-11")
        stamp=int(datetime(2026,12,11,9,15,25,tzinfo=IST).timestamp())
        observe_record(book,1,{"last_trade_time":stamp,"exchange_timestamp":stamp,
                               "last_price":100},None,stamp*1000+10)
        book.observe.assert_called_once()
        token,sample=book.observe.call_args.args
        self.assertEqual(token,1)
        self.assertEqual(sample.ts_s,stamp)
        self.assertEqual(sample.received_ms,stamp*1000+10)
        self.assertEqual(sample.ltp,100)
        self.assertIsNone(sample.session_open)

    def test_stream_disconnect_does_not_resume_unknown_path(self):
        book=Mock(day="2026-12-11",overflow=False,token_to_key={1:"a"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque(),"ever_connected":True,"disconnect_pending":False}
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        with patch.dict(_collectors,{"owner":state},clear=True):
            on_stream_status("owner","other",False)
            self.assertFalse(state["disconnect_pending"])
            on_stream_status("owner","account",False)
            on_stream_status("owner","account",True)
            self.assertTrue(state["disconnect_pending"])
            with patch("app.services.exchanges.kite.ticker_manager.status",
                       return_value={"connected":True,"account_id":"account","subscribed":[1]}):
                drain("owner",state,now)
        book.invalidate_seeded.assert_called_once_with(
            "Ticker disconnected; observed ladder path interrupted",int(now.timestamp()*1000))

    def test_ticker_queue_does_not_process_future_receipt(self):
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        future=int(now.timestamp()*1000)+1
        book=Mock(day="2026-12-11",overflow=False,token_to_key={1:"a"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque([(1,{},None,future)]),
               "ever_connected":True,"disconnect_pending":False}
        with patch("app.services.exchanges.kite.ticker_manager.status",
                   return_value={"connected":True,"account_id":"account","subscribed":[1]}):
            self.assertFalse(drain("owner",state,now))
        self.assertEqual(len(state["queue"]),1)
        book.observe.assert_not_called()


    def test_membership_edit_retains_only_unchanged_listing_identity(self):
        item={"key":"NSE:RELIANCE","quote_key":"NSE:RELIANCE",
              "symbol":"RELIANCE","kind":"stock","instrument_token":1}
        catalog={"NSE:RELIANCE":item}
        plan={"candidates":{"identity":"NSE:RELIANCE"}}
        old=DynamicNextTickerBook("2026-12-11",catalog,plan)
        same=DynamicNextTickerBook("2026-12-11",catalog,plan)
        self.assertEqual(same.retain_continuous(old),{1})
        self.assertIs(same.books["NSE:RELIANCE"][1],old.books["NSE:RELIANCE"][1])
        changed=DynamicNextTickerBook("2026-12-11",
            {"NSE:RELIANCE":{**item,"instrument_token":2}},plan)
        self.assertEqual(changed.retain_continuous(old),set())
        self.assertIsNot(changed.books["NSE:RELIANCE"][1],old.books["NSE:RELIANCE"][1])
        tomorrow=DynamicNextTickerBook("2026-12-14",catalog,plan)
        self.assertEqual(tomorrow.retain_continuous(old),set())


class ScannerPacing(unittest.IsolatedAsyncioTestCase):
    async def test_quote_rate_failure_enters_shared_cooldown(self):
        from app.services import stepup_unified_quote_gate as gate
        from tempfile import TemporaryDirectory
        import os
        client=Mock()
        client.get_quote=AsyncMock(side_effect=RuntimeError("429"))
        with TemporaryDirectory() as directory:
            path=os.path.join(directory,"scope.lock")
            with patch.object(gate,"_open",side_effect=lambda scope:os.open(path,os.O_CREAT|os.O_RDWR,0o600)):
                with self.assertRaisesRegex(RuntimeError,"429"):
                    await gate.quote(client,"scope",["NSE:RELIANCE"])
                with self.assertRaisesRegex(RuntimeError,"STEPUP_QUOTE_COOLDOWN"):
                    await gate.quote(client,"scope",["NSE:RELIANCE"])
                client.get_quote.assert_awaited_once()

    async def test_invalid_quote_batch_never_calls_broker(self):
        from app.services import stepup_unified_quote_gate as gate
        client=Mock()
        client.get_quote=AsyncMock()
        with self.assertRaisesRegex(ValueError,"invalid StepUp quote batch"):
            await gate.quote(client,"scope",[])
        client.get_quote.assert_not_awaited()

    async def test_shared_lock_contention_never_calls_broker(self):
        from app.services import stepup_unified_quote_gate as gate
        from tempfile import TemporaryDirectory
        import os,fcntl
        client=Mock()
        client.get_quote=AsyncMock()
        with TemporaryDirectory() as directory:
            path=os.path.join(directory,"scope.lock")
            fd=os.open(path,os.O_CREAT|os.O_RDWR,0o600)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with patch.object(gate,"LOCK_TIMEOUT",0), patch.object(gate,"_open",side_effect=lambda scope:os.open(path,os.O_RDWR)):
                    with self.assertRaisesRegex(RuntimeError,"STEPUP_SHARED_QUOTE_BUSY"):
                        await gate.quote(client,"scope",["NSE:RELIANCE"])
                client.get_quote.assert_not_awaited()
            finally:
                os.close(fd)


class ObservedHistoryStructure(unittest.TestCase):
    def test_no_observations_do_not_create_history_files(self):
        from app.services import stepup_next_observed_history as h
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            root=Path(d)/"data"
            with patch.object(h,"state_path",return_value=root), patch.object(h,"_verify_card_path"):
                self.assertEqual(h.save("a"*24,"2026-12-11",[]),"NO_QUALIFIED_OBSERVATIONS")
                self.assertFalse(root.exists())
                result=h.load("a"*24,"2026-12-11")
                self.assertEqual(result["rows"],[])
                self.assertFalse(result["active_state_restorable"])

    def test_history_scope_and_no_actionable_restore(self):
        from app.services import stepup_next_observed_history as h
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as d:
            with patch.object(h,"state_path",return_value=Path(d)/"data"), patch.object(h,"_verify_card_path"):
                path=h._directory("a"*24,create=True)/"2026-12-11.json"
                doc=h._empty("2026-12-11","a"*24)
                doc["active_state_restorable"]=True
                path.write_text(json.dumps(doc))
                path.chmod(0o600)
                with self.assertRaisesRegex(ValueError,"invalid observed history identity"):
                    h.load("a"*24,"2026-12-11")
                self.assertEqual(h.load("b"*24,"2026-12-11")["rows"],[])
                with self.assertRaises(ValueError):
                    h.load("../unsafe","2026-12-11")

    def test_blocked_or_experimental_snapshots_never_become_history(self):
        from app.services import stepup_next_observed_history as h
        for snapshot in (
            {"signal_source":"experimental","market_open":True,"live_execution":False},
            {"signal_source":"original","market_open":False,"live_execution":False},
            {"signal_source":"original","market_open":True,"live_execution":False,
             "original_ticker":{"feed_blocked":True}},
        ):
            self.assertEqual(h.observation_rows(snapshot,1),[])


class ObservedHistoryWriteValidation(unittest.TestCase):
    def test_invalid_rows_rejected_before_history_directory_allocation(self):
        from app.services import stepup_next_observed_history as h
        base={"mode":"unified","watch_side":"CE","observation_id":"a"*64,
              "actionable":False,"outcome":"NOT_TRACKED"}
        with patch.object(h,"_directory") as directory:
            for row in ({**base,"actionable":True},
                        {**base,"observation_id":"bad"},
                        {**base,"outcome":"FILLED"},
                        base):
                with self.subTest(row=row), self.assertRaises(ValueError):
                    h.save("a"*24,"2026-12-11",[row])
            with self.assertRaises(ValueError):
                h.save("a"*24,"2026-12-11",[],audit=[{}])
            directory.assert_not_called()


class SupervisorEnrollment(unittest.TestCase):
    def test_regular_preopen_enrolls_only_current_real_account(self):
        from app.services import db, stepup_dynamic_scan as scan
        from app.services.exchanges.kite import accounts
        from types import SimpleNamespace
        now=datetime(2026,12,11,9,10,tzinfo=IST)
        candidates=[SimpleNamespace(user_id="owner",id="account",last_login_at_ms=1),
                    SimpleNamespace(user_id="other",id="old",last_login_at_ms=2)]
        with patch.object(db,"is_available",return_value=True), \
             patch.object(scan,"is_trading_day",return_value=True), \
             patch.object(scan,"special_session",return_value=None), \
             patch.object(accounts,"live_accounts",return_value=candidates), \
             patch.object(scan.stepup_signals,"_account_matches",side_effect=lambda uid,aid,stamp:uid=="owner"):
            self.assertEqual(scan.active_accounts(now),{("owner","account",1)})
            self.assertEqual(scan.active_accounts(now.replace(hour=16)),set())

    def test_unavailable_database_blocks_enrollment(self):
        from app.services import db, stepup_dynamic_scan as scan
        from app.services.exchanges.kite import accounts
        with patch.object(db,"is_available",return_value=False), patch.object(accounts,"live_accounts") as get:
            self.assertEqual(scan.active_accounts(datetime(2026,12,11,9,10,tzinfo=IST)),set())
            get.assert_not_called()


class ScannerRequestPath(unittest.IsolatedAsyncioTestCase):
    """Exercise the real scanner control flow, with absent market observations.

    The only substitutes are account identity, catalog metadata, clock/session,
    and transport availability. No market price or outcome is fabricated.
    """
    async def test_original_request_path_with_no_market_observations(self):
        from app.services import stepup_dynamic_scan as scan
        from app.services.strategy_universe import default_config
        from app.services.exchanges.kite import ticker_manager
        from app.services import stepup_next_dynamic_ticker as ticker
        from types import SimpleNamespace
        user=SimpleNamespace(user_id="structural-owner",view="real")
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        item={"key":"NSE:RELIANCE","quote_key":"NSE:RELIANCE",
              "symbol":"RELIANCE","name":"Reliance Industries",
              "kind":"stock","exchange":"NSE","segments":["NSE","NFO"],
              "instrument_token":1,"fno":True,"option_eligible":True,
              "option_families":[{"exchange":"NFO","name":"RELIANCE","paired_options":True}],
              "default_selected":True,"quote_supported":True}
        catalog={item["key"]:item}
        client=Mock()
        client.get_quote=AsyncMock(return_value={})
        with patch.dict(scan._states,{},clear=True), patch.dict(ticker._collectors,{},clear=True), \
             patch.object(scan,"_lock",__import__("asyncio").Lock()), \
             patch.object(scan,"datetime",Mock(now=Mock(return_value=now))), \
             patch.object(scan,"session_phase",return_value="continuous"), \
             patch.object(scan,"is_trading_day",return_value=True), \
             patch.object(scan,"special_session",return_value=None), \
             patch.object(scan.universe,"context",AsyncMock(return_value=("scope",catalog,{},client,1))), \
             patch.object(scan.universe,"load_config",return_value=default_config()), \
             patch.object(scan.universe,"load_classification",return_value=(None,"CLASSIFICATION_NOT_IMPORTED")), \
             patch.object(scan.stepup_signals,"_account_matches",return_value=True), \
             patch.object(ticker_manager,"status",return_value={"connected":True,"account_id":"account","subscribed":[1]}), \
             patch.object(ticker_manager,"subscribe",AsyncMock(return_value={"ok":True})), \
             patch.object(scan,"paced_quote",AsyncMock(return_value={})) as quote:
            for mode in ("unified","sector","market"):
                result=await scan.scan(user,"account",mode,source="original")
                self.assertEqual(result["mode"],mode)
                self.assertEqual(result["signal_source"],"original")
                self.assertEqual(result["scanner_count"],1)
                self.assertEqual(result["requested_listing_count"],1)
                self.assertEqual(result["observed_listing_count"],0)
                self.assertEqual(result["fresh_count"],0)
                self.assertEqual(result["watches"],[])
                self.assertEqual(result["original_ticker"]["observed"],0)
                self.assertEqual(result["unified"]["source"],"original_stepup_next_ticker")
                self.assertTrue(all(not r for r in result["unified"]["lanes"].values()))
                self.assertFalse(result["live_execution"])
                self.assertFalse(result["profitability_verified"])
            quote.assert_awaited_once()

    async def test_changed_account_fails_before_publication(self):
        from app.services import stepup_dynamic_scan as scan
        from app.services.strategy_universe import default_config
        from app.services import stepup_next_dynamic_ticker as ticker
        from types import SimpleNamespace
        from fastapi import HTTPException
        user=SimpleNamespace(user_id="structural-owner",view="real")
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        with patch.dict(scan._states,{},clear=True), patch.dict(ticker._collectors,{},clear=True), \
             patch.object(scan,"_lock",__import__("asyncio").Lock()), \
             patch.object(scan,"datetime",Mock(now=Mock(return_value=now))), \
             patch.object(scan,"session_phase",return_value="continuous"), \
             patch.object(scan,"is_trading_day",return_value=True), \
             patch.object(scan,"special_session",return_value=None), \
             patch.object(scan.universe,"context",AsyncMock(return_value=("scope",{}, {},Mock(),1))), \
             patch.object(scan.universe,"load_config",return_value=default_config()), \
             patch.object(scan.universe,"load_classification",return_value=(None,None)), \
             patch.object(ticker,"prepare",AsyncMock(return_value={})), \
             patch.object(ticker,"snapshot",return_value={"rows":{},"feed_blocked":True}), \
             patch.object(scan.stepup_signals,"_account_matches",side_effect=[True,False]):
            with self.assertRaises(HTTPException) as failure:
                await scan.scan(user,"account",source="original",include_previews=False)
            self.assertEqual(failure.exception.detail,"ACCOUNT_CHANGED")


class OriginalOutcomeBoundary(unittest.TestCase):
    def test_original_outcome_mapping_does_not_use_current_geometry(self):
        from app.services.stepup_unified_paper import original_exit_reason
        # Enumerated control-flow states, not simulated prices or returns.
        for outcome,reason in (("PENDING",None),
                ("STOP_OBSERVED","ORIGINAL_STOP_OBSERVED"),
                ("TARGET_OBSERVED","ORIGINAL_TARGET_OBSERVED"),
                ("UNRESOLVED_GAP","ORIGINAL_UNRESOLVED_GAP")):
            records={("NSE:RELIANCE",1):{"outcome":outcome}}
            self.assertEqual(original_exit_reason(records,"NSE:RELIANCE",1),reason)
            self.assertEqual(original_exit_reason(records,"NSE:RELIANCE",2),"ORIGINAL_OUTCOME_UNAVAILABLE")
            self.assertEqual(original_exit_reason(records,"BSE:RELIANCE",1),"ORIGINAL_OUTCOME_UNAVAILABLE")

    def test_empty_original_book_has_no_recoverable_outcome(self):
        book=DynamicNextTickerBook("2026-12-11",{},{"candidates":{}})
        self.assertEqual(book.observed_outcomes(),{})


class PassiveRuntimeEvidence(unittest.TestCase):
    def test_account_mismatch_does_not_expose_worker_or_request_market_data(self):
        from app.services import stepup_dynamic_scan as scan
        from app.services.exchanges.kite import ticker_manager
        from types import SimpleNamespace
        user=SimpleNamespace(user_id="owner",view="real")
        acct=SimpleNamespace(id="other",last_login_at_ms=1)
        with patch.object(scan.stepup_signals,"_connection_reason",return_value=(acct,None)), \
             patch.object(scan.universe,"context",AsyncMock()) as context, \
             patch.object(scan,"paced_quote",AsyncMock()) as quote, \
             patch.object(ticker_manager,"status") as status:
            result=scan.runtime_status(user,"account")
        self.assertEqual(result["reason"],"ACCOUNT_CHANGED")
        self.assertFalse(result["account_ready"])
        self.assertFalse(result["worker_enrolled"])
        self.assertFalse(result["live_execution"])
        context.assert_not_called()
        quote.assert_not_called()
        status.assert_not_called()

    def test_current_worker_status_is_passive_and_excludes_account_identifiers(self):
        from app.services import stepup_dynamic_scan as scan
        from app.services import stepup_next_dynamic_ticker as ticker
        from app.services.exchanges.kite import ticker_manager
        from types import SimpleNamespace
        user=SimpleNamespace(user_id="owner",view="real")
        acct=SimpleNamespace(id="account",last_login_at_ms=1)
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        identity=("2026-12-11",1,"universe","revision",None)
        state={"identity":identity,"supervisor_last_cycle_at":now.isoformat()}
        catalog={"NSE:TEST":{"key":"NSE:TEST","quote_key":"NSE:TEST",
            "symbol":"TEST","kind":"stock","instrument_token":1}}
        collector={"identity":identity,"account":"account","stamp":1,
                   "book":DynamicNextTickerBook("2026-12-11",catalog,{"candidates":{"one":"NSE:TEST"}}),
                   "subscribed":True,"queue":deque()}
        with patch.dict(scan._states,{"scope":state},clear=True), \
             patch.dict(ticker._collectors,{"owner":collector},clear=True), \
             patch.object(scan,"datetime",Mock(now=Mock(return_value=now))), \
             patch.object(scan,"session_phase",return_value="continuous"), \
             patch.object(scan.universe,"config_key",return_value="scope"), \
             patch.object(scan.stepup_signals,"_connection_reason",return_value=(acct,None)), \
             patch.object(scan.stepup_signals,"_account_matches",return_value=True), \
             patch.object(ticker_manager,"status",return_value={"connected":True,"account_id":"account","subscribed":[1]}) as status, \
             patch.object(ticker,"drain") as drain, \
             patch.object(scan,"paced_quote",AsyncMock()) as quote:
            result=scan.runtime_status(user,"account")
            status.return_value={"connected":True,"account_id":"account","subscribed":[]}
            partial=scan.runtime_status(user,"account")
        self.assertTrue(result["worker_enrolled"])
        self.assertTrue(result["ticker_connected"])
        self.assertEqual(result["subscribed_tokens"],1)
        self.assertTrue(partial["ticker_transport_connected"])
        self.assertFalse(partial["ticker_connected"])
        self.assertEqual(partial["missing_subscription_tokens"],1)
        self.assertEqual(partial["reason"],"TICKER_SUBSCRIPTION_INCOMPLETE")
        self.assertEqual(result["supervisor_last_cycle_at"],now.isoformat())
        self.assertNotIn("account_id",result)
        self.assertNotIn("user_id",result)
        self.assertFalse(result["profitability_verified"])
        drain.assert_not_called()
        quote.assert_not_called()


class DailyCaptureRecovery(unittest.TestCase):
    def test_single_preopen_retry_preserves_original_attempt(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.run_stepup_unified_daily import allocate_attempt
        now=datetime(2026,12,11,9,10,tzinfo=IST)
        with TemporaryDirectory() as tmp:
            day=Path(tmp)/"2026-12-11"
            self.assertEqual(allocate_attempt(day,now),day)
            (day/"capture").mkdir()
            marker=day/"capture"/"manifest.json"
            marker.write_text("retained control metadata")
            (day/"capture"/"frames.jsonl").touch()
            self.assertEqual(allocate_attempt(day,now),day/"preopen-retry")
            self.assertEqual(marker.read_text(),"retained control metadata")
            with self.assertRaisesRegex(ValueError,"retry already allocated"):
                allocate_attempt(day,now)

    def test_attempt_with_observed_bytes_cannot_be_restarted(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.run_stepup_unified_daily import allocate_attempt
        now=datetime(2026,12,11,9,10,tzinfo=IST)
        with TemporaryDirectory() as tmp:
            day=Path(tmp)/"2026-12-11"
            allocate_attempt(day,now)
            (day/"capture").mkdir()
            # Non-market file sentinel only: not a price, quote or trade fixture.
            (day/"capture"/"frames.jsonl").write_bytes(b"nonempty")
            with self.assertRaisesRegex(ValueError,"existing observed frames"):
                allocate_attempt(day,now)
            self.assertFalse((day/"preopen-retry").exists())

    def test_late_attempt_refused_without_allocating_directory(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.run_stepup_unified_daily import allocate_attempt
        with TemporaryDirectory() as tmp:
            day=Path(tmp)/"2026-12-11"
            with self.assertRaisesRegex(ValueError,"pre-open"):
                allocate_attempt(day,datetime(2026,12,11,9,15,tzinfo=IST))
            self.assertFalse(day.exists())

    def test_snapshot_budget_includes_committed_wal_pages(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from contextlib import closing
        import sqlite3
        from scripts.run_stepup_unified_daily import snapshot_bytes
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"storage-only.sqlite"
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA wal_autocheckpoint=0")
                conn.execute("CREATE TABLE control (payload BLOB)")
                conn.execute("INSERT INTO control VALUES (zeroblob(131072))")
                conn.commit()
                self.assertGreater(snapshot_bytes(db),db.stat().st_size)


class ClassificationURLImport(unittest.IsolatedAsyncioTestCase):
    """Transport/schema controls only; no simulated prices or profitability evidence."""
    def test_url_is_restricted_to_public_raw_json_hosts(self):
        from app.services.strategy_universe_config import classification_url
        from fastapi import HTTPException
        good="https://raw.githubusercontent.com/owner/repo/main/classification.json"
        self.assertEqual(classification_url(good),good)
        for bad in ("http://raw.githubusercontent.com/a.json",
                    "https://127.0.0.1/a.json",
                    "https://169.254.169.254/a.json",
                    "https://raw.githubusercontent.com.evil.test/a.json",
                    "https://raw.githubusercontent.com@evil.test/a.json",
                    "https://raw.githubusercontent.com:443/a.json",
                    "https://raw.githubusercontent.com/a.json?token=secret",
                    "https://raw.githubusercontent.com/../a.json",
                    "https://raw.githubusercontent.com/a%2fb.json",
                    "https://github.com/owner/repo/blob/main/a.json"):
            with self.subTest(url=bad), self.assertRaises(HTTPException):
                classification_url(bad)

    async def test_download_is_bounded_and_does_not_follow_redirects(self):
        import httpx
        from fastapi import HTTPException
        from app.services import strategy_universe_config as config
        url="https://raw.githubusercontent.com/owner/repo/main/classification.json"
        real_client=httpx.AsyncClient
        for status,body,expected in ((200,b'{"rows":[]}',None),
                                     (302,b'',422),
                                     (200,b'not JSON',422),
                                     (200,b'x'*33,413)):
            def handler(request):
                self.assertEqual(str(request.url),url)
                self.assertNotIn("authorization",request.headers)
                self.assertNotIn("cookie",request.headers)
                return httpx.Response(status,headers={"Location":"http://127.0.0.1/"},
                                      stream=httpx.ByteStream(body))
            def client(**kwargs):
                self.assertFalse(kwargs["trust_env"])
                self.assertFalse(kwargs["follow_redirects"])
                return real_client(transport=httpx.MockTransport(handler),**kwargs)
            with patch.object(config.httpx,"AsyncClient",side_effect=client), patch.object(config,"MAX_CLASSIFICATION_BYTES",32):
                if expected is None:
                    self.assertEqual(await config.fetch_classification_url(url),{"rows":[]})
                else:
                    with self.assertRaises(HTTPException) as error:
                        await config.fetch_classification_url(url)
                    self.assertEqual(error.exception.status_code,expected)

    async def test_account_refusal_prevents_external_fetch_and_writes(self):
        from fastapi import HTTPException
        from app.services import strategy_universe_config as config
        with patch.object(config,"context",AsyncMock(side_effect=HTTPException(409,"ACCOUNT_CHANGED"))), \
             patch.object(config,"fetch_classification_url",AsyncMock()) as download, \
             patch.object(config.db,"set_config_strict") as save:
            with self.assertRaises(HTTPException):
                await config.preview_classification_url(Mock(),"account",
                    "https://raw.githubusercontent.com/owner/repo/main/a.json")
            download.assert_not_called()
            save.assert_not_called()


class QualificationAuditContract(unittest.TestCase):
    """Synthetic control-flow fixtures only; no broker or economic evidence."""
    def test_complete_ranked_list_and_all_gate_reasons(self):
        from app.services import stepup_next_qualification as q
        names=[f"PASS{i}" for i in range(8)]+["CORE","S1","S2","S3","S4","S5","S6","MISSING"]
        keys={n:"NSE:"+n for n in names}
        ids={n:"LISTING:"+keys[n] for n in names}
        refs={ids[n]:keys[n] for n in names}
        sector_refs=dict(refs)
        at="2026-12-11T10:00:00+05:30"
        signals={}
        own={}
        for n in names:
            key=keys[n]
            signals[key]={"symbol":key,"display_symbol":n,"data_eligible":True,"status":"WATCH",
                "direction":"BUY","watch_side":"CE","original_outcome":"PENDING","ltp":100,
                "entry":100,"stop":90,"target":140,"reward_risk":4.0,"momentum_r":1.0,
                "received_at":at,"transitions":1,"trigger_time":"09:59:55"}
            own[key]={"data_eligible":True,"trend_ready":True,"trend_direction":"BUY",
                "trend_return":0.02,"trend_acceleration":0.01}
        for n,reason in (("CORE","Awaiting observed ladder transition"),
                         ("S1","Awaiting persistent transition"),
                         ("S2","Directional momentum not confirmed"),
                         ("S3","Insufficient remaining underlying reward/risk")):
            signals[keys[n]].update(status="WAIT",watch_side=None,reason=reason)
        signals[keys["CORE"]]["transitions"]=0
        signals[keys["S3"]]["reward_risk"]=1.4
        own[keys["S4"]]["trend_direction"]="SELL"
        own[keys["S6"]]["trend_acceleration"]=0
        signals[keys["S6"]].update(reward_risk=10.0,target=200)
        signals.pop(keys["MISSING"])
        def context(rows, references, tracker, identity, *args, **kwargs):
            state="SIDEWAYS" if identity==ids["S6"] else "SELL" if identity==ids["S5"] and references is refs else "BUY"
            return {"state":state,"median_return":0.01}
        with patch.object(q,"context",side_effect=context):
            result=q.select_original(signals,own,{"candidates":refs,"references":refs},
                {"references":{"TEST":sector_refs},"coverage":1.0},{"coverage":1.0},trackers={},at=1)
        complete=result["qualified_all"]["unified"]
        self.assertEqual([x["rank"] for x in complete],list(range(1,9)))
        self.assertEqual([x["highlighted"] for x in complete],[True]*5+[False]*3)
        self.assertEqual([x["key"] for x in result["unified"]],[x["key"] for x in complete[:5]])
        self.assertEqual(len(result["sectoral"]),2)
        self.assertEqual(len(result["qualified_all"]["sectoral"]),8)
        audit={x["symbol"]:x for x in result["audit"]}
        self.assertEqual(len(audit),len(names))
        for i,n in enumerate(["CORE","S1","S2","S3","S4","S5","S6"]):
            self.assertEqual(audit[n]["unified"]["stage"],i)
            self.assertIsNone(audit[n]["unified_rank"])
        self.assertEqual(audit["S6"]["provisional_rank"],1)
        self.assertEqual(audit["S6"]["unified"]["state"],"NOT_QUALIFIED")
        self.assertEqual(audit["PASS0"]["unified"]["stage"],5)
        self.assertEqual(audit["PASS0"]["unified_rank"],1)
        self.assertIsNone(audit["CORE"]["direction"])
        self.assertEqual(audit[keys["MISSING"]]["unified"]["state"],"UNAVAILABLE")
        self.assertFalse(result["live_execution"])

    def test_audit_only_session_is_recorded_and_never_downgraded_by_missing_data(self):
        from app.services import stepup_next_observed_history as h
        from tempfile import TemporaryDirectory
        from pathlib import Path
        day="2026-12-11"
        at=day+"T10:00:00+05:30"
        row={"key":"NSE:TEST","symbol":"TEST","sector":"TEST",
            "direction":"BUY","reward_risk":2.0,"provisional_rank":3,
            "unified_rank":None,"sectoral_rank":None,
            "unified":{"stage":6,"state":"NOT_QUALIFIED","reason":"Relative strength not confirmed"},
            "sectoral":{"stage":5,"state":"NOT_QUALIFIED","reason":"Sector context conflict"}}
        def evidence(r):
            return h.audit_rows({"signal_source":"original","market_open":True,"live_execution":False,
                "session_date":day,"evaluated_at":at,"unified":{"audit":[r]}})
        with TemporaryDirectory() as d, patch.object(h,"state_path",return_value=Path(d)/"data"), patch.object(h,"MIN_FREE",0), patch.object(h,"_verify_card_path"):
            self.assertEqual(h.save("a"*24,day,[],audit=evidence(row)),"SAVED")
            saved=h.load("a"*24,day)
            self.assertEqual(saved["rows"],[])
            self.assertEqual(saved["audit"][0]["unified"]["stage"],6)
            self.assertEqual(saved["audit"][0]["unified"]["provisional_rank"],3)
            later={**row,"direction":None,"provisional_rank":None,
                "unified":{"stage":None,"state":"UNAVAILABLE","reason":"Feed unavailable"},
                "sectoral":{"stage":None,"state":"UNAVAILABLE","reason":"Feed unavailable"}}
            self.assertEqual(h.save("a"*24,day,[],audit=evidence(later)),"UNCHANGED")
            self.assertEqual(h.load("a"*24,day)["audit"][0]["unified"]["stage"],6)
            self.assertEqual(h.load("b"*24,day)["audit"],[])
            self.assertFalse(saved["live_execution"])


class ObservedHistoryFailureStatus(unittest.IsolatedAsyncioTestCase):
    """Control-path verification only; no simulated market data or P&L."""

    async def test_malformed_audit_reports_failure_and_does_not_write(self):
        from app.services import stepup_dynamic_scan as scan
        with patch.object(scan.observed_history,"observation_rows",return_value=[]), \
             patch.object(scan.observed_history,"audit_rows",side_effect=ValueError("invalid audit")), \
             patch.object(scan.observed_history,"save") as save:
            status=await scan._persist_observed_history("owner","account",1,{"session_date":"2026-12-11"})
        self.assertEqual(status,"HISTORY_WRITE_UNAVAILABLE")
        save.assert_not_called()

    async def test_no_evidence_preserves_prior_status_without_writing(self):
        from app.services import stepup_dynamic_scan as scan
        with patch.object(scan.observed_history,"observation_rows",return_value=[]), \
             patch.object(scan.observed_history,"audit_rows",return_value=[]), \
             patch.object(scan.observed_history,"save") as save:
            status=await scan._persist_observed_history("owner","account",1,{})
        self.assertIsNone(status)
        save.assert_not_called()

    async def test_observation_extraction_failure_reports_unavailable(self):
        from app.services import stepup_dynamic_scan as scan
        with patch.object(scan.observed_history,"observation_rows",side_effect=TypeError("invalid observation")), \
             patch.object(scan.observed_history,"audit_rows") as audit, \
             patch.object(scan.observed_history,"save") as save:
            status=await scan._persist_observed_history("owner","account",1,{})
        self.assertEqual(status,"HISTORY_WRITE_UNAVAILABLE")
        audit.assert_not_called()
        save.assert_not_called()


class UsableOptionDepthCoverage(unittest.TestCase):
    """Coverage counters are not market data or realized fills."""
    def test_requested_quotes_do_not_establish_usable_side_coverage(self):
        report={"coverage":{
            "candidate_observations":10,"fresh_candidate_observations":10,
            "paired_candidate_observations":10,"reference_observations":10,
            "ready_reference_observations":10,"sector_mapping_coverage":1.0,
            "identity_quarantined":0,"invalid_option_depth":2,
            "option_sides":{"CE":{"requested":10,"missing":3,"invalid_depth":0},
                            "PE":{"requested":10,"missing":8,"invalid_depth":2}}}}
        issues=issues_for_coverage(report)
        self.assertIn("CE_OPTION_VALID_DEPTH_COVERAGE_LOW",issues)
        self.assertIn("PE_OPTION_VALID_DEPTH_ABSENT",issues)
        self.assertIn("INVALID_OR_STALE_OPTION_DEPTH",issues)
        report["coverage"]["invalid_option_depth"]=0
        report["coverage"]["option_sides"]={
            side:{"requested":10,"missing":2,"invalid_depth":0}
            for side in ("CE","PE")}
        self.assertEqual(issues_for_coverage(report),[])

class ContractIdentityRevalidation(unittest.TestCase):
    """Listing metadata fixtures only, not quotes, fills, or market evidence."""

    def test_selection_spot_does_not_change_contract_identity(self):
        from app.services.stepup_unified_options import same_contract
        listed={"key":"NFO:METADATA","exchange":"NFO","side":"CE",
                "expiry":"2026-12-31","strike":100,"lot_size":1,"instrument_token":1}
        self.assertTrue(same_contract(listed,dict(listed)))
        self.assertTrue(same_contract(listed,{**listed,"selection_spot":101}))
        for field,value in (("key","NFO:OTHER"),("exchange","BFO"),("side","PE"),
                            ("expiry","2027-01-28"),("strike",105),
                            ("lot_size",2),("instrument_token",2)):
            with self.subTest(field=field):
                self.assertFalse(same_contract(listed,{**listed,field:value}))
        self.assertFalse(same_contract(listed,None))
        self.assertFalse(same_contract(listed,{}))
        self.assertFalse(same_contract({},{}))


class CaptureSafetyBoundary(unittest.IsolatedAsyncioTestCase):
    """Authorization and storage control checks, not a market-data test."""

    async def test_direct_capture_requires_explicit_disabled_live_flag(self):
        from types import SimpleNamespace
        import os
        from scripts import run_stepup_unified_research as research
        for value in ("1",""):
            with self.subTest(value=value), patch.dict(os.environ,{"STERLING_LIVE_EXECUTION":value}):
                with self.assertRaisesRegex(ValueError,"STERLING_LIVE_EXECUTION=0 required"):
                    await research.capture(SimpleNamespace(authorized=True))

    async def test_direct_capture_rejects_nonpositive_reserve(self):
        from types import SimpleNamespace
        import os
        from scripts import run_stepup_unified_research as research
        with patch.dict(os.environ,{"STERLING_LIVE_EXECUTION":"0"}):
            with self.assertRaisesRegex(ValueError,"positive capture storage reserve"):
                await research.capture(SimpleNamespace(authorized=True,minimum_free_bytes=0))

    async def test_capture_mount_failure_precedes_database_initialization(self):
        from types import SimpleNamespace
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import os
        from scripts import run_stepup_unified_research as research
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/"isolated.sqlite3"
            db.touch()
            env={"STERLING_LIVE_EXECUTION":"0","STERLING_STATE_ROOT":str(root),"STERLING_DB_PATH":str(db)}
            with patch.dict(os.environ,env), patch.object(research,"require_capture_card",side_effect=ValueError("Sterling card unavailable")), \
                 patch.object(research,"source_commit") as source:
                with self.assertRaisesRegex(ValueError,"Sterling card unavailable"):
                    await research.capture(SimpleNamespace(authorized=True,minimum_free_bytes=1))
                source.assert_not_called()


class ExitDepthConsistency(unittest.TestCase):
    """Malformed-depth control fixtures only; no actual prices or P&L evidence."""

    def test_crossed_book_cannot_support_paper_exit(self):
        from app.services.stepup_unified_paper import bid_observation
        receipt=datetime(2026,12,11,10,0,1,tzinfo=IST)
        stamp=datetime(2026,12,11,10,0,0,tzinfo=IST)
        contract={"instrument_token":1,"lot_size":1}
        quote={"instrument_token":1,"exchange_timestamp":stamp.isoformat(),
               "depth":{"buy":[{"price":2,"quantity":1}],"sell":[{"price":1,"quantity":1}]}}
        self.assertIsNone(bid_observation(contract,quote,receipt,-1))
        for asks in ([],[{"price":0,"quantity":0}],[{"price":2,"quantity":1}]):
            with self.subTest(asks=asks):
                quote["depth"]["sell"]=asks
                self.assertEqual(bid_observation(contract,quote,receipt,-1),(2,int(stamp.timestamp()*1000)))

    def test_repeated_quote_cannot_support_later_exit(self):
        from app.services.stepup_unified_paper import bid_observation
        receipt=datetime(2026,12,11,10,0,1,tzinfo=IST)
        stamp=datetime(2026,12,11,10,0,0,tzinfo=IST)
        contract={"instrument_token":1,"lot_size":1}
        quote={"instrument_token":1,"exchange_timestamp":stamp.isoformat(),
               "depth":{"buy":[{"price":1,"quantity":1}]}}
        self.assertIsNone(bid_observation(contract,quote,receipt,int(stamp.timestamp()*1000)))


class RequiredContractAggregation(unittest.TestCase):
    """Listing metadata/control checks only; no fabricated market observations."""

    def test_duplicate_listing_requires_full_identity_not_selection_spot(self):
        from app.services.stepup_unified_options import add_required_contract
        listed={"key":"NFO:METADATA","exchange":"NFO","side":"CE",
                "expiry":"2026-12-31","strike":100,"lot_size":1,"instrument_token":1}
        required={}
        add_required_contract(required,listed)
        add_required_contract(required,{**listed,"selection_spot":101})
        self.assertEqual(len(required),1)
        for field,value in (("exchange","BFO"),("side","PE"),
                            ("expiry","2027-01-28"),("strike",105),
                            ("lot_size",2),("instrument_token",2)):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError,"contract key identity conflict|invalid required option contract identity"):
                    add_required_contract(required,{**listed,field:value})
                self.assertEqual(required[listed["key"]]["lot_size"],1)

    def test_paper_lane_does_not_mask_conflicting_held_and_pending_contracts(self):
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import PaperLane
        listed={"key":"NFO:METADATA","exchange":"NFO","side":"CE",
                "expiry":"2026-12-31","strike":100,"lot_size":1,"instrument_token":1}
        lane=PaperLane.__new__(PaperLane)
        lane.pending={"pending":SimpleNamespace(contract=listed)}
        lane.positions={"held":SimpleNamespace(intent=SimpleNamespace(contract={**listed,"selection_spot":101}))}
        self.assertEqual(len(lane.required_contracts()),1)
        lane.positions["held"].intent.contract={**listed,"lot_size":2}
        with self.assertRaisesRegex(ValueError,"contract key identity conflict"):
            lane.required_contracts()


class ScheduledCardPreflight(unittest.TestCase):
    """Filesystem control tests only; not broker or strategy evidence."""
    def test_missing_storage_marker_is_not_an_optional_fallback(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import run_stepup_unified_daily as daily
        with TemporaryDirectory() as tmp, patch.object(daily.Path,"home",return_value=Path(tmp)), \
             patch.object(daily,"_verify_card_path") as guard:
            with self.assertRaisesRegex(ValueError,"card configuration required"):
                daily.require_card_path(Path(tmp)/"output")
            guard.assert_not_called()

    def test_present_marker_delegates_mount_and_path_validation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import run_stepup_unified_daily as daily
        with TemporaryDirectory() as tmp, patch.object(daily.Path,"home",return_value=Path(tmp)), \
             patch.object(daily,"_verify_card_path",side_effect=ValueError("Sterling card unavailable")) as guard:
            marker=Path(tmp)/".config/sterling/storage-card.json"
            marker.parent.mkdir(parents=True)
            marker.touch()
            path=Path(tmp)/"output"
            with self.assertRaisesRegex(ValueError,"card unavailable"):
                daily.require_card_path(path)
            guard.assert_called_once_with(path)


class TickerRejectionContinuity(unittest.TestCase):
    """Control-path checks without simulated market prices or outcomes."""
    def test_invalid_listing_does_not_invalidate_peer_or_unseeded_book(self):
        from types import SimpleNamespace
        a=Mock(symbols={"A":SimpleNamespace(price=None)},invalid={})
        b=Mock(symbols={"B":SimpleNamespace(price=None)},invalid={})
        u=Mock(symbols={},invalid={})
        book=DynamicNextTickerBook.__new__(DynamicNextTickerBook)
        book.token_to_key={1:"a",2:"b",3:"u"}
        book.books={"a":("A",a),"b":("B",b),"u":("U",u)}
        book.invalidate_listing(1,"uncertain",100)
        book.invalidate_listing(1,"repeat",101)
        book.invalidate_listing(3,"unseeded",102)
        self.assertEqual(a.invalid,{"A":"uncertain"})
        self.assertEqual(b.invalid,{})
        self.assertEqual(u.invalid,{})
        a._settle_signals.assert_called_once_with("A",None,100,gap=True)
        b._settle_signals.assert_not_called()
        u._settle_signals.assert_not_called()

    def test_scanner_rejection_invalidates_affected_token(self):
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        received=int(now.timestamp()*1000)
        book=Mock(day="2026-12-11",overflow=False,token_to_key={1:"a"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque([(1,{},None,received)]),
               "ever_connected":True,"disconnect_pending":False}
        with patch("app.services.exchanges.kite.ticker_manager.status",
                   return_value={"connected":True,"account_id":"account","subscribed":[1]}):
            drain("owner",state,now)
        book.invalidate_listing.assert_called_once_with(
            1,"Invalid ticker observation; observed ladder path uncertain",received)

    def test_research_rejection_invalidates_affected_token(self):
        from app.services.stepup_unified_session import UnifiedPaperSession
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        received=int(now.timestamp()*1000)
        session=UnifiedPaperSession.__new__(UnifiedPaperSession)
        session.original=Mock(day="2026-12-11",token_to_key={1:"a"})
        session.last_ticker_receipt=-1
        session.last_ticker_boundary=-1
        session.ticker_observations=0
        session.ticker_rejected=0
        session._consume_ticks([{"token":1,"received_ms":received,
                                 "tick":{},"opening":None}],now,True)
        self.assertEqual(session.ticker_rejected,1)
        session.original.invalidate_listing.assert_called_once_with(
            1,"Invalid ticker observation; observed ladder path uncertain",received)

    def test_malformed_price_and_future_clock_rejected_before_observe(self):
        from app.services.stepup_next_dynamic_ticker import observe_record
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        epoch=int(now.timestamp())
        received=epoch*1000
        book=Mock(day="2026-12-11")
        for price in (None, True, "100", 0, -1, float("nan"), float("inf")):
            with self.subTest(price=price):
                with self.assertRaisesRegex(ValueError,"Invalid ticker price"):
                    observe_record(book,1,{"last_trade_time":epoch,"last_price":price},
                                   None,received)
        with self.assertRaisesRegex(ValueError,"future source clock"):
            observe_record(book,1,{"last_trade_time":epoch+1,"last_price":100},
                           None,received)
        book.observe.assert_not_called()

    def test_scanner_malformed_price_invalidates_listing(self):
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        epoch=int(now.timestamp())
        received=epoch*1000
        book=Mock(day="2026-12-11",overflow=False,token_to_key={1:"a"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque([(1,{"last_trade_time":epoch,"last_price":None},None,received)]),
               "ever_connected":True,"disconnect_pending":False}
        with patch("app.services.exchanges.kite.ticker_manager.status",
                   return_value={"connected":True,"account_id":"account","subscribed":[1]}):
            drain("owner",state,now)
        book.observe.assert_not_called()
        book.invalidate_listing.assert_called_once_with(
            1,"Invalid ticker observation; observed ladder path uncertain",received)

    def test_partial_subscription_blocks_and_discards_missing_listing_queue(self):
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        received=int(now.timestamp()*1000)
        book=Mock(day="2026-12-11",overflow=False,token_to_key={1:"a",2:"b"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque([(2,{},None,received),(2,{},None,received+1)]),
               "ever_connected":True,"disconnect_pending":False}
        with patch("app.services.exchanges.kite.ticker_manager.status",
                   return_value={"connected":True,"account_id":"account","subscribed":[1]}):
            self.assertTrue(drain("owner",state,now))
        self.assertFalse(state["subscribed"])
        self.assertFalse(state["queue"])
        book.invalidate_listing.assert_called_once_with(
            2,"Ticker subscription missing; observed ladder path interrupted",received)
        book.invalidate_seeded.assert_not_called()
        book.observe.assert_not_called()

    def test_overflow_marks_seeded_paths_interrupted(self):
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        book=Mock(day="2026-12-11",overflow=True,token_to_key={1:"a"})
        state={"account":"account","book":book,"subscribed":True,
               "queue":deque(),"ever_connected":True,"disconnect_pending":False}
        with patch("app.services.exchanges.kite.ticker_manager.status",
                   return_value={"connected":True,"account_id":"account","subscribed":[1]}):
            self.assertTrue(drain("owner",state,now))
        book.invalidate_seeded.assert_called_once_with(
            "Ticker queue overflow; observed ladder path interrupted",int(now.timestamp()*1000))


class SubscriptionReconfiguration(unittest.IsolatedAsyncioTestCase):
    async def test_retained_listing_missing_subscription_is_invalidated_before_resubscribe(self):
        from app.services.stepup_next_dynamic_ticker import prepare
        from app.services.exchanges.kite import ticker_manager
        day="2026-12-11"
        item={"key":"NSE:TEST","quote_key":"NSE:TEST","symbol":"TEST",
              "kind":"stock","instrument_token":1}
        catalog={"NSE:TEST":item}
        plan={"candidates":{"one":"NSE:TEST"}}
        old=DynamicNextTickerBook(day,catalog,plan)
        original=old.books["NSE:TEST"]
        prior={"identity":("old",),"account":"account","stamp":1,
               "book":old,"queue":deque([(1,{},None,1)]),
               "subscribed":True,"ever_connected":True,"disconnect_pending":False}
        with patch.dict(_collectors,{"owner":prior},clear=True), \
             patch.object(ticker_manager,"status",return_value={"account_id":"account","connected":True,"subscribed":[]}), \
             patch.object(ticker_manager,"subscribe",AsyncMock(return_value={"ok":True})) as subscribe, \
             patch.object(DynamicNextTickerBook,"invalidate_listing") as invalidate:
            state=await prepare("owner","account",1,day,catalog,plan,("new",),subscribe=True)
        self.assertIs(state["book"].books["NSE:TEST"][1],original[1])
        self.assertFalse(state["queue"])
        self.assertEqual(invalidate.call_count,1)
        self.assertEqual(invalidate.call_args.args[0],1)
        subscribe.assert_awaited_once()


class OptionDepthAttribution(unittest.TestCase):
    """Metadata and negative-path controls; no synthetic market series."""
    def test_same_token_cannot_identify_different_option_keys(self):
        from app.services.stepup_unified_options import add_required_contract
        a={"key":"NFO:METADATA_A","exchange":"NFO","side":"CE",
           "expiry":"2026-12-31","strike":100,"lot_size":1,"instrument_token":1}
        b={**a,"key":"NFO:METADATA_B","side":"PE"}
        required={}
        add_required_contract(required,a)
        with self.assertRaisesRegex(ValueError,"multiple contract keys"):
            add_required_contract(required,b)
        self.assertEqual(required,{a["key"]:a})

    def test_quote_token_and_contract_lot_have_exact_integer_types(self):
        from app.services.stepup_unified_options import quote_matches_contract,preview
        from app.services.stepup_unified_paper import bid_observation
        contract={"instrument_token":1,"lot_size":1}
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        self.assertTrue(quote_matches_contract(contract,{"instrument_token":1}))
        for invalid in (True,1.0,"1",0,None):
            with self.subTest(token=invalid):
                quote={"instrument_token":invalid}
                self.assertFalse(quote_matches_contract(contract,quote))
                self.assertEqual(preview(contract,quote,now)["status"],"WAIT")
                self.assertIsNone(bid_observation(contract,quote,now,-1))
        for invalid in (True,1.0,0,-1,None):
            self.assertFalse(quote_matches_contract({**contract,"lot_size":invalid},
                                                    {"instrument_token":1}))


class PaperEntryDepthRetry(unittest.TestCase):
    """Lifecycle controls only; no profitability or market-data claims."""
    def _run_frames(self, invalidate=False, gap=False, contract_change=False):
        from datetime import timedelta
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.services.stepup_unified_paper import PaperLane

        limits=SimpleNamespace(capital=10000,max_session_loss_fraction=.1)
        lane=PaperLane("stock",limits,slippage_bps=0,
                       premium_risk_fraction=.2,max_spread_fraction=.1)
        base=datetime(2026,12,11,10,0,tzinfo=IST)
        key="NSE:TEST"
        ident=("TEST",1)
        contract={"key":"NFO:TEST","exchange":"NFO","side":"CE",
                  "expiry":"2026-12-31","strike":100,"lot_size":1,
                  "instrument_token":1}
        row={"symbol":key,"economic_id":ident[0],"transitions":1,
             "direction":"BUY","sector":None,
             "decisions":{"stock":{"qualified":True}}}
        def frame(offset,quote_offset,qualified=True):
            receipt=base+timedelta(seconds=offset)
            quote={"quote_time":(base+timedelta(seconds=quote_offset)).isoformat(),
                   "one_lot_cash_inr":100}
            evaluation={"raw_watches":[row] if qualified else [],
                        "lanes":{"stock":[row] if qualified else []}}
            lane.step({},evaluation,{key:contract},{contract["key"]:quote},
                      receipt-timedelta(milliseconds=500),
                      receipt-timedelta(milliseconds=250),receipt)
        with patch.object(lane,"entry_preview",side_effect=lambda c,q,r:q), \
             patch("app.services.stepup_unified_paper.admission",return_value=None):
            frame(1,0)
            self.assertIn(ident,lane.used)
            self.assertEqual(len(lane.pending),1)
            frame(2,0,qualified=not invalidate)
            self.assertFalse(lane.pending)
            self.assertEqual(ident in lane.used,invalidate)
            if contract_change:
                contract["instrument_token"]=2
            frame(3,1,qualified=not gap) # Exchange timestamp precedes cancellation.
            self.assertFalse(lane.pending)
            if contract_change:
                contract["instrument_token"]=1
            frame(4,3)
            blocked=invalidate or gap or contract_change
            self.assertEqual(len(lane.pending),0 if blocked else 1)
            if not blocked:
                frame(5,3)
                self.assertFalse(lane.pending)
                self.assertIn(ident,lane.used)
                frame(6,5)
                self.assertFalse(lane.pending)
        self.assertFalse(lane.positions)
        return lane

    def test_only_one_retry_requires_newer_depth(self):
        lane=self._run_frames()
        self.assertEqual(sum(e["kind"]=="ENTRY_INTENT" for e in lane.events),2)
        self.assertEqual(sum(e["kind"]=="ENTRY_CANCELLED" for e in lane.events),2)

    def test_invalidated_signal_cannot_retry(self):
        lane=self._run_frames(invalidate=True)
        self.assertEqual(sum(e["kind"]=="ENTRY_INTENT" for e in lane.events),1)


class PaperExitPriority(unittest.TestCase):
    """Risk ordering controls; mocked quotes do not establish strategy returns."""
    def test_stop_blocks_pending_fill_and_next_frame_liquidation_blocks_new_intent(self):
        from datetime import timedelta
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection
        from app.services.stepup_dynamic_book import ms
        from app.services.stepup_unified_paper import PaperLane, Intent, Position
        from app.services.stepup_unified_portfolio import Commitment

        lane=PaperLane("stock",SimpleNamespace(capital=10000,max_session_loss_fraction=.1),
                       slippage_bps=0,premium_risk_fraction=.2,max_spread_fraction=.1)
        base=datetime(2026,12,11,10,0,tzinfo=IST)
        held={"key":"NFO:HELD","exchange":"NFO","side":"CE","expiry":"2026-12-31",
              "strike":100,"lot_size":1,"instrument_token":1}
        new={**held,"key":"NFO:NEW","instrument_token":2}
        h=Commitment("HELD",None,"CE",100)
        n=Commitment("NEW",None,"CE",100)
        old=Intent("NSE:HELD",("HELD",1),held,h,ms(base)-1000)
        entry=Intent("NSE:NEW",("NEW",1),new,n,ms(base))
        pos=Position(old,h,100,0,ms(base),UnderlyingProtection.start("BUY",100,95,110),
                     LongPremiumProtection.start(100,1,risk_fraction=.2),ms(base))
        lane.positions["HELD"]=pos
        lane.pending["NEW"]=entry
        lane.used.add(entry.ident)
        row={"symbol":"NSE:NEW","economic_id":"NEW","transitions":1,"direction":"BUY",
             "sector":None,"decisions":{"stock":{"qualified":True}}}
        rows={"NSE:HELD":{"ltp":94,"data_eligible":True},
              "NSE:NEW":{"ltp":100,"stop":95,"target":110}}
        def frame(seconds,transition):
            receipt=base+timedelta(seconds=seconds)
            watch={**row,"transitions":transition}
            evaluation={"raw_watches":[watch],"lanes":{"stock":[watch]}}
            lane.step(rows,evaluation,{"NSE:NEW":new},{},
                      receipt-timedelta(milliseconds=500),
                      receipt-timedelta(milliseconds=250),receipt)
        with patch("app.services.stepup_unified_paper.fees",return_value=0), \
             patch("app.services.stepup_unified_paper.bid_observation",
                   side_effect=lambda c,q,r,a:(90,ms(r)-100) if ms(r)-100>a else None), \
             patch.object(lane,"entry_preview",side_effect=lambda c,q,r:
                          {"quote_time":(r-timedelta(milliseconds=100)).isoformat(),
                           "one_lot_cash_inr":100,"ask":100}), \
             patch("app.services.stepup_unified_paper.admission",return_value=None):
            frame(1,1)
            self.assertEqual(pos.exit_reason,"underlying_stop")
            self.assertEqual(set(lane.positions),{"HELD"})
            self.assertFalse(lane.pending)
            self.assertTrue(any(e["kind"]=="ENTRY_CANCELLED" and e["reason"]=="EXIT_PRIORITY"
                                for e in lane.events))
            frame(2,2)
            self.assertFalse(lane.positions)
            self.assertFalse(lane.pending)
            self.assertEqual(len(lane.trades),1)
            frame(3,2)
            self.assertEqual(set(lane.pending),{"NEW"})


class PaperProjectedSessionLoss(unittest.TestCase):
    """Risk-boundary controls, not market-data or P&L evidence."""
    def test_immediate_friction_cannot_breach_session_loss_limit(self):
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import entry_session_loss_reason
        limits=SimpleNamespace(capital=10000,max_session_loss_fraction=.1)
        for equity,friction,expected in (
            (-950,49,None),(-950,50,"PROJECTED_SESSION_LOSS_LIMIT"),
            (-950,51,"PROJECTED_SESSION_LOSS_LIMIT"),
            (-950,None,"ENTRY_LIQUIDATION_EVIDENCE_UNAVAILABLE"),
            (-950,-1,"ENTRY_LIQUIDATION_EVIDENCE_UNAVAILABLE"),
            (-950,float("nan"),"ENTRY_LIQUIDATION_EVIDENCE_UNAVAILABLE")):
            with self.subTest(equity=equity,friction=friction):
                self.assertEqual(entry_session_loss_reason(limits,equity,
                    {"round_trip_friction_inr":friction}),expected)
        # Two individually affordable fills need not be jointly affordable.
        equity=-940
        self.assertIsNone(entry_session_loss_reason(limits,equity,{"round_trip_friction_inr":40}))
        equity-=40
        self.assertEqual(entry_session_loss_reason(limits,equity,{"round_trip_friction_inr":40}),
                         "PROJECTED_SESSION_LOSS_LIMIT")


class UnifiedReportReconciliation(unittest.TestCase):
    """Synthetic accounting fixtures only; no profitability evidence."""
    def test_inconsistent_metrics_and_missing_warnings_are_rejected(self):
        from app.services.stepup_unified_history import validate_policy_reconciliation
        row={"closed_trades":2,"net_closed_pnl":40,"modeled_charges":10,
             "net_expectancy":20,"win_rate":.5,"profit_factor":2,
             "mark_frames":4,"missing_mark_frames":0,"unresolved_positions":0,
             "complete_net_pnl":40,"observed_mark_drawdown":10,
             "complete_mark_drawdown":10}
        validate_policy_reconciliation(row,4,[])
        for changes in (
            {"net_expectancy":21},{"mark_frames":3},{"modeled_charges":-1},
            {"complete_net_pnl":41},{"complete_mark_drawdown":11},
            {"win_rate":None},{"unresolved_positions":1,"complete_net_pnl":None},
            {"mark_frames":3,"missing_mark_frames":1,"complete_mark_drawdown":None}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                validate_policy_reconciliation({**row,**changes},4,[])
        validate_policy_reconciliation({**row,"unresolved_positions":1,
            "complete_net_pnl":None,"mark_frames":3,"missing_mark_frames":1,
            "complete_mark_drawdown":None},4,
            ["UNRESOLVED_PAPER_POSITIONS","MISSING_LIQUIDATION_MARKS"])

    def test_zero_closed_trades_do_not_establish_expectancy(self):
        from app.services.stepup_unified_history import validate_policy_reconciliation
        row={"closed_trades":0,"net_closed_pnl":0,"modeled_charges":0,
             "net_expectancy":None,"win_rate":None,"profit_factor":None,
             "mark_frames":4,"missing_mark_frames":0,"unresolved_positions":0,
             "complete_net_pnl":0,"observed_mark_drawdown":0,
             "complete_mark_drawdown":0}
        validate_policy_reconciliation(row,4,[])
        for field,value in (("net_expectancy",0),("win_rate",0),("net_closed_pnl",1)):
            with self.subTest(field=field),self.assertRaises(ValueError):
                validate_policy_reconciliation({**row,field:value},4,[])


class UnifiedRankRevalidation(unittest.TestCase):
    """Rank boundary checks without fabricated market performance."""
    def test_only_continuously_ranked_entries_survive(self):
        from app.services.stepup_unified_session import revalidate_unified_rank
        prior={"A","B","C","D","E"}
        latest={"B","C","D","E","F"}
        decision={"qualified":True,"reason":"MARKET_SECTOR_ALIGNMENT"}
        for key in ("A","F","G"):
            self.assertEqual(revalidate_unified_rank(decision,key,prior & latest),
                             {"qualified":False,"reason":"UNIFIED_RANK_CHANGED"})
        for key in ("B","C","D","E"):
            self.assertEqual(revalidate_unified_rank(decision,key,prior & latest),decision)
        blocked={"qualified":False,"reason":"OWN_CONTEXT_UNCONFIRMED"}
        self.assertEqual(revalidate_unified_rank(blocked,"B",prior & latest),blocked)


class PaperEntryChallenger(unittest.TestCase):
    """Synthetic unit controls, not market performance or fill evidence."""
    def setUp(self):
        from app.services.stepup_unified_paper import validate_entry_controls
        self.controls=validate_entry_controls({"max_intent_age_ms":5000,
            "min_bid_return":.01,"max_ask_return":.05,"min_remaining_rr":1.5})

    def test_baseline_unchanged_and_invalid_settings_rejected(self):
        from app.services.stepup_unified_paper import validate_entry_controls,entry_geometry_reason,entry_confirmation_reason
        self.assertIsNone(validate_entry_controls(None))
        self.assertIsNone(entry_geometry_reason({},None,None))
        self.assertIsNone(entry_confirmation_reason(None,None,0,None))
        for key,value in (("max_intent_age_ms",True),("min_bid_return",float("nan")),
                          ("max_ask_return",-1),("min_remaining_rr",0)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate_entry_controls({**self.controls,key:value})

    def test_geometry_rejects_exhaustion_symmetrically(self):
        from app.services.stepup_unified_paper import entry_geometry_reason
        for side,stop,target,late in (("BUY",90,130,125),("SELL",110,70,75)):
            row={"ltp":100,"stop":stop,"target":target}
            self.assertIsNone(entry_geometry_reason(row,side,self.controls))
            self.assertEqual(entry_geometry_reason({**row,"ltp":late},side,self.controls),"ENTRY_EXHAUSTED")
        self.assertEqual(entry_geometry_reason({},"BUY",self.controls),"ENTRY_GEOMETRY_UNAVAILABLE")

    def test_momentum_and_price_extension_and_age(self):
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import entry_confirmation_reason
        intent=SimpleNamespace(decided=1000,reference_bid=100,reference_ask=102)
        for quote,at,expected in (({"bid":102,"ask":104},2000,None),
                                  ({"bid":99,"ask":104},2000,"PREMIUM_MOMENTUM_UNCONFIRMED"),
                                  ({"bid":108,"ask":110},2000,"PREMIUM_ENTRY_EXHAUSTED"),
                                  ({"bid":102,"ask":104},6001,"ENTRY_INTENT_EXPIRED"),
                                  ({"ask":104},2000,"PREMIUM_MOMENTUM_UNAVAILABLE")):
            with self.subTest(expected=expected):
                self.assertEqual(entry_confirmation_reason(intent,quote,at,self.controls),expected)

    def test_inclusive_premium_thresholds_are_not_rejected_by_roundoff(self):
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import entry_confirmation_reason
        intent=SimpleNamespace(decided=1000,reference_bid=100,reference_ask=100)
        self.assertIsNone(entry_confirmation_reason(intent,{"bid":101,"ask":105},2000,self.controls))
        self.assertIsNone(entry_confirmation_reason(intent,{"bid":115,"ask":120},2000,
            {**self.controls,"min_bid_return":.15,"max_ask_return":.25}))
        self.assertEqual(entry_confirmation_reason(intent,{"bid":100.95,"ask":105},2000,self.controls),
                         "PREMIUM_MOMENTUM_UNCONFIRMED")
        self.assertEqual(entry_confirmation_reason(intent,{"bid":101,"ask":105.05},2000,self.controls),
                         "PREMIUM_ENTRY_EXHAUSTED")

    def test_retry_cannot_bridge_a_qualification_gap(self):
        lane=PaperEntryDepthRetry()._run_frames(gap=True)
        self.assertEqual(sum(e["kind"]=="ENTRY_INTENT" for e in lane.events),1)
        self.assertTrue(any(e["kind"]=="ENTRY_RETRY_INVALIDATED" for e in lane.events))

    def test_retry_cannot_bridge_a_contract_change(self):
        lane=PaperEntryDepthRetry()._run_frames(contract_change=True)
        self.assertEqual(sum(e["kind"]=="ENTRY_INTENT" for e in lane.events),1)
        self.assertTrue(any(e["kind"]=="ENTRY_RETRY_INVALIDATED" for e in lane.events))


class PremiumVolatilityTrailing(unittest.TestCase):
    """Synthetic liquidation observations for state-machine tests only."""
    def setUp(self):
        self.settings={"activation_r":1.5,"min_distance_r":.5,"max_distance_r":1.0,
                       "volatility_multiplier":2.0,"window":2}

    def guard(self):
        from app.services.stepup_adaptive import LongPremiumProtection
        return LongPremiumProtection.start(100,1,risk_fraction=.2,trailing_controls=self.settings)

    def test_initial_stop_remains_active_before_warmup(self):
        g=self.guard()
        self.assertIsNone(g.observe(40))
        self.assertEqual(g.stage,"INITIAL")
        self.assertEqual(g.stop_net_inr,-20)
        self.assertEqual(g.observe(-21),"option_net_initial_stop")

    def test_volatility_window_and_monotone_stop(self):
        g=self.guard()
        for net in (20,28,34):
            self.assertIsNone(g.observe(net))
        self.assertEqual(g.stage,"TRAILING")
        self.assertEqual(g.stop_net_inr,20)
        self.assertIsNone(g.observe(50))
        prior=g.stop_net_inr
        self.assertIsNone(g.observe(49))
        self.assertGreaterEqual(g.stop_net_inr,prior)
        self.assertEqual(g.observe(g.stop_net_inr),"option_net_trailing_stop")

    def test_default_fixed_risk_baseline_unchanged(self):
        from app.services.stepup_adaptive import LongPremiumProtection
        g=LongPremiumProtection.start(100,1,risk_fraction=.2)
        self.assertIsNone(g.observe(20))
        self.assertEqual(g.stop_net_inr,10)
        self.assertEqual(g.observe(10),"option_net_trailing_stop")

    def test_invalid_settings_refused_before_session(self):
        from app.services.stepup_unified_paper import PaperLane
        for key,value in (("window",True),("min_distance_r",2),
                          ("max_distance_r",2),("volatility_multiplier",float("nan"))):
            with self.subTest(key=key),self.assertRaises(ValueError):
                PaperLane("stock",None,slippage_bps=0,premium_risk_fraction=.2,
                          max_spread_fraction=.1,trailing_controls={**self.settings,key:value})

    def test_expired_pre_warmup_peak_does_not_activate_trailing(self):
        g=self.guard()
        for net in (100,5,10):
            self.assertIsNone(g.observe(net))
        self.assertEqual(g.stage,"INITIAL")
        self.assertEqual(g.stop_net_inr,-20)
        self.assertIsNone(g.observe(35))
        self.assertEqual(g.stage,"TRAILING")
        self.assertLessEqual(g.stop_net_inr,35)


class PreRequestExitTiming(unittest.TestCase):
    """Causal paper control tests only; no actual fill or return evidence."""
    def test_preobserved_target_can_liquidate_on_first_later_request(self):
        from datetime import timedelta
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import PaperLane,Intent,Position
        from app.services.stepup_unified_portfolio import Commitment
        from app.services.stepup_dynamic_book import ms
        base=datetime(2026,12,11,10,0,tzinfo=IST)
        lane=PaperLane("stock",SimpleNamespace(capital=10000,max_session_loss_fraction=.1),
            slippage_bps=0,premium_risk_fraction=.2,max_spread_fraction=.1)
        c={"key":"NFO:TEST","exchange":"NFO","side":"CE","expiry":"2026-12-31",
           "strike":100,"lot_size":1,"instrument_token":1}
        commitment=Commitment("TEST",None,"CE",100)
        intent=Intent("NSE:TEST",("TEST",1),c,commitment,ms(base)-2000)
        p=Position(intent,commitment,100,0,ms(base)-1000,Mock(),Mock(),ms(base)-1000)
        lane.positions["TEST"]=p
        lane.last_at=ms(base)-500
        lane.day=base.date()
        outcomes={("NSE:TEST",1):{"outcome":"TARGET_OBSERVED"}}
        lane.prepare_exits({},base,original_outcomes=outcomes)
        self.assertEqual(p.exit_reason,"ORIGINAL_TARGET_OBSERVED")
        self.assertEqual(p.exit_at,ms(base))
        self.assertEqual(lane.required_contracts(),{c["key"]:c})
        receipt=base+timedelta(seconds=2)
        with patch("app.services.stepup_unified_paper.fees",return_value=0), \
             patch("app.services.stepup_unified_paper.bid_observation",
                   side_effect=lambda c,q,r,a:(101,ms(r)-100) if ms(r)-100>a else None):
            lane.step({},{"raw_watches":[],"lanes":{"stock":[]}}, {},{},base,
                base+timedelta(seconds=1),receipt,original_outcomes=outcomes)
        self.assertFalse(lane.positions)
        self.assertEqual(len(lane.trades),1)
        self.assertEqual(lane.trades[0]["exit_reason"],"ORIGINAL_TARGET_OBSERVED")
        self.assertEqual(lane.trades[0]["exit_intent_at"],ms(base))
        self.assertEqual(lane.trades[0]["exit_quote_at"],ms(receipt)-100)
        self.assertEqual(lane.trades[0]["exit_latency_ms"],2000)
        p.premium_guard.observe.assert_not_called()

    def test_preparation_does_not_invent_outcome_or_advance_premium_stop(self):
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import PaperLane
        from app.services.stepup_dynamic_book import ms
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        lane=PaperLane("stock",None,slippage_bps=0,
                       premium_risk_fraction=.2,max_spread_fraction=.1)
        p=SimpleNamespace(exit_reason=None,exit_at=None,
            intent=SimpleNamespace(key="NSE:TEST",ident=("TEST",1)),premium_guard=Mock(),last_quote=ms(now)-1000)
        lane.positions["TEST"]=p
        rows={"NSE:TEST":{"data_eligible":True,"ltp":100}}
        lane.prepare_exits(rows,now,original_outcomes={("NSE:TEST",1):{"outcome":"PENDING"}})
        self.assertIsNone(p.exit_reason)
        self.assertFalse(lane.events)
        p.premium_guard.observe.assert_not_called()
        p.last_quote=ms(now)-30_000
        lane.prepare_exits(rows,now,original_outcomes={("NSE:TEST",1):{"outcome":"PENDING"}})
        self.assertIsNone(p.exit_reason)
        p.last_quote-=1
        lane.prepare_exits(rows,now,original_outcomes={("NSE:TEST",1):{"outcome":"PENDING"}})
        self.assertEqual(p.exit_reason,"OPTION_DEPTH_STALE")
        self.assertEqual(p.exit_at,ms(now))
        p.premium_guard.observe.assert_not_called()
        lane.last_at=ms(now)
        with self.assertRaisesRegex(ValueError,"noncausal"):
            lane.prepare_exits(rows,now,original_outcomes={})


class ResearchTickerSubscriptionBoundary(unittest.TestCase):
    """Local subscription metadata checks, not proof of received market data."""
    def test_complete_subscription_requires_connection_and_every_expected_token(self):
        from scripts.run_stepup_unified_research import capture_ticker_complete
        expected={1,2}
        for status in ({}, {"connected":False,"subscribed":[1,2]},
                       {"connected":True,"subscribed":[1]},
                       {"connected":True,"subscribed":[]},
                       {"connected":True}):
            with self.subTest(status=status):
                self.assertFalse(capture_ticker_complete(status,expected))
        self.assertTrue(capture_ticker_complete({"connected":True,"subscribed":[1,2,3]},expected))
        self.assertFalse(capture_ticker_complete({"connected":True,"subscribed":[1,2]},set()))


class DirectCaptureStorageBoundary(unittest.TestCase):
    """Filesystem control fixtures; not a live host or market-data check."""
    def test_missing_card_configuration_refuses_direct_capture(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import run_stepup_unified_research as research
        with TemporaryDirectory() as tmp, patch.object(research.Path,"home",return_value=Path(tmp)), \
             patch.object(research,"_verify_card_path") as verify:
            with self.assertRaisesRegex(ValueError,"card configuration required"):
                research.require_capture_card(Path(tmp)/"capture")
            verify.assert_not_called()

    def test_full_document_size_is_reserved_before_write(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from scripts import run_stepup_unified_research as research
        with TemporaryDirectory() as tmp, patch.object(research,"require_capture_card") as verify, \
             patch.object(research.shutil,"disk_usage",return_value=SimpleNamespace(free=100)) as usage:
            target=Path(tmp)/"master.json"
            with self.assertRaisesRegex(ValueError,"reserve insufficient"):
                research.write_capture_document(target,{"control":"x"*100},50)
            self.assertFalse(target.exists())
            usage.return_value=SimpleNamespace(free=1000)
            research.write_capture_document(target,{"control":"metadata"},50)
            self.assertEqual(research.read(target),{"control":"metadata"})
            with self.assertRaises(FileExistsError):
                research.write_capture_document(target,{"control":"changed"},50)
            self.assertEqual(research.read(target),{"control":"metadata"})
            verify.assert_called_with(target)


class OriginalEntryWindowConsistency(unittest.TestCase):
    """Synthetic qualification control states only, not market outcomes."""
    def test_all_current_projections_share_entry_boundary(self):
        from app.services.stepup_dynamic_scan import _enforce_original_entry_window
        decision={"stage":5,"state":"QUALIFIED","reason":"fixture"}
        row={"key":"NSE:TEST","unified":decision,"sectoral":decision,
             "unified_rank":1,"sectoral_rank":1,"provisional_rank":1}
        checked={"raw_watches":[row],"lanes":{"stock":[row],"unified":[row]},
                 "unified":[row],"sectoral":[row],
                 "qualified_all":{"unified":[row],"sectoral":[row]},
                 "qualified_counts":{"stock":1,"unified":1},"audit":[row]}
        now=datetime(2026,12,11,14,59,tzinfo=IST)
        self.assertIs(_enforce_original_entry_window(checked,open_now=True,now=now,
                      feed_blocked=False),checked)
        for stamp,opened,blocked in ((now.replace(hour=15,minute=0),True,False),
                                     (now,False,False),(now,True,True)):
            with self.subTest(stamp=stamp,opened=opened,blocked=blocked):
                result=_enforce_original_entry_window(checked,open_now=opened,
                    now=stamp,feed_blocked=blocked)
                for field in ("raw_watches","unified","sectoral"):
                    self.assertFalse(result[field])
                for field in ("lanes","qualified_all","qualified_counts"):
                    self.assertFalse(any(result[field].values()))
                audit=result["audit"][0]
                for mode in ("unified","sectoral"):
                    self.assertEqual(audit[mode]["state"],"UNAVAILABLE")
                    self.assertIsNone(audit[mode+"_rank"])
                self.assertIsNone(audit["provisional_rank"])
                self.assertEqual(row["unified"]["state"],"QUALIFIED")
                self.assertEqual(row["unified_rank"],1)


class CaptureShardClock(unittest.TestCase):
    """Synthetic clock/shape fixtures only; no observed market prices."""
    def test_only_requested_quotes_with_possible_source_times_survive(self):
        from scripts.run_stepup_unified_research import filter_batch_quotes
        received=datetime(2026,12,11,10,0,1,tzinfo=IST)
        response={
            "valid":{"exchange_timestamp":"2026-12-11T10:00:01+05:30"},
            "naive":{"exchange_timestamp":"2026-12-11T10:00:00"},
            "fallback":{"timestamp":"2026-12-11T04:30:00Z"},
            "future":{"exchange_timestamp":"2026-12-11T10:00:02+05:30"},
            "yesterday":{"exchange_timestamp":"2026-12-10T15:29:59+05:30"},
            "bad":{"exchange_timestamp":"not a timestamp"},
            "missing":{},
            "shape":None,
            "foreign":{"exchange_timestamp":"2026-12-11T10:00:01+05:30"},
        }
        accepted,rejected=filter_batch_quotes(response,
            ["valid","naive","fallback","future","yesterday","bad","missing","shape","absent"],received)
        self.assertEqual(set(accepted),{"valid","naive","fallback"})
        self.assertEqual(rejected,5)
        self.assertEqual(accepted["valid"],response["valid"])

    def test_later_shard_receipt_cannot_rescue_earlier_invalid_quote(self):
        from scripts.run_stepup_unified_research import filter_batch_quotes
        early=datetime(2026,12,11,10,0,1,tzinfo=IST)
        late=datetime(2026,12,11,10,0,3,tzinfo=IST)
        raw={"NFO:TEST":{"exchange_timestamp":"2026-12-11T10:00:02+05:30"}}
        self.assertEqual(filter_batch_quotes(raw,["NFO:TEST"],early),({},1))
        self.assertEqual(filter_batch_quotes(raw,["NFO:TEST"],late),(raw,0))


class ChallengerRetryAnchor(unittest.TestCase):
    """Synthetic control-path fixtures; not actual option fills or performance."""
    def run_retry(self, retry_at, fill_at=None):
        from datetime import timedelta
        from types import SimpleNamespace
        from app.services.stepup_unified_paper import PaperLane
        from app.services.stepup_dynamic_book import ms
        limits=SimpleNamespace(capital=10000,max_session_loss_fraction=.1)
        lane=PaperLane("stock",limits,slippage_bps=0,
            premium_risk_fraction=.2,max_spread_fraction=.1,
            entry_controls={"max_intent_age_ms":5000,"min_bid_return":.01,
                "max_ask_return":.05,"min_remaining_rr":1.5})
        base=datetime(2026,12,11,10,0,tzinfo=IST)
        key="NSE:TEST"
        contract={"key":"NFO:TEST","exchange":"NFO","side":"CE","expiry":"2026-12-31",
                  "strike":100,"lot_size":1,"instrument_token":1}
        row={"symbol":key,"economic_id":"TEST","transitions":1,"direction":"BUY",
             "sector":None,"ltp":100,"stop":90,"target":130,
             "decisions":{"stock":{"qualified":True}}}
        def frame(offset,quote_offset,bid,ask):
            receipt=base+timedelta(seconds=offset)
            quote={"quote_time":(base+timedelta(seconds=quote_offset)).isoformat(),
                   "one_lot_cash_inr":ask,"bid":bid,"ask":ask,"round_trip_friction_inr":ask-bid}
            lane.step({key:row},{"raw_watches":[row],"lanes":{"stock":[row]}},
                {key:contract},{contract["key"]:quote},receipt-timedelta(milliseconds=500),
                receipt-timedelta(milliseconds=250),receipt)
        with patch.object(lane,"entry_preview",side_effect=lambda c,q,r:q), \
             patch("app.services.stepup_unified_paper.admission",return_value=None):
            frame(1,0,99,100)
            frame(2,0,99,100)
            self.assertFalse(lane.pending)
            frame(retry_at,retry_at-.1,102,104)
            if retry_at<6:
                retry=lane.pending["TEST"]
                self.assertEqual(retry.first_decided,ms(base)+1000)
                self.assertEqual((retry.reference_bid,retry.reference_ask),(99,100))
            else:
                self.assertFalse(lane.pending)
            if fill_at is not None:
                frame(fill_at,fill_at-.1,104,106)
                self.assertFalse(lane.pending)
                self.assertFalse(lane.positions)
        return lane

    def test_retry_cannot_rebase_price_extension(self):
        lane=self.run_retry(3,4)
        self.assertTrue(any(e["kind"]=="ENTRY_CANCELLED" and
            e["reason"]=="PREMIUM_ENTRY_EXHAUSTED" for e in lane.events))

    def test_retry_cannot_extend_original_deadline(self):
        lane=self.run_retry(3,7)
        self.assertTrue(any(e["kind"]=="ENTRY_CANCELLED" and
            e["reason"]=="ENTRY_INTENT_EXPIRED" for e in lane.events))

    def test_retry_is_not_reopened_at_original_deadline(self):
        lane=self.run_retry(6)
        self.assertEqual(sum(e["kind"]=="ENTRY_INTENT" for e in lane.events),1)
        self.assertTrue(any(e["kind"]=="ENTRY_RETRY_INVALIDATED" for e in lane.events))


class ResearchFrameContinuity(unittest.TestCase):
    """Empty-catalog lifecycle checks, no fabricated prices or returns."""
    def test_ticker_gap_at_either_receipt_marks_frame_incomplete(self):
        from datetime import timedelta
        from app.services.stepup_unified_session import UnifiedPaperSession
        from app.services.stepup_unified_portfolio import Limits
        from app.services.stepup_unified_coverage import issues_for_coverage
        limits=Limits(capital=10000,max_positions=1,per_position_cash_fraction=.2,
            aggregate_cash_fraction=.2,sector_cash_fraction=.2,
            direction_cash_fraction=.2,max_session_loss_fraction=.1)
        start=datetime(2026,12,11,10,0,tzinfo=IST)
        for before,after,expected in ((False,True,1),(True,False,1),
                                     (False,False,1),(True,True,0)):
            with self.subTest(before=before,after=after):
                session=UnifiedPaperSession("2026-12-11",{},[],set(),["NSE","NFO"],
                    limits,signal_source="original",slippage_bps=0,
                    premium_risk_fraction=.2,max_spread_fraction=.1)
                self.assertEqual(session.observe_underlyings({},start,ticker_events=[],
                    ticker_connected=before),[])
                session.receive_options({},start+timedelta(seconds=1),
                    start+timedelta(seconds=2),ticker_events=[],ticker_connected=after)
                report=session.finish()
                self.assertEqual(report["frames"],1)
                self.assertEqual(report["ticker_blocked_frames"],expected)
                self.assertEqual("ORIGINAL_TICKER_FEED_GAPS" in issues_for_coverage(report),
                                 bool(expected))
                self.assertFalse(any(p["closed_trades"] for p in report["policies"].values()))


class ReplayShardEvidence(unittest.TestCase):
    """Synthetic timestamps and counters only; no market prices or outcomes."""
    def test_batch_receipts_and_counts_reconcile(self):
        from datetime import timedelta
        from copy import deepcopy
        from scripts.run_stepup_unified_research import validate_batch_evidence
        start=datetime(2026,12,11,10,tzinfo=IST)
        t=lambda n:start+timedelta(seconds=n)
        keys=[f"K{i:03}" for i in range(501)]
        quotes={keys[0]:{"timestamp":t(1).isoformat()},
                keys[-1]:{"timestamp":t(4).isoformat()}}
        def batch(a,b,n):
            return {"started":t(a).isoformat(),"received":t(b).isoformat(),
                    "requested":n,"returned":1,"accepted":1,
                    "rejected_clock_or_shape":0,"error":None}
        batches=[batch(0,1,500),batch(3,4,1)]
        validate_batch_evidence(quotes,keys,batches,t(0),t(4))
        validate_batch_evidence({},[],[],t(0),t(0))
        cases=(
            ("future early quote",lambda q,k,b:q[k[0]].update(timestamp=t(2).isoformat())),
            ("foreign quote",lambda q,k,b:q.update(FOREIGN={})),
            ("duplicate request",lambda q,k,b:k.append(k[-1])),
            ("missing batch",lambda q,k,b:b.pop()),
            ("overlap",lambda q,k,b:b[1].update(started=t(0).isoformat())),
            ("count mismatch",lambda q,k,b:b[0].update(accepted=2)),
            ("boolean count",lambda q,k,b:b[0].update(accepted=True)),
            ("rejected count overflow",lambda q,k,b:b[0].update(rejected_clock_or_shape=1)),
            ("error with quote",lambda q,k,b:b[0].update(error="timeout")),
            ("final receipt mismatch",lambda q,k,b:b[1].update(received=t(3).isoformat())),
            ("malformed quote",lambda q,k,b:q.update({k[0]:None})),
        )
        for name,mutate in cases:
            with self.subTest(case=name):
                q,k,b=deepcopy((quotes,keys,batches))
                mutate(q,k,b)
                with self.assertRaises(ValueError):
                    validate_batch_evidence(q,k,b,t(0),t(4))


class TickerBatchBoundary(unittest.TestCase):
    """Receipt chronology fixtures; no market-performance evidence."""
    def test_late_batch_cannot_rewrite_a_completed_observation(self):
        from datetime import timedelta
        from app.services.stepup_unified_session import UnifiedPaperSession
        from app.services.stepup_dynamic_book import ms
        now=datetime(2026,12,11,10,tzinfo=IST)
        at=ms(now)
        session=UnifiedPaperSession.__new__(UnifiedPaperSession)
        session.original=Mock(token_to_key={1:"a"})
        session.last_ticker_receipt=-1
        session.last_ticker_boundary=-1
        session.ticker_observations=session.ticker_rejected=0
        event=lambda stamp:{"token":1,"received_ms":stamp,"tick":{},"opening":None}
        later=now+timedelta(seconds=1)
        with patch("app.services.stepup_unified_session.observe_record") as observe:
            session._consume_ticks([],now,True)
            self.assertEqual(session.last_ticker_boundary,at)
            for batch in ([event(at-1)], [event(at+1),event(at-1)],
                          [event(at+1001)], [event(at+2),event(at+1)]):
                with self.subTest(batch=batch),self.assertRaises(ValueError):
                    session._consume_ticks(batch,later,False)
                self.assertEqual(session.last_ticker_boundary,at)
                self.assertEqual(session.ticker_observations,0)
                self.assertTrue(session.ticker_connected)
                observe.assert_not_called()
                session.original.invalidate_seeded.assert_not_called()
            # Same millisecond is allowed because receipt times are truncated.
            session._consume_ticks([event(at),event(at+1)],later,True)
            self.assertEqual(observe.call_count,2)
            self.assertEqual(session.ticker_observations,2)
            self.assertEqual(session.last_ticker_boundary,at+1000)
            with self.assertRaises(ValueError):
                session._consume_ticks([],now,True)
            with self.assertRaises(ValueError):
                session._consume_ticks([event(at+999)],later,True)


class ManualReportStorage(unittest.TestCase):
    """Filesystem and reserve fixtures only."""
    def test_manual_writer_cannot_bypass_card_or_reserve(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from scripts import run_stepup_unified_research as research
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"report.json"
            with patch.object(research,"require_capture_card",side_effect=ValueError("card unavailable")):
                with self.assertRaisesRegex(ValueError,"card unavailable"):
                    research.write(target,{"research_only":True})
                self.assertFalse(target.exists())
            with patch.object(research,"require_capture_card") as guard, \
                 patch.object(research.shutil,"disk_usage",return_value=SimpleNamespace(free=research.DEFAULT_REPORT_RESERVE_BYTES)) as usage:
                with self.assertRaisesRegex(ValueError,"reserve insufficient"):
                    research.write(target,{"research_only":True})
                self.assertFalse(target.exists())
                usage.return_value=SimpleNamespace(free=research.DEFAULT_REPORT_RESERVE_BYTES+1024)
                research.write(target,{"research_only":True})
                self.assertEqual(research.read(target),{"research_only":True})
                with self.assertRaises(FileExistsError):
                    research.write(target,{"research_only":False})
                self.assertEqual(research.read(target),{"research_only":True})
                guard.assert_called_with(target)
                for reserve in (0,-1,True,1.5):
                    with self.subTest(reserve=reserve), self.assertRaisesRegex(ValueError,"positive report storage reserve"):
                        research.write_capture_document(Path(tmp)/"invalid.json",{},reserve)
                self.assertFalse((Path(tmp)/"invalid.json").exists())


class CandidateOfflineAcceptance(unittest.TestCase):
    """Source-selection and filesystem controls; not market evidence."""
    def test_test_selection_excludes_browser_e2e_specs(self):
        from scripts.verify_stepup_unified_candidate import select_tests, INGESTION_TESTS
        paths=[
            "backend/tests/unit/test_stepup_original_integration.py",
            "backend/tests/unit/test_stepup_paper_lifecycle.py",
            "backend/tests/unit/test_stepup_adaptive.py",
            "backend/tests/unit/test_strategy_universe.py",
            "backend/tests/unit/test_other.py",
            "frontend/src/components/StepUp.test.tsx",
            "frontend/src/components/StepUp.e2e.test.tsx",
            "frontend/e2e/StepUp.spec.ts",
            "backend/tests/e2e_live/test_stepup_live.py",
            *INGESTION_TESTS,
        ]
        backend,frontend=select_tests(paths)
        self.assertEqual(backend,sorted(["tests/unit/test_stepup_adaptive.py",
            "tests/unit/test_stepup_original_integration.py","tests/unit/test_stepup_paper_lifecycle.py",
            "tests/unit/test_strategy_universe.py",
            *(p.removeprefix("backend/") for p in INGESTION_TESTS)]))
        self.assertEqual(frontend,["src/components/StepUp.test.tsx"])
        self.assertEqual(select_tests(paths+paths),(backend,frontend))
        with self.assertRaisesRegex(ValueError,"integration suite missing"):
            select_tests(paths[1:])
        with self.assertRaisesRegex(ValueError,"frontend test suite missing"):
            select_tests([p for p in paths if not p.endswith("StepUp.test.tsx")])
        with self.assertRaisesRegex(ValueError,"paper lifecycle regression suite missing"):
            select_tests([p for p in paths if not p.endswith("test_stepup_paper_lifecycle.py")])
        for required in INGESTION_TESTS:
            with self.subTest(required=required),self.assertRaisesRegex(ValueError,"Kite ingestion regression suite missing"):
                select_tests([p for p in paths if p!=required])

    def test_scheduled_child_paths_are_private_and_verified(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import run_stepup_unified_daily as daily
        with TemporaryDirectory() as d, patch.object(daily,"require_card_path") as guard:
            root=Path(d)
            env=daily.research_process_paths(root)
            self.assertEqual(env["TMPDIR"],str(root/"tmp"))
            self.assertEqual(env["TMP"],env["TMPDIR"])
            self.assertEqual(env["TEMP"],env["TMPDIR"])
            self.assertEqual(env["XDG_CACHE_HOME"],str(root/"cache"))
            self.assertEqual(env["PYTHONPYCACHEPREFIX"],str(root/"cache"/"pycache"))
            for path in (root/"tmp",root/"cache"):
                self.assertEqual(path.stat().st_mode&0o777,0o700)
                guard.assert_any_call(path)
        with TemporaryDirectory() as d, patch.object(daily,"require_card_path",
                side_effect=ValueError("card unavailable")):
            root=Path(d)
            with self.assertRaisesRegex(ValueError,"card unavailable"):
                daily.research_process_paths(root)
            self.assertEqual(list(root.iterdir()),[])


class OriginalSignalAgeControl(unittest.TestCase):
    """Synthetic timestamps for freshness controls, not trading results."""
    def test_first_qualification_clock_does_not_reset_on_a_new_tick(self):
        from datetime import timedelta
        from app.services.stepup_unified_paper import entry_signal_age_reason, validate_entry_controls
        controls=validate_entry_controls({"max_intent_age_ms":30000,
            "min_bid_return":.01,"max_ask_return":.05,"min_remaining_rr":1.5,
            "max_signal_age_ms":60000})
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        for elapsed,expected in ((0,None),(60000,None),(60001,"ORIGINAL_SIGNAL_EXPIRED"),
                                  (-1,"ORIGINAL_SIGNAL_AGE_UNAVAILABLE")):
            with self.subTest(elapsed=elapsed):
                row={"original_qualified_at":(now-timedelta(milliseconds=elapsed)).isoformat(),
                     "received_at":now.isoformat()}
                self.assertEqual(entry_signal_age_reason(row,now,controls),expected)
        for stamp in (None,"", "2026-12-11T10:00:00","2026-12-10T15:00:00+05:30"):
            self.assertEqual(entry_signal_age_reason({"original_qualified_at":stamp},now,controls),
                             "ORIGINAL_SIGNAL_AGE_UNAVAILABLE")
        self.assertIsNone(entry_signal_age_reason({},now,None))
        self.assertIsNone(entry_signal_age_reason({},now,{k:v for k,v in controls.items()
                                                       if k!="max_signal_age_ms"}))
        for invalid in (True,0,-1,1.5):
            with self.assertRaises(ValueError):
                validate_entry_controls({**controls,"max_signal_age_ms":invalid})

    def test_adapter_uses_first_ledger_qualification_not_latest_tick(self):
        day="2026-12-11"
        item={"key":"NSE:TEST","quote_key":"NSE:TEST","symbol":"TEST",
              "kind":"stock","instrument_token":1}
        adapter=DynamicNextTickerBook(day,{"NSE:TEST":item},{"candidates":{"one":"NSE:TEST"}})
        symbol,book=adapter.books["NSE:TEST"]
        first=day+"T10:00:00+05:30"
        later=day+"T10:01:00+05:30"
        book.signal_ledger[f"{day}:{symbol}:1"]={"outcome":"PENDING","qualified_at":first}
        now=datetime.fromisoformat(later)
        with patch.object(book,"snapshot",return_value={"rows":[{"transitions":1,"received_at":later}]}):
            row=adapter.snapshot(now,market_open=True)["rows"]["NSE:TEST"]
        self.assertEqual(row["original_qualified_at"],first)
        self.assertEqual(row["received_at"],later)


class OriginalPathCoverage(unittest.TestCase):
    """Synthetic evidence states; no market returns or execution evidence."""

    def test_opening_capture_does_not_imply_valid_ladder_path(self):
        from types import SimpleNamespace
        adapter=DynamicNextTickerBook.__new__(DynamicNextTickerBook)
        adapter.books={
            "NSE:A":("A",SimpleNamespace(symbols={"A":SimpleNamespace(unavailable=None)},invalid={})),
            "NSE:B":("B",SimpleNamespace(symbols={"B":SimpleNamespace(unavailable=None)},invalid={"B":"Opening price changed"})),
            "NSE:C":("C",SimpleNamespace(symbols={"C":SimpleNamespace(unavailable="Unsupported ladder state")},invalid={})),
            "NSE:D":("D",SimpleNamespace(symbols={},invalid={"D":"Opening observation missing"})),
            "NSE:E":("E",SimpleNamespace(symbols={},invalid={})),
        }
        self.assertEqual(adapter.path_coverage(),{
            "ticker_supported":5,"ticker_seeded":3,"ticker_invalid_seeded":2,
            "ticker_invalid_paths":{"NSE:B":"Opening price changed",
                "NSE:C":"Unsupported ladder state","NSE:D":"Opening observation missing"}})

    def test_seeded_openings_can_hide_insufficient_valid_path_coverage(self):
        coverage={"candidate_observations":10,"fresh_candidate_observations":10,
            "paired_candidate_observations":10,"reference_observations":10,
            "ready_reference_observations":10,"sector_mapping_coverage":1.0,
            "identity_quarantined":0,"invalid_option_depth":0,
            "option_sides":{s:{"requested":10,"missing":0,"invalid_depth":0}
                            for s in ("CE","PE")}}
        report={"coverage":coverage,"signal_source":"original","ticker_supported":10,
                "ticker_seeded":10,"ticker_observations":10,
                "ticker_invalid_seeded":3,
                "ticker_invalid_paths":{f"NSE:{i}":"Gap" for i in range(3)}}
        issues=issues_for_coverage(report)
        self.assertNotIn("ORIGINAL_TICKER_OPENING_COVERAGE_LOW",issues)
        self.assertIn("ORIGINAL_TICKER_VALID_PATH_COVERAGE_LOW",issues)
        self.assertIn("ORIGINAL_TICKER_PATH_INVALIDATED",issues)
        report["ticker_invalid_seeded"]=2
        report["ticker_invalid_paths"].pop("NSE:2")
        self.assertNotIn("ORIGINAL_TICKER_VALID_PATH_COVERAGE_LOW",issues_for_coverage(report))
        report["ticker_invalid_seeded"]=0
        report["ticker_invalid_paths"]={}
        self.assertEqual(issues_for_coverage(report),[])


class ObservedHistoryCardBoundary(unittest.TestCase):
    """Filesystem fixtures only; no access to the installed operator card."""
    def test_missing_card_marker_refuses_history_before_allocating_state(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app.services import stepup_next_observed_history as h
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            target=home/"data"
            with patch.object(h.Path,"home",return_value=home), \
                 patch.object(h,"state_path",return_value=target):
                with self.assertRaisesRegex(ValueError,"card configuration required"):
                    h._directory("a"*24,create=True)
                self.assertFalse(target.exists())
                with self.assertRaisesRegex(ValueError,"card configuration required"):
                    h.load("a"*24,"2026-12-11")

    def test_nested_path_guard_runs_before_creation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app.services import stepup_next_observed_history as h
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"data"
            child=root/"stepup-next-observed"
            def guard(path):
                if path==child:
                    raise ValueError("wrong filesystem")
            with patch.object(h,"state_path",return_value=root), \
                 patch.object(h,"_verify_card_path",side_effect=guard):
                with self.assertRaisesRegex(ValueError,"wrong filesystem"):
                    h._directory("a"*24,create=True)
                self.assertFalse(child.exists())

    def test_symlinked_history_subdirectory_is_never_followed(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app.services import stepup_next_observed_history as h
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"data"
            root.mkdir()
            external=Path(tmp)/"external"
            external.mkdir()
            (root/"stepup-next-observed").symlink_to(external,target_is_directory=True)
            with patch.object(h,"state_path",return_value=root), patch.object(h,"_verify_card_path"):
                with self.assertRaisesRegex(ValueError,"unsafe observed history directory"):
                    h._directory("a"*24,create=True)
                self.assertEqual(list(external.iterdir()),[])


class CandidateDotenvBoundary(unittest.TestCase):
    """Do not read real operator environment files in the acceptance gate."""
    def test_runtime_dotenv_is_refused_even_if_ignored_or_symlinked(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.verify_stepup_unified_candidate import reject_runtime_env_files
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for directory in (root,root/"backend",root/"frontend"):
                directory.mkdir(exist_ok=True)
                (directory/".env.example").touch()
            reject_runtime_env_files(root)
            for relative in (".env","backend/.env","frontend/.env.production",
                             "frontend/.env.test.local","backend/.env.local"):
                path=root/relative
                path.touch()
                with self.subTest(relative=relative),self.assertRaisesRegex(ValueError,"runtime dotenv files"):
                    reject_runtime_env_files(root)
                path.unlink()
            link=root/"backend/.env"
            link.symlink_to(root/"missing")
            with self.assertRaisesRegex(ValueError,"runtime dotenv files"):
                reject_runtime_env_files(root)


class StrictOptionPairIdentity(unittest.TestCase):
    """Instrument master metadata fixtures; not market prices or trade evidence."""
    def test_pair_requires_equal_lot_sizes(self):
        from datetime import date
        from app.services.stepup_unified_options import select_pair
        item={"option_families":[{"exchange":"NFO","name":"TEST","paired_options":True}]}
        base={"exchange":"NFO","name":"TEST","segment":"NFO-OPT","expiry":"2026-12-31",
              "strike":100,"lot_size":50}
        ce={**base,"instrument_type":"CE","tradingsymbol":"TESTCE","instrument_token":1}
        pe={**base,"instrument_type":"PE","tradingsymbol":"TESTPE","instrument_token":2}
        day=date(2026,12,11)
        self.assertEqual(set(select_pair(item,100,[ce,pe],day,["NFO"])),{"CE","PE"})
        self.assertEqual(select_pair(item,100,[ce,{**pe,"lot_size":25}],day,["NFO"]),{})
        self.assertEqual(select_pair(item,100,[ce,{**pe,"lot_size":50.0}],day,["NFO"]),{})

    def test_invalid_contract_identity_never_matches_itself(self):
        from app.services.stepup_unified_options import same_contract,add_required_contract
        valid={"key":"NFO:TEST","exchange":"NFO","side":"CE","expiry":"2026-12-31",
               "strike":100,"lot_size":50,"instrument_token":1}
        self.assertTrue(same_contract(valid,{**valid,"selection_spot":101}))
        self.assertTrue(same_contract(valid,{**valid,"strike":100.0}))
        for field,value in (("lot_size",50.0),("lot_size",True),("instrument_token",True),
                ("instrument_token",1.0),("strike",True),("strike",float("nan")),
                ("expiry","2026-13-31"),("expiry","20261231"),("side","SELL"),
                ("exchange","BSE"),("key","BFO:TEST"),("key","NFO: ")):
            with self.subTest(field=field,value=value):
                invalid={**valid,field:value}
                self.assertFalse(same_contract(invalid,invalid))
                self.assertFalse(same_contract(valid,invalid))
                required={}
                with self.assertRaisesRegex(ValueError,"invalid required option contract identity"):
                    add_required_contract(required,invalid)
                self.assertEqual(required,{})


class MatchedUnifiedChallenger(unittest.TestCase):
    """Synthetic report/accounting fixtures; not economic evidence."""
    def test_fixed_cost_and_risk_settings_are_required(self):
        from scripts.compare_stepup_unified_sessions import validate_challenger_settings
        from copy import deepcopy
        baseline={"limits":{"capital":10000},"friction":{"slippage_bps":5,
                  "premium_risk_fraction":.2,"max_spread_fraction":.1}}
        trial=deepcopy(baseline)
        trial["friction"]["entry_controls"]={"max_intent_age_ms":30000}
        validate_challenger_settings(baseline,trial)
        for changes in (
            {"limits":{"capital":20000}},
            {"friction":{**trial["friction"],"slippage_bps":10}},
            {"friction":{**trial["friction"],"premium_risk_fraction":.3}},
            {"friction":{**trial["friction"],"max_spread_fraction":.2}},
            {"extra":True},
        ):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                validate_challenger_settings(baseline,{**trial,**changes})
        with self.assertRaisesRegex(ValueError,"identical"):
            validate_challenger_settings(baseline,baseline)

    def reports(self):
        from copy import deepcopy
        lane={"slippage_bps":5,"closed_trades":2,"net_closed_pnl":10,
              "complete_net_pnl":10,"complete_mark_drawdown":4,
              "unresolved_positions":0,"missing_mark_frames":0,"modeled_charges":2}
        original={"frames":10,"frames_sha256":"a"*64,"manifest_sha256":"b"*64,
                  "first_receipt":"first","last_receipt":"last",
                  "policies":{"unified":lane,"stock":dict(lane)},
                  "missing_required_option_quotes":0}
        trial=deepcopy(original)
        trial["unobserved_alternative_contract_requests"]=0
        trial["policies"]["unified"].update(closed_trades=1,net_closed_pnl=15,
                                            complete_net_pnl=15,complete_mark_drawdown=3)
        return original,trial

    def test_paired_session_rejects_different_capture_or_cost(self):
        from scripts.compare_stepup_unified_sessions import paired_session
        from copy import deepcopy
        base,trial=self.reports()
        for field,value in (("frames",11),("frames_sha256","c"*64),
                           ("manifest_sha256","d"*64),("first_receipt","changed"),
                           ("last_receipt","changed"),("policies",{})):
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,"does not match"):
                paired_session(base,{**trial,field:value},[])
        altered=deepcopy(trial)
        altered["policies"]["unified"]["slippage_bps"]=10
        with patch("scripts.compare_stepup_unified_sessions.issues_for_coverage",return_value=[]):
            with self.assertRaisesRegex(ValueError,"slippage mismatch"):
                paired_session(base,altered,[])

    def test_incomplete_days_do_not_become_complete_net_improvement(self):
        from scripts.compare_stepup_unified_sessions import paired_session,summarize_paired
        base,trial=self.reports()
        with patch("scripts.compare_stepup_unified_sessions.issues_for_coverage",return_value=[]):
            good=paired_session(base,trial,[])
            self.assertEqual(set(good["lanes"]),{"unified"})
            self.assertEqual(good["lanes"]["unified"]["complete_matched_net_delta"],5)
            trial["unobserved_alternative_contract_requests"]=2
            bad=paired_session(base,trial,[])
            self.assertIsNone(bad["lanes"]["unified"]["complete_matched_net_delta"])
            self.assertIn("UNOBSERVED_CHALLENGER_CONTRACTS",bad["lanes"]["unified"]["issues"])
            trial["unobserved_alternative_contract_requests"]=0
            trial["policies"]["unified"]["unresolved_positions"]=1
            unresolved=paired_session(base,trial,[])
            self.assertIsNone(unresolved["lanes"]["unified"]["complete_matched_net_delta"])
            self.assertIn("INCOMPLETE_MATCHED_LIQUIDATION",unresolved["lanes"]["unified"]["issues"])
            flagged=paired_session(base,trial,["OBSERVATION_GAP_OVER_30S"])
            self.assertIn("OBSERVATION_GAP_OVER_30S",flagged["lanes"]["unified"]["issues"])
        report=summarize_paired({"2026-12-10":good,"2026-12-11":bad},{"friction":{}})
        lane=report["lanes"]["unified"]
        self.assertEqual(lane["observed_closed_net_delta"],10)
        self.assertEqual(lane["complete_sessions"],1)
        self.assertIsNone(lane["complete_matched_net_delta"])
        self.assertIsNone(lane["worst_challenger_mark_drawdown"])
        self.assertEqual(report["unobserved_challenger_contract_requests"],2)
        self.assertFalse(report["profitability_verified"])
        self.assertFalse(report["promotion_eligible"])
        report=summarize_paired({"2026-12-10":good,"2026-12-11":good},{"friction":{}})
        lane=report["lanes"]["unified"]
        self.assertEqual(lane["complete_matched_net_delta"],10)
        self.assertEqual(lane["baseline_observed_net_expectancy"],5)
        self.assertEqual(lane["challenger_observed_net_expectancy"],15)
        self.assertEqual(lane["worst_challenger_mark_drawdown"],3)


class ProspectiveUnifiedChallenger(unittest.TestCase):
    """Concurrent paper lanes, using synthetic configuration and clocks only."""
    def test_only_predeclared_controls_change(self):
        from app.services.stepup_unified_session import prospective_friction
        baseline={"slippage_bps":5,"premium_risk_fraction":.2,"max_spread_fraction":.1}
        entry={"max_intent_age_ms":30000,"min_bid_return":.01,
               "max_ask_return":.05,"min_remaining_rr":1.5}
        self.assertIsNone(prospective_friction(baseline,None,"original"))
        self.assertEqual(prospective_friction(baseline,{"entry_controls":entry},"original"),
                         {**baseline,"entry_controls":entry})
        self.assertNotIn("entry_controls",baseline)
        for controls in ({},{"slippage_bps":10},{"premium_risk_fraction":.3},
                         {"entry_controls":None},{"entry_controls":{}}):
            with self.subTest(controls=controls),self.assertRaises(ValueError):
                prospective_friction(baseline,controls,"original")
        with self.assertRaises(ValueError):
            prospective_friction(baseline,{"entry_controls":entry},"experimental")

    def test_concurrent_lanes_are_independent_and_keep_required_depth(self):
        from datetime import timedelta
        from app.services.stepup_unified_session import UnifiedPaperSession
        from app.services.stepup_unified_portfolio import Limits, Commitment
        from app.services.stepup_unified_paper import Intent
        limits=Limits(capital=10000,max_positions=1,per_position_cash_fraction=.2,
            aggregate_cash_fraction=.2,sector_cash_fraction=.2,
            direction_cash_fraction=.2,max_session_loss_fraction=.1)
        entry={"max_intent_age_ms":30000,"min_bid_return":.01,
               "max_ask_return":.05,"min_remaining_rr":1.5}
        session=UnifiedPaperSession("2026-12-11",{},[],set(),["NSE","NFO"],limits,
            signal_source="original",slippage_scenarios=[5,10],
            premium_risk_fraction=.2,max_spread_fraction=.1,
            prospective_challenger={"entry_controls":entry})
        self.assertEqual(set(session.challenger_lanes),{"unified@5bps","unified@10bps"})
        trial=session.challenger_lanes["unified@5bps"]
        base=session.lanes["unified@5bps"]
        self.assertIsNot(base,trial)
        self.assertIsNone(base.entry_controls)
        self.assertEqual(trial.entry_controls,entry)
        self.assertEqual(trial.slippage_bps,base.slippage_bps)
        self.assertEqual(trial.limits,base.limits)
        key="NFO:TEST"
        c={"key":key,"exchange":"NFO","side":"CE","expiry":"2026-12-31",
           "strike":100,"lot_size":1,"instrument_token":1}
        start=datetime(2026,12,11,10,tzinfo=IST)
        from app.services.stepup_dynamic_book import ms
        trial.pending["TEST"]=Intent("NSE:TEST",("TEST",1),c,
            Commitment("TEST",None,"CE",100),ms(start)-1000)
        self.assertFalse(base.pending)
        self.assertEqual(session.observe_underlyings({},start,ticker_events=[],
            ticker_connected=True),[key])
        session.receive_options({},start+timedelta(seconds=1),
            start+timedelta(seconds=2),ticker_events=[],ticker_connected=True)
        report=session.finish()
        self.assertEqual(report["missing_required_option_quotes"],1)
        self.assertEqual(set(report["prospective_challenger"]["policies"]),
                         {"unified@5bps","unified@10bps"})
        self.assertFalse(report["prospective_challenger"]["profitability_verified"])

    def test_predeclared_report_matches_only_configured_lanes(self):
        from scripts.compare_stepup_unified_sessions import prospective_session,summarize_paired
        from copy import deepcopy
        base,trial=MatchedUnifiedChallenger().reports()
        controls={"entry_controls":{"max_intent_age_ms":30000}}
        base["prospective_challenger"]={"controls":controls,
            "policies":{"unified":trial["policies"]["unified"]},"research_only":True,
            "profitability_verified":False,"promotion_eligible":False}
        with patch("scripts.compare_stepup_unified_sessions.issues_for_coverage",return_value=[]):
            paired=prospective_session(base,controls,[])
            report=summarize_paired({"2026-12-11":paired},{"friction":{}},prospective=True)
            self.assertTrue(report["predeclared_at_capture"])
            self.assertFalse(report["retrospective_only"])
            self.assertEqual(report["lanes"]["unified"]["complete_matched_net_delta"],5)
            self.assertFalse(report["profitability_verified"])
            for invalid in (None,{},{"trailing_controls":None}):
                with self.assertRaises(ValueError):
                    prospective_session(base,invalid,[])
            changed=deepcopy(base)
            changed["prospective_challenger"]["policies"]["stock"]=trial["policies"]["stock"]
            with self.assertRaisesRegex(ValueError,"lane mismatch"):
                prospective_session(changed,controls,[])


class ConditionalTargetExtension(unittest.TestCase):
    """Synthetic lifecycle fixtures; no measured market returns."""
    def fixture(self, side="CE", controls=True):
        from datetime import timedelta
        from app.services.stepup_unified_paper import PaperLane,Intent,Position
        from app.services.stepup_unified_portfolio import Limits,Commitment
        from app.services.stepup_adaptive import UnderlyingProtection,LongPremiumProtection
        from app.services.stepup_dynamic_book import ms
        limits=Limits(capital=10000,max_positions=1,per_position_cash_fraction=.2,
            aggregate_cash_fraction=.2,sector_cash_fraction=.2,
            direction_cash_fraction=.2,max_session_loss_fraction=.1)
        lane=PaperLane("unified",limits,slippage_bps=0,premium_risk_fraction=.2,
            max_spread_fraction=.1,target_extension_controls={"min_locked_r":.25,
                "max_extension_ms":60000} if controls else None)
        now=datetime(2026,12,11,10,0,tzinfo=IST)
        key="NSE:TEST"
        c={"key":"NFO:TEST"+side,"exchange":"NFO","side":side,"expiry":"2026-12-31",
           "strike":100,"lot_size":1,"instrument_token":1}
        h=Commitment("TEST",None,side,100)
        intent=Intent(key,("TEST",1),c,h,ms(now)-20000)
        direction="BUY" if side=="CE" else "SELL"
        stop,target=(95,110) if side=="CE" else (105,90)
        protection=LongPremiumProtection.start(100,1,risk_fraction=.2)
        protection.observe(20)
        p=Position(intent,h,100,0,ms(now)-19000,
            UnderlyingProtection.start(direction,100,stop,target),
            protection,ms(now)-1000)
        lane.positions["TEST"]=p
        lane.last_at=ms(now)-500
        lane.day=now.date()
        row={"data_eligible":True,"ltp":target,"direction":direction}
        outcomes={(key,1):{"outcome":"TARGET_OBSERVED",
            "outcome_at":(now-timedelta(milliseconds=100)).isoformat()}}
        return lane,p,row,outcomes,now

    def test_extension_only_in_prospective_configuration(self):
        from app.services.stepup_unified_session import prospective_friction
        from app.services.stepup_unified_paper import validate_target_extension_controls
        controls={"min_locked_r":.25,"max_extension_ms":60000}
        self.assertEqual(validate_target_extension_controls(controls),controls)
        for invalid in ({}, {**controls,"min_locked_r":0},
                        {**controls,"min_locked_r":True},
                        {**controls,"max_extension_ms":0},
                        {**controls,"max_extension_ms":1.5}):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                validate_target_extension_controls(invalid)
        with self.assertRaisesRegex(ValueError,"not baseline"):
            prospective_friction({"target_extension_controls":controls},None,"original")
        self.assertEqual(prospective_friction({},{"target_extension_controls":controls},
                                              "original"),{"target_extension_controls":controls})
        with self.assertRaises(ValueError):
            prospective_friction({},{"target_extension_controls":controls},"experimental")

    def test_original_target_is_unchanged_and_challenger_deadline_never_resets(self):
        from datetime import timedelta
        from app.services.stepup_dynamic_book import ms
        for side in ("CE","PE"):
            lane,p,row,outcomes,now=self.fixture(side)
            self.assertIsNone(lane.target_extension_reason(p,row,now,outcomes))
            deadline=p.extension_deadline
            self.assertEqual(deadline,ms(now)+59900)
            self.assertEqual(lane.events[-1]["kind"],"TARGET_EXTENSION_STARTED")
            self.assertEqual(outcomes[(p.intent.key,1)]["outcome"],"TARGET_OBSERVED")
            self.assertIsNone(lane.target_extension_reason(p,row,now+timedelta(seconds=1),outcomes))
            self.assertEqual(p.extension_deadline,deadline)
            self.assertEqual(len(lane.events),1)
            self.assertEqual(lane.target_extension_reason(p,row,
                now+timedelta(milliseconds=59900),outcomes),"TARGET_EXTENSION_TIME_LIMIT")
        base,p,row,outcomes,now=self.fixture(controls=False)
        self.assertEqual(base.target_extension_reason(p,row,now,outcomes),"ORIGINAL_TARGET_OBSERVED")
        self.assertIsNone(p.extension_deadline)

    def test_extension_cannot_be_started_without_prior_protection_or_valid_clocks(self):
        from datetime import timedelta
        from app.services.stepup_dynamic_book import ms
        for case in ("initial","low_lock","stale","reverse","missing_row","retraced",
                     "future","missing_time","before_entry","not_fresh","stop","gap"):
            lane,p,row,outcomes,now=self.fixture()
            record=outcomes[(p.intent.key,1)]
            if case=="initial": p.premium_guard.stage="INITIAL"
            if case=="low_lock": p.premium_guard.stop_net_inr=0
            if case=="stale": p.last_quote=ms(now)-30001
            if case=="reverse": row["direction"]="SELL"
            if case=="missing_row": row={}
            if case=="retraced": row["ltp"]=109
            if case=="future": record["outcome_at"]=(now+timedelta(seconds=1)).isoformat()
            if case=="missing_time": record.pop("outcome_at")
            if case=="before_entry": record["outcome_at"]=(now-timedelta(seconds=20)).isoformat()
            if case=="stop": record["outcome"]="STOP_OBSERVED"
            if case=="gap": record["outcome"]="UNRESOLVED_GAP"
            expected={"stop":"ORIGINAL_STOP_OBSERVED","gap":"ORIGINAL_UNRESOLVED_GAP"}.get(case,"ORIGINAL_TARGET_OBSERVED")
            with self.subTest(case=case):
                self.assertEqual(lane.target_extension_reason(p,row,now,outcomes,fresh=case!="not_fresh"),expected)
                self.assertIsNone(p.extension_deadline)
                self.assertFalse(lane.events)

    def test_extension_reversal_and_missing_depth_exit_before_another_entry(self):
        from datetime import timedelta
        lane,p,row,outcomes,now=self.fixture()
        rows={p.intent.key:row}
        lane.prepare_exits(rows,now,original_outcomes=outcomes)
        self.assertIsNotNone(p.extension_deadline)
        self.assertIsNone(p.exit_reason)
        self.assertIn(p.intent.contract["key"],lane.required_contracts())
        lane.step(rows,{"raw_watches":[],"lanes":{"unified":[]}}, {},{},
                  now,now+timedelta(milliseconds=100),now+timedelta(milliseconds=200),
                  original_outcomes=outcomes)
        self.assertEqual(p.exit_reason,"TARGET_EXTENSION_DEPTH_UNAVAILABLE")
        self.assertFalse(lane.trades)
        lane,p,row,outcomes,now=self.fixture()
        lane.prepare_exits({p.intent.key:row},now,original_outcomes=outcomes)
        row["direction"]="SELL"
        lane.prepare_exits({p.intent.key:row},now+timedelta(seconds=1),original_outcomes=outcomes)
        self.assertEqual(p.exit_reason,"TARGET_EXTENSION_EVIDENCE_LOST")
