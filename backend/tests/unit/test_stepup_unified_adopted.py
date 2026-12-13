"""Control/configuration invariants; no fabricated market observations."""
import unittest
from scripts.observe_stepup_unified_adopted import adopted_settings
from app.services.stepup_unified_attribution import OVERLAYS

class AdoptedObserverInvariants(unittest.TestCase):
    def setUp(self):
        self.base={"limits":{"capital":1},"friction":{"slippage_bps":25}}
        self.plan=dict(schema="stepup-unified-frozen-ablation-v1",day="2026-12-14",source_commit="pin",
                       frozen_at="2026-12-13T14:00:00+05:30",baseline=self.base,
                       overlays={k:{"fixture":1} for k in OVERLAYS},research_only=True,live_execution=False)
        self.manifest=dict(schema="stepup-unified-original-ticker-v1",day=self.plan["day"],source_commit="pin",
                           settings=self.base,master_received="2026-12-14T09:10:00+05:30",live_execution=False)
    def test_combined_only_in_adopted_settings(self):
        result=adopted_settings(self.plan,self.manifest)
        self.assertEqual(set(result["friction"]),OVERLAYS|{"slippage_bps"})
        self.assertEqual(self.base["friction"],{"slippage_bps":25})
        self.assertEqual(result["limits"],self.base["limits"])
    def test_reject_wrong_capture(self):
        for changed in ({"source_commit":"other"},{"live_execution":True},{"settings":{}},{"day":"2026-12-15"}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                adopted_settings(self.plan,{**self.manifest,**changed})
