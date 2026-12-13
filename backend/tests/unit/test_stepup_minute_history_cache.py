import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services import stepup_minute_history_cache as cache


class MinuteCacheTests(unittest.TestCase):
    def test_no_card_configuration_no_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(cache.Path, "home", return_value=Path(directory)), patch.object(cache, "running_sha", return_value="a" * 40):
                self.assertFalse(cache.save("a" * 24, "2026-12-10", ["X"], {"X": []}))
                self.assertIsNone(cache.load("a" * 24, "2026-12-10", ["X"]))
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_complete_cache_roundtrip_and_revision_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            marker = root / ".config/sterling/storage-card.json"
            marker.parent.mkdir(parents=True)
            marker.write_text("{}")
            state = root / "data"
            scope, day = "b" * 24, "2026-12-10"
            records = {"X": [{"status": "HISTORICAL", "evidence_kind": "MINUTE_CLOSE_PROXY",
                               "replayed": True, "data_eligible": False,
                               "qualified_at": day + "T09:20:00+05:30"}], "Y": []}
            with patch.object(cache.Path, "home", return_value=root), \
                 patch.object(cache.storage, "_verify_card_path"), \
                 patch.object(cache.storage, "state_path", return_value=state), \
                 patch.object(cache.storage, "MIN_FREE", 0), \
                 patch.object(cache, "running_sha", return_value="a" * 40) as revision:
                self.assertFalse(cache.save(scope, day, ["X", "Y"], {"X": []}))
                self.assertTrue(cache.save(scope, day, ["X", "Y"], records))
                self.assertEqual(cache.load(scope, day, ["X", "Y"]), records)
                self.assertIsNone(cache.load("c" * 24, day, ["X", "Y"]))
                self.assertIsNone(cache.load(scope, day, ["X"]))
                revision.return_value = "b" * 40
                self.assertIsNone(cache.load(scope, day, ["X", "Y"]))
