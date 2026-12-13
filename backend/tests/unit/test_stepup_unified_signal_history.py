import unittest
from datetime import datetime
from app.services.stepup_unified_signal_history import normalize
class LifecycleArchiveTests(unittest.TestCase):
    def test_event_identity_and_order_boundary(self):
        day="2026-12-14"
        event={"policy":"unified","kind":"ENTRY_INTENT","receipt_ms":int(datetime.fromisoformat(day+"T10:00:00+05:30").timestamp()*1000),"signal_id":["identity",1],"live_execution":False}
        a=normalize(event,day)
        self.assertEqual(a,normalize(event,day))
        self.assertNotIn("policy",a)
        with self.assertRaises(ValueError):
            normalize(dict(event,live_execution=True),day)
        with self.assertRaises(ValueError):
            normalize(event,"2026-12-13")

    def test_missing_archive_and_durable_dedup(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from app.services import stepup_unified_signal_history as archive
        day="2026-12-14"
        scope="a"*24
        event={"policy":"unified","kind":"ENTRY_INTENT","receipt_ms":int(datetime.fromisoformat(day+"T10:00:00+05:30").timestamp()*1000),"signal_id":["identity",1],"live_execution":False}
        with TemporaryDirectory() as tmp:
            with patch.object(archive.history,"state_path",side_effect=lambda relative:Path(tmp)/relative), patch.object(archive.history,"_verify_card_path"), patch.object(archive.history,"MIN_FREE",0):
                self.assertEqual(archive.load(scope,day)["reason"],"NO_RECORDED_ADOPTED_SIGNALS")
                self.assertEqual(archive.save(scope,day,[event]),"SAVED")
                self.assertEqual(archive.save(scope,day,[event]),"UNCHANGED")
                result=archive.load(scope,day)
                self.assertEqual(result["events"],[normalize(event,day)])
                self.assertIsNone(result["reason"])
                self.assertNotIn("scope",result)
                self.assertEqual(archive.load("b"*24,day)["events"],[])
                self.assertFalse(result["active_state_restorable"])

    def test_unresolved_position_is_archived_without_price_or_pnl(self):
        day="2026-12-14"
        event={"policy":"unified","kind":"PAPER_UNRESOLVED","receipt_ms":int(datetime.fromisoformat(day+"T15:29:00+05:30").timestamp()*1000),"signal_id":["identity",1],"reason":"CAPTURE_ENDED","live_execution":False}
        result=normalize(event,day)
        self.assertEqual(result["kind"],"PAPER_UNRESOLVED")
        self.assertEqual(result["reason"],"CAPTURE_ENDED")
        self.assertNotIn("trade",result)
        self.assertNotIn("premium_proxy",result)
