"""Fail-closed evidence validation at the entry risk and broker master boundaries."""
import sqlite3
from types import SimpleNamespace

import pytest

from app.services import live_minimum_gate as risk
from app.services.exchanges.kite.instruments import InstrumentCache


@pytest.mark.parametrize("row", [
    {"net_quantity": 0.9, "average_cost": 100},
    {"net_quantity": 10.9, "average_cost": 100},
    {"net_quantity": True, "average_cost": 100},
    {"net_quantity": "10", "average_cost": 100},
    {"net_quantity": 0, "reconciliation_required": 1},
    {"net_quantity": 0, "reconciliation_required": "unknown"},
    {"average_cost": 100},
    {"net_quantity": 10, "average_cost": 0},
    {"net_quantity": 10, "average_cost": True},
    {"net_quantity": 10, "average_cost": float("inf")},
    {"net_quantity": 10, "average_cost": float("nan")},
    {"net_quantity": 10, "average_cost": 1e308},
])
def test_malformed_inventory_is_unknown_exposure(row):
    assert risk.open_gross_exposure([row]) is None


def test_gross_exposure_counts_both_sides_and_preserves_flat_inventory():
    assert risk.open_gross_exposure([]) == 0
    assert risk.open_gross_exposure([{"net_quantity": 0, "average_cost": 0}]) == 0
    assert risk.open_gross_exposure([
        {"net_quantity": 10, "average_cost": 100, "reconciliation_required": 0},
        {"net_quantity": -5, "average_cost": 200, "reconciliation_required": False},
    ]) == 2_000


def test_sqlite_integer_affinity_does_not_make_fractional_quantity_authoritative():
    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("CREATE TABLE inventory(net_quantity INTEGER, average_cost REAL)")
        connection.execute("INSERT INTO inventory VALUES (0.9, 100)")
        row = dict(connection.execute("SELECT * FROM inventory").fetchone())
    assert risk.open_gross_exposure([row]) is None


class LotLookup:
    def __init__(self, size):
        self.size = size

    async def instrument_lot_sizes(self, keys):
        return {keys[0]: self.size}


@pytest.mark.asyncio
@pytest.mark.parametrize(("declared", "held", "broker", "expected"), [
    ({}, [], 65, 65),
    ({"lot_size": None}, [{"symbol": "OPT", "exchange": "NFO", "reconciliation_required": 0, "lot_size": 0}], 65, 65),
    ({"lot_size": 65}, [{"symbol": "OPT", "exchange": "NFO", "reconciliation_required": 0, "lot_size": 65}], 65, 65),
    ({"lot_size": 65}, [], "65.0", 65),
    ({"lot_size": 65}, [], 65.9, None),
    ({}, [], True, None),
    ({}, [], 0, None),
    ({"lot_size": 65.9}, [], 65, None),
    ({"lot_size": False}, [], 65, None),
    ({"lot_size": 0}, [], 65, None),
    ({"lot_size": "bad"}, [{"symbol": "OPT", "exchange": "NFO", "reconciliation_required": 0, "lot_size": 65}], 65, None),
    ({}, [{"symbol": "OPT", "lot_size": "bad"}], 65, None),
    ({}, [{"symbol": "OPT", "lot_size": 65, "exchange": "BFO"}], 65, None),
    ({}, [{"symbol": "OPT", "lot_size": 60}], 65, None),
])
async def test_lot_evidence_distinguishes_absence_and_malformed_values(declared, held, broker, expected):
    request = SimpleNamespace(payload=declared, exchange="NFO", symbol="OPT")
    assert await risk._lot_size(request, held, LotLookup(broker)) == expected


@pytest.mark.asyncio
async def test_invalid_csv_lots_are_not_rewritten_as_executable_sizes():
    async def fetch(_exchange):
        return (
            "tradingsymbol,lot_size\nVALID,65\nWHOLE_DECIMAL,75.0\n"
            "FRACTIONAL,65.9\nEMPTY,\nZERO,0\nMALFORMED,bad\n"
        )

    cache = InstrumentCache(fetch)
    names = ["VALID", "WHOLE_DECIMAL", "FRACTIONAL", "EMPTY", "ZERO", "MALFORMED"]
    result = await cache.lot_sizes([f"NFO:{name}" for name in names])
    assert result == {"NFO:VALID": 65, "NFO:WHOLE_DECIMAL": 75}
