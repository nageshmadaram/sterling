"""Schema tests without broker dependencies."""
import importlib.util
from pathlib import Path
import unittest
from datetime import datetime, timedelta, timezone

path = Path(__file__).resolve().parents[1] / "scripts/offline_snapback_replay.py"
spec = importlib.util.spec_from_file_location("offline_snapback_replay", path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class OfflineDatasetTest(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 10, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30))).timestamp()
        self.rows = [[start + i * 60, 100, 101, 99, 100, 1] for i in range(375)]
        self.contract = {"underlying": "NIFTY", "option_symbol": "NIFTY26DEC25000CE",
                         "option_type": "CE", "lot_size": 65,
                         "underlying_rows": self.rows, "option_rows": [r[:] for r in self.rows]}
        self.data = {"schema": m.SCHEMA, "source": "SYNTHETIC_TEST",
                     "contracts": [self.contract], "omissions": []}

    def test_valid(self):
        self.assertEqual(m.validate_dataset(self.data), [self.contract])

    def test_gap(self):
        self.contract["option_rows"].pop(10)
        with self.assertRaises(ValueError):
            m.validate_dataset(self.data)

    def test_duplicate(self):
        self.data["contracts"].append(self.contract)
        with self.assertRaises(ValueError):
            m.validate_dataset(self.data)

    def test_nan(self):
        self.rows[1][2] = float("nan")
        with self.assertRaises(ValueError):
            m.validate_dataset(self.data)

    def test_side(self):
        self.contract["option_type"] = "PE"
        with self.assertRaises(ValueError):
            m.validate_dataset(self.data)

    def test_extra_secret_field(self):
        self.data["token"] = "invalid"
        with self.assertRaises(ValueError):
            m.validate_dataset(self.data)


if __name__ == "__main__":
    unittest.main()
