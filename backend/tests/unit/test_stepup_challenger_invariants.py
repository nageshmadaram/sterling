"""Configuration/structural invariants only; no simulated market data or returns."""
import unittest

from app.services.stepup_unified_attribution import isolated_change
from app.services.stepup_unified_premium_entry import PremiumEntryBook
from app.services.stepup_unified_premium_trail import validate_config as validate_trail
from app.services.stepup_unified_target_extension import validate_config as validate_extension


class ChallengerInvariants(unittest.TestCase):
    def setUp(self):
        # Arbitrary configuration values test the schema, not strategy calibration.
        self.entry={"window_seconds":60,"min_span_seconds":15,"max_gap_seconds":20,
                    "min_samples":3,"min_move_fraction":0.01,"max_extension_fraction":0.1}
        self.trail={"activation_r":1,"min_distance_r":0.25,"max_distance_r":1,
                    "variation_multiplier":2,"min_changes":3,"max_gap_seconds":20}
        self.extension={"min_net_profit_r":1,"min_rising_changes":2,"max_gap_seconds":20,
                        "max_extension_seconds":60,"lock_profit_fraction":0.5}

    def test_explicit_entry_schema(self):
        self.assertEqual(PremiumEntryBook(self.entry).config,self.entry)
        for invalid in ({}, {**self.entry,"min_samples":True},
                        {**self.entry,"min_span_seconds":61},
                        {**self.entry,"min_move_fraction":float("nan")},
                        {**self.entry,"max_extension_fraction":0.005}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                PremiumEntryBook(invalid)

    def test_trailing_schema(self):
        self.assertEqual(validate_trail(self.trail),self.trail)
        for invalid in ({}, {**self.trail,"min_distance_r":2},
                        {**self.trail,"activation_r":0},
                        {**self.trail,"variation_multiplier":float("inf")},
                        {**self.trail,"min_changes":65}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_trail(invalid)

    def test_extension_schema(self):
        self.assertEqual(validate_extension(self.extension),self.extension)
        for invalid in ({}, {**self.extension,"max_extension_seconds":301},
                        {**self.extension,"lock_profit_fraction":1},
                        {**self.extension,"min_rising_changes":1},
                        {**self.extension,"max_gap_seconds":True}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_extension(invalid)

    def test_isolated_overlay_only(self):
        base={"limits":{"capital":1},"friction":{"slippage_bps":25},"label":"same"}
        for name,config in (("premium_entry_filter",self.entry),
                            ("premium_trailing",self.trail),
                            ("target_extension",self.extension)):
            alternate={**base,"friction":{**base["friction"],name:config}}
            self.assertEqual(isolated_change(base,alternate),name)
            self.assertIsNone(isolated_change(base,{**alternate,"label":"changed"}))
            self.assertIsNone(isolated_change(base,{**alternate,"limits":{"capital":2}}))
            self.assertIsNone(isolated_change(base,{**alternate,"friction":{
                **alternate["friction"],"slippage_bps":50}}))
        self.assertIsNone(isolated_change(base,base))
        self.assertIsNone(isolated_change(base,{**base,"friction":{**base["friction"],
            "premium_entry_filter":self.entry,"premium_trailing":self.trail}}))


if __name__ == "__main__":
    unittest.main()
