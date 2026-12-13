import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

P = Path(__file__).resolve().parents[1]/"scripts/replay-job.py"
spec = importlib.util.spec_from_file_location("replay_job", P)
job = importlib.util.module_from_spec(spec)
spec.loader.exec_module(job)

class ReplayJobTests(unittest.TestCase):
    def test_synthetic_six_checkpoints(self):
        data = job.synthetic_dataset()
        self.assertEqual(data["source"], "SYNTHETIC_TEST")
        self.assertEqual(len(data["contracts"])*len(job.POLICIES), 6)
        self.assertEqual(len(data["contracts"][0]["option_rows"]), 375)

    def test_approval_required_and_digest_bound(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            inp = job.private_dir(p/"inputs")
            raw = json.dumps({"source":"KITE_OBSERVED"}).encode()
            digest = hashlib.sha256(raw).hexdigest()
            d = inp/(digest+".json")
            d.write_bytes(raw)
            d.chmod(0o600)
            with self.assertRaises(FileNotFoundError):
                job.approved_dataset(p,digest)
            a = inp/(digest+".approval.json")
            a.write_text(json.dumps({"dataset_sha256":digest,"allow_remote_replay":True,
                                      "allow_aggregate_publication":False}))
            a.chmod(0o600)
            with self.assertRaises(ValueError):
                job.approved_dataset(p,digest)
            a.write_text(json.dumps({"dataset_sha256":digest,"allow_remote_replay":True,
                                      "allow_aggregate_publication":True}))
            self.assertEqual(job.approved_dataset(p,digest), raw)
            d.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                job.approved_dataset(p,digest)

    def test_aggregate_excludes_incomplete_and_symbols(self):
        rows=[]
        for policy in job.POLICIES:
            rows.extend([{"policy":policy,"contract":"PRIVATE","checkpoint":"0-"+policy,
                          "complete":True,"trade_count":2,"net_pnl_inr":-5.0},
                         {"policy":policy,"contract":"PRIVATE","checkpoint":"1-"+policy,
                          "complete":False,"trade_count":1,"net_pnl_inr":100.0}])
        report={"identity":{"source_classification":"KITE_OBSERVED","dataset_sha256":"a"*64,
                            "source_commit":"b"*40},"contracts":2,"omissions":["PRIVATE"],"results":rows,
                "research_only":True,"promotion_eligible":False,"live_trading_authorized":False,
                "portfolio_pnl_inr":None}
        result=job.aggregate(report,"KITE_OBSERVED","a"*64,"b"*40)
        self.assertNotIn("PRIVATE",json.dumps(result))
        self.assertIsNone(result["portfolio_pnl_inr"])
        self.assertEqual(result["policies"]["baseline"]["independent_closed_contract_net_sum_inr"],-5.0)
        self.assertEqual(result["policies"]["baseline"]["incomplete_contracts"],1)
        rows[0]["net_pnl_inr"]=float("inf")
        with self.assertRaises(ValueError):
            job.aggregate(report,"KITE_OBSERVED","a"*64,"b"*40)

if __name__ == "__main__":
    unittest.main()
