import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest

from app.engines.apex.market_data import prepare, quote_spot

NOW = datetime(2026,11,27,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))


def quote(token=1, stamp=NOW):
    return {"instrument_token":token,"timestamp":stamp.isoformat(),"last_price":101}


class Client:
    def __init__(self, payload=None):
        self.payload = {"NSE:ABC":quote()} if payload is None else payload
        self.calls = []

    async def get_apex_instrument_master(self, exchange):
        self.calls.append(exchange)
        if exchange == "NSE":
            return [{"exchange":"NSE","segment":"NSE","instrument_type":"EQ",
                     "tradingsymbol":"ABC","instrument_token":1}]
        return [{"exchange":"NFO","segment":"NFO-OPT","instrument_type":"CE",
                 "name":"ABC","lot_size":1000,"expiry":"2026-12-24"},
                {"exchange":"NFO","segment":"NFO-OPT","instrument_type":"CE",
                 "name":"NIFTY","lot_size":1000,"expiry":"2026-12-24"}]

    async def get_quote(self, keys):
        self.calls.append(keys)
        return self.payload


def run(client, **kwargs):
    return asyncio.run(prepare(client,session_date=NOW.date(),min_lot=1000,
                              clock=lambda:NOW,**kwargs))


def test_authenticated_preparation_reads_both_masters_and_stock_quote():
    c = Client()
    result = run(c)
    assert c.calls == ["NSE","NFO",["NSE:ABC"]]
    assert result["spots"] == {"ABC":"101"}
    assert result["master_date"] == "2026-11-27"


@pytest.mark.parametrize("row",[
    quote(token=2),quote(stamp=NOW-timedelta(seconds=31)),
    quote(stamp=NOW+timedelta(seconds=1)),None])
def test_missing_mismatched_stale_or_future_quotes_fail_closed(row):
    with pytest.raises(ValueError):
        run(Client({"NSE:ABC":row}))


def test_oldest_timestamp_is_used_and_naive_exchange_time_is_ist():
    p,t = quote_spot({"instrument_token":1,"timestamp":"2026-11-27 09:59:50",
                     "last_price":101},1,NOW,30)
    assert p == "101"
    assert t == NOW-timedelta(seconds=10)


def test_unknown_explicit_stock_filter_fails_closed():
    with pytest.raises(ValueError):
        run(Client(),stocks=["NIFTY"])


def test_expiry_horizon_excludes_ineligible_stocks_before_quote_request():
    c = Client()
    with pytest.raises(ValueError, match="^no eligible listed stock options$"):
        run(c, max_dte=7)
    assert c.calls == ["NSE","NFO"]


@pytest.mark.parametrize("price", [None, "bad", "NaN", "Infinity", -1, 0])
def test_invalid_reference_price_is_rejected(price):
    row = quote()
    row["last_price"] = price
    with pytest.raises(ValueError, match="invalid Apex spot price"):
        run(Client({"NSE:ABC":row}))


def test_signal_discovery_skips_stale_stock_without_fabricating_quote():
    class TwoStocks(Client):
        async def get_apex_instrument_master(self, exchange):
            rows = await super().get_apex_instrument_master(exchange)
            if exchange == "NSE":
                return rows + [{"exchange":"NSE","segment":"NSE","instrument_type":"EQ",
                               "tradingsymbol":"XYZ","instrument_token":2}]
            return rows + [{"exchange":"NFO","segment":"NFO-OPT","instrument_type":"PE",
                           "name":"XYZ","lot_size":1000,"expiry":"2026-12-24"}]
    result = run(TwoStocks({"NSE:ABC":quote(),
                            "NSE:XYZ":quote(token=2,stamp=NOW-timedelta(seconds=31))}),
                 allow_partial=True)
    assert result["spots"] == {"ABC":"101"}
    assert result["reference_stocks"] == 1
    assert result["requested_reference_stocks"] == 2
