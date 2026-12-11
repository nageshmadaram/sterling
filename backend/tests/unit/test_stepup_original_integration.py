"""Structural checks only. No market prices or trading outcomes are fabricated."""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.stepup_next_dynamic_ticker import DynamicNextTickerBook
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
