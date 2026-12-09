"""Isolation checks for the new collector and replay policy routing."""
import asyncio
from datetime import datetime

from app.engines.stepup import STEPUP_UNIVERSE_42
from scripts.capture_stepup_kite import capture_quotes
from scripts.evaluate_stepup_standalone import policies_for_input, POLICIES, REFERENCE_POLICIES


def test_kite_only_policies_never_select_reference():
    assert policies_for_input(False) == POLICIES
    selected = policies_for_input(True)
    assert len(selected) == 8
    assert not set(selected) & REFERENCE_POLICIES
    assert {"standalone_raw_5", "standalone_confirmed_5", "standalone_premium_5"} <= set(selected)


def test_kite_capture_preserves_missing_rows_and_receipt_order():
    class Client:
        async def get_quote(self, keys):
            assert keys == ["NSE:EXAMPLE"]
            return {"NSE:EXAMPLE": {"last_price": 100, "instrument_token": 123,
                                    "unrequested_field": "ignored"}}

    result = asyncio.run(capture_quotes(Client(), ["NSE:EXAMPLE"]))
    assert result["count"] == 1
    assert result["rows"] == {STEPUP_UNIVERSE_42[0]: {"last_price": 100, "instrument_token": 123}}
    assert result["options"] == {}
    assert datetime.fromisoformat(result["request_started"]) <= datetime.fromisoformat(result["response_received"])
