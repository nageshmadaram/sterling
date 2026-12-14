import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('pressure',Path(__file__).resolve().parents[1]/'check_storage_pressure.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class PressureTests(TestCase):
    def test_low_root_is_visible_without_deletion(self):
        with patch.object(m.shutil,'disk_usage',side_effect=[SimpleNamespace(free=1),SimpleNamespace(free=10**10)]), patch.object(Path,'is_mount',return_value=True):
            r=m.inspect(Path('/'),Path('/card'))
        self.assertFalse(r['ready']);self.assertFalse(r['volumes']['root']['ready'])
        self.assertFalse(r['automatic_deletion'])
    def test_unmounted_card_never_counts_root_as_card_space(self):
        with patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=10**10)) as usage, patch.object(Path,'is_mount',return_value=False):
            r=m.inspect(Path('/'),Path('/card'))
        self.assertIsNone(r['volumes']['card']['free_bytes']);self.assertFalse(r['ready'])
        self.assertEqual(usage.call_count,1)
