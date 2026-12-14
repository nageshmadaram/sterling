import importlib.util
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('sync',Path(__file__).resolve().parents[1]/'sync_stepup_unified_research.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class TimerTests(TestCase):
    def test_only_actual_daily_capture_duplicates_are_selected(self):
        def output(*args):
            if 'list-unit-files' in args or 'list-timers' in args:
                return 'sterling-unified-research.timer sterling-unified-old-research.timer sterling-unified-adopted-X.timer sterling-unified-php-X.timer'
            return '/pin/scripts/run-stepup-unified-on-card.sh' if 'sterling-unified-old-research.service' in args else '/pin/scripts/observe_stepup_unified_adopted.py'
        with patch.object(m,'out',side_effect=output),patch.object(m,'active',return_value='inactive'):
            self.assertEqual(m.duplicate_capture_timers(),['sterling-unified-old-research.timer'])
    def test_running_duplicate_is_never_stopped(self):
        with patch.object(m,'out',side_effect=['sterling-unified-old.timer','', 'scripts.run_stepup_unified_daily']),patch.object(m,'active',return_value='active'):
            with self.assertRaisesRegex(ValueError,'not inactive'):
                m.duplicate_capture_timers()
