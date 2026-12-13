"""Configuration and provenance invariants only; no invented market data."""
from copy import deepcopy
import unittest
from scripts.stepup_unified_batch import alternatives, plan_for, match_plan, OVERLAYS

class BatchInvariants(unittest.TestCase):
    def setUp(self):
        self.base={"limits":{"capital":1},"friction":{"slippage_bps":25}}
        self.overlays={name:{"explicit_schema_fixture":1} for name in OVERLAYS}
        self.plan=plan_for("2026-12-14","revision",self.base,self.overlays,"2026-12-13T14:00:00+05:30")
        self.manifest=dict(schema="stepup-unified-original-ticker-v1",day="2026-12-14",source_commit="revision",
                           settings=deepcopy(self.base),master_received="2026-12-14T09:10:00+05:30",live_execution=False)

    def test_isolated_settings(self):
        for name,alt in alternatives(self.base,self.overlays).items():
            self.assertEqual(alt["limits"],self.base["limits"])
            self.assertEqual(alt["friction"]["slippage_bps"],25)
            self.assertEqual(set(alt["friction"])-set(self.base["friction"]),{name})
        self.assertEqual(self.base["friction"],{"slippage_bps":25})

    def test_refuse_invalid_baseline_and_missing_overlay(self):
        with self.assertRaises(ValueError):
            alternatives({"friction":{OVERLAYS[0]:{}}},self.overlays)
        with self.assertRaises(ValueError):
            alternatives(self.base,{OVERLAYS[0]:{}})

    def test_capture_provenance(self):
        self.assertEqual(set(match_plan(self.plan,self.manifest)),set(OVERLAYS))
        for changed in ({"day":"2026-12-15"},{"source_commit":"other"},{"settings":{"friction":{}}},
                        {"master_received":"2026-12-13T13:00:00+05:30"},{"live_execution":True},
                        {"schema":"experimental"}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                match_plan(self.plan,{**self.manifest,**changed})

    def test_no_late_freeze(self):
        with self.assertRaises(ValueError):
            plan_for("2026-12-14","revision",self.base,self.overlays,"2026-12-14T09:10:00+05:30")
