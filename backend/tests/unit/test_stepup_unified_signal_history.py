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
