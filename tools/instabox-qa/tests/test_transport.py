import hashlib
import importlib.util
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
import io

path = Path(__file__).resolve().parents[1] / "scripts/run-snapback.py"
spec = importlib.util.spec_from_file_location("transport", path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.digest = "b" * 64
        self.identity = {"source_commit": self.sha, "dataset_sha256": self.digest}
        self.folder = hashlib.sha256(json.dumps(self.identity, sort_keys=True).encode()).hexdigest()
        self.name = self.folder + "/0000-baseline.json"
        self.raw = json.dumps({"key": {"identity": self.identity, "index": 0,
            "candidate": "baseline"}, "result": {}}).encode()

    def test_identity(self):
        m.validate_member(self.name, self.raw, self.sha, self.digest)

    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            m.validate_member(self.name, self.raw, "c" * 40, self.digest)

    def test_traversal(self):
        with self.assertRaises(ValueError):
            m.validate_member("../" + self.name, self.raw, self.sha, self.digest)

    def test_wrong_checkpoint_name(self):
        with self.assertRaises(ValueError):
            m.validate_member(self.folder + "/0001-baseline.json", self.raw, self.sha, self.digest)

    def test_symlink_archive(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.tar"
            with tarfile.open(path, "w") as archive:
                item = tarfile.TarInfo(self.name)
                item.type = tarfile.SYMTYPE
                item.linkname = "/etc/passwd"
                archive.addfile(item)
            with self.assertRaises(ValueError):
                list(m.archive_members(path, self.sha, self.digest))

    def test_restore_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "good.tar"
            with tarfile.open(path, "w") as archive:
                item = tarfile.TarInfo(self.name)
                item.size = len(self.raw)
                archive.addfile(item, io.BytesIO(self.raw))
            results = Path(d) / "results"
            m.restore_archive(path, results, self.sha, self.digest)
            self.assertEqual((results / self.name).read_bytes(), self.raw)
            (results / self.name).write_bytes(b"conflict")
            with self.assertRaises(ValueError):
                m.restore_archive(path, results, self.sha, self.digest)


    def test_final_summary_requires_both_policies(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "incomplete.tar"
            summary = {"identity": self.identity, "contracts": 1,
                       "results": [], "research_only": True,
                       "promotion_eligible": False, "live_trading_authorized": False,
                       "portfolio_pnl_inr": None}
            raw = json.dumps(summary).encode()
            with tarfile.open(path, "w") as archive:
                item = tarfile.TarInfo(self.folder + "/summary.json")
                item.size = len(raw)
                archive.addfile(item, io.BytesIO(raw))
            with self.assertRaises(RuntimeError):
                m.verify_final_summary(path, self.sha, self.digest)


if __name__ == "__main__":
    unittest.main()
