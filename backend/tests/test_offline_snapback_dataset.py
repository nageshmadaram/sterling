"""Schema tests without broker dependencies."""
import importlib.util
from pathlib import Path
import unittest
from datetime import datetime, timedelta, timezone
import pytest

path = Path(__file__).resolve().parents[1] / "scripts/offline_snapback_replay.py"
spec = importlib.util.spec_from_file_location("offline_snapback_replay", path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_checkpoint_capacity_failure_preserves_existing_file(tmp_path,monkeypatch):
    from app.core import storage_capacity
    path=tmp_path/'checkpoint.json'
    path.write_text('preserve earlier evidence')
    def refuse(*args,**kwargs): raise RuntimeError('STORAGE_CAPACITY')
    monkeypatch.setattr(storage_capacity,'require_capacity',refuse)
    with pytest.raises(RuntimeError,match='STORAGE_CAPACITY'):
        m.atomic_json(path,{'new':'result'})
    assert path.read_text()=='preserve earlier evidence'
    assert not list(tmp_path.glob('.pending-*'))


def test_explicit_research_settings_remain_offline_and_bound_costs(tmp_path):
    import json
    path=tmp_path/'settings.json'
    path.write_text(json.dumps({'capital_inr':100000,'scalp_fixed_cost_inr':80}))
    cfg=m.research_config(path)
    assert cfg.auto_execute is False and cfg.hedge_mode=='none'
    assert cfg.capital_inr==100000 and cfg.scalp_fixed_cost_inr==80


@pytest.mark.parametrize('payload',[
    {'auto_execute':True},{'account_id':'other-account'},
    {'capital_inr':True},{'scalp_fixed_cost_inr':float('nan')},
])
def test_research_configuration_rejects_authority_and_invalid_values(tmp_path,payload):
    import json
    path=tmp_path/'settings.json';path.write_text(json.dumps(payload))
    with pytest.raises(ValueError):m.research_config(path)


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
