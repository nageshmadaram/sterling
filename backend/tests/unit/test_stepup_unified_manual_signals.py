import unittest
from app.services.stepup_unified_manual_signals import build,empty
class ManualInvariants(unittest.TestCase):
    def test_missing_adoption_refused(self):
        with self.assertRaises(ValueError):
            build({"limits":{},"friction":{}})
    def test_no_order_authority(self):
        result=empty("ADOPTED_CONFIG_UNAVAILABLE")
        self.assertFalse(result["live_execution"])
        self.assertFalse(result["broker_positions"])
        self.assertEqual(result["positions"],[])

    def test_unavailable_keeps_prior_evidence_not_authority(self):
        from app.services.stepup_unified_manual_signals import unavailable
        prior={"manual_unified":{"report":{"positions":[{"key":"NSE:EXAMPLE"}],"received_at":"2026-12-14T10:00:00+05:30","recent_events":[]}}}
        result=unavailable(prior,"ADOPTED_FRAME_UNAVAILABLE")
        self.assertEqual(result["state"],"ADOPTED_FRAME_UNAVAILABLE")
        self.assertEqual(result["positions"],prior["manual_unified"]["report"]["positions"])
        self.assertFalse(result["live_execution"])
        self.assertNotIn("received_at",result)
