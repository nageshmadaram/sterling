import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.services import stepup_unified_reconstructed_history as archive
from scripts import export_stepup_unified_reconstructed_history as exporter


class ReconstructedHistoryTests(unittest.TestCase):
    def test_full_universe_reconstruction_not_limited_to_display_top_five(self):
        day="2026-12-10"
        stamp=datetime.fromisoformat(day+"T10:00:00+05:30")
        keys=[f"NSE:STOCK{i}" for i in range(60)]
        catalog={k:{"symbol":k.split(":")[1],"instrument_token":i+1} for i,k in enumerate(keys)}
        qualified=[{"key":k,"economic_id":"EQ:"+k,"status":"WATCH","data_eligible":True,
                    "watch_side":"CE","ltp":101,"entry":100,"stop":98,"target":105,"reward_risk":2,
                    "received_at":stamp.isoformat(),"transitions":1,"rank":i+1,"highlighted":i<5}
                   for i,k in enumerate(keys)]
        evaluated={"qualified_all":{"unified":qualified,"sectoral":[]},"unified":qualified[:5]}
        session=SimpleNamespace(plan={"candidates":{k:k for k in keys}},catalog=catalog,
                                original=object(),ticker_connected=True,
                                pending_frame=(stamp,{},evaluated,{},{}))
        manifest={"schema":exporter.ORIGINAL_VERSION,"day":day,"source_commit":"a"*40,
                  "account_scope":"b"*24,"live_execution":False,"classification":{},"master_sha256":"e"*64}
        report={"capture_completed":True,"signal_source":"original","manifest_sha256":"c"*64,
                "frames_sha256":"d"*64,"ticker_supported":60,"ticker_seeded":60,"frames":1,
                "first_receipt":stamp.isoformat(),"last_receipt":stamp.isoformat(),
                "missing_required_option_quotes":0}
        def replay(path,captured_manifest,collect):
            self.assertEqual(captured_manifest,manifest)
            collect(session,stamp)
            collect(session,stamp)
            return report
        with patch.object(exporter,"read",side_effect=[manifest,report,report]), \
             patch.object(exporter,"replay_with_qualifications",side_effect=replay), \
             patch.object(exporter,"digest",side_effect=["c"*64,"d"*64,"e"*64]), \
             patch.object(exporter,"issues_for_coverage",return_value=[]), \
             patch.object(Path,"resolve",return_value=Path("/capture")):
            doc=exporter.recover("/capture")
        self.assertEqual(doc["candidate_count"],60)
        self.assertEqual(len(doc["rows"]),60)
        self.assertEqual(max(row["rank"] for row in doc["rows"]),60)
        self.assertFalse(doc["actionable"])
        self.assertFalse(doc["live_execution"])
        with self.assertRaises(ValueError):
            archive.validate(doc,day,"e"*24)
        with self.assertRaises(ValueError):
            archive.validate({**doc,"source":"legacy_minute_replay"},day,"b"*24)

    def test_legacy_capture_is_refused_before_replay(self):
        with patch.object(Path,"resolve",return_value=Path("/capture")), \
             patch.object(exporter,"read",side_effect=[{"schema":"legacy"},{"capture_completed":True}]), \
             patch.object(exporter,"reproduce") as replay:
            with self.assertRaises(ValueError):
                exporter.recover("/capture")
            replay.assert_not_called()
