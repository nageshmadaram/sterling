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
