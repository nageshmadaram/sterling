"""Work-record unit and publication-boundary tests; standard library only."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('work_record', SCRIPTS / 'check_work_record.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
VALID = '''Todo ID: 5d2fa977dea0
User summary: Require reviewable explanations.
User detail: Check every PR description.
Why it matters: Users can verify shipped changes.
Verification: 1. Open KITE > To-do. 2. Find the saved item and its result.
Validation: Validator tests passed locally; UI check pending.
Delivery status: Local branch, not deployed.
'''
PENDING = VALID.replace('5d2fa977dea0', 'pending:cloud-navigation') + '''Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
'''
RECORD = {
    'id': 'pending:cloud-navigation', 'status': 'pending',
    'title': 'Unify navigation', 'branch': 'fix/cloud-navigation',
    'goal': 'Use one application sidebar', 'scope': 'Workspace and KITE navigation',
    'blocker': 'The configured operator runtime is not mounted in the cloud worker.',
    'plan': ['Integrate the existing workflow callbacks into one sidebar.'],
    'verification': ['Open KITE; expect one left navigation and working workspace links.'],
    'validation': ['Local unit checks passed; deployment has not been verified.'],
    'reconciliation': 'Find or create the live item, save this record and read it back when access returns.',
}


def document(record=None):
    return '# Pending tracking\n\n```sterling-work-record\n' + json.dumps(RECORD if record is None else record) + '\n```\n'


class MainlineMergeTests(unittest.TestCase):
    def test_two_parent_merge_checks_second_parent_message(self):
        from unittest.mock import patch
        sha = 'a'*40
        base = 'b'*40
        feature = 'c'*40
        result = [f'{sha} {base} {feature}\n', VALID]
        with patch.object(mod.subprocess, 'check_output', side_effect=result) as called:
            self.assertEqual(mod.mainline_commit_message(), VALID)
            self.assertEqual(called.call_args_list[1].args[0][-1], feature)

    def test_nonmerge_checks_own_message(self):
        from unittest.mock import patch
        sha='a'*40
        with patch.object(mod.subprocess, 'check_output', side_effect=[f'{sha} {'b'*40}\n', VALID]) as called:
            self.assertEqual(mod.mainline_commit_message(), VALID)
            self.assertEqual(called.call_args_list[1].args[0][-1], sha)

    def test_octopus_refused_before_message_lookup(self):
        from unittest.mock import patch
        with patch.object(mod.subprocess, 'check_output', return_value='a b c d\n') as called:
            with self.assertRaisesRegex(RuntimeError, 'Unexpected merge history'):
                mod.mainline_commit_message()
            self.assertEqual(called.call_count, 1)


class WorkRecordTests(unittest.TestCase):
    def test_accepts_complete_record(self):
        self.assertEqual(mod.validate(VALID), [])

    def test_rejects_missing_record(self):
        self.assertGreaterEqual(len(mod.validate('small fix')), 7)

    def test_rejects_missing_tracker_reference(self):
        self.assertTrue(mod.validate(VALID.replace('5d2fa977dea0', 'invented')))

    def test_rejects_truncated_release_fields(self):
        self.assertTrue(mod.validate(VALID.replace('Require reviewable explanations.', 'x' * 281)))

    def test_requires_numbered_verification(self):
        self.assertTrue(mod.validate(VALID.replace('Verification: 1.', 'Verification:')))

    def test_rejects_template_placeholders(self):
        self.assertTrue(mod.validate(VALID.replace('Users can verify shipped changes.', '<user benefit>')))

    def test_rejects_details_that_release_ui_would_drop(self):
        self.assertTrue(mod.validate(VALID + ('User detail: Extra change.\n' * 4)))

    def test_accepts_complete_pending_record_without_a_live_id(self):
        self.assertEqual(mod.validate(PENDING, document()), [])

    def test_pending_reference_cannot_pass_without_its_document(self):
        self.assertTrue(mod.validate(PENDING))

    def test_pending_reference_requires_unavailable_status_and_fixed_record_path(self):
        for field in ('Tracking status', 'Tracking record'):
            with self.subTest(field=field):
                body = '\n'.join(line for line in PENDING.splitlines() if not line.startswith(field + ':'))
                self.assertTrue(mod.validate(body, document()))
        self.assertTrue(mod.validate(PENDING.replace('unavailable', 'available'), document()))
        self.assertTrue(mod.validate(PENDING.replace(mod.PENDING_PATH, '../../other.md'), document()))

    def test_pending_reference_must_match_exactly_one_record(self):
        self.assertTrue(mod.validate(PENDING.replace('cloud-navigation', 'other-task'), document()))
        self.assertTrue(mod.validate(PENDING, document() + document()))
        self.assertTrue(mod.validate(PENDING, '# A prose-only note is not a durable work record.'))

    def test_pending_json_fails_closed(self):
        self.assertTrue(mod.validate(PENDING, '```sterling-work-record\n{"id":\n```\n'))
        self.assertTrue(mod.validate(PENDING, '```sterling-work-record\n[]\n```\n'))

    def test_pending_record_requires_full_goal_scope_blocker_and_reconciliation(self):
        for field in ('title', 'branch', 'goal', 'scope', 'blocker', 'reconciliation'):
            for bad in (None, '', '<fill in>', 'TBD'):
                with self.subTest(field=field, bad=bad):
                    record = dict(RECORD, **{field: bad})
                    self.assertTrue(mod.validate(PENDING, document(record)))

    def test_pending_record_requires_real_plan_verification_and_validation_entries(self):
        for field in ('plan', 'verification', 'validation'):
            for bad in (None, [], [''], ['<fill in>'], ['Passed', None], 'not a list'):
                with self.subTest(field=field, bad=bad):
                    self.assertTrue(mod.validate(PENDING, document(dict(RECORD, **{field: bad}))))

    def test_unavailable_record_cannot_fabricate_a_live_id_or_completion(self):
        for changes in ({'status': 'done'}, {'todo_id': '5d2fa977dea0'}, {'status': 'available'}):
            with self.subTest(changes=changes):
                self.assertTrue(mod.validate(PENDING, document(dict(RECORD, **changes))))

    def test_reconciliation_preserves_historical_reference_with_real_saved_id(self):
        record = dict(RECORD, status='reconciled', todo_id='5d2fa977dea0')
        self.assertEqual(mod.validate(PENDING, document(record)), [])
        record['todo_id'] = 'not-saved'
        self.assertTrue(mod.validate(PENDING, document(record)))
        del record['todo_id']
        self.assertTrue(mod.validate(PENDING, document(record)))

    def test_duplicate_or_unsafe_identifiers_do_not_bypass_validation(self):
        self.assertTrue(mod.validate(VALID + 'Todo ID: pending:cloud-navigation\n', document()))
        for reference in ('pending:', 'pending:../task', 'pending:<task>', 'pending:task/other'):
            with self.subTest(reference=reference):
                self.assertTrue(mod.validate(VALID.replace('5d2fa977dea0', reference), document()))

    def test_empty_field_cannot_consume_the_next_line(self):
        self.assertIn('Validation: requires a concrete value', mod.validate(VALID.replace('Validation: Validator tests passed locally; UI check pending.', 'Validation:')))

    def test_windows_newlines_and_trailing_whitespace_remain_valid(self):
        self.assertEqual(mod.validate(VALID.replace('\n', ' \r\n')), [])
        self.assertEqual(mod.validate(PENDING.replace('\n', '\r\n'), document().replace('\n', '\r\n')), [])

    def test_other_task_records_can_coexist(self):
        other = dict(RECORD, id='pending:other-task')
        self.assertEqual(mod.validate(PENDING, document(other) + document()), [])


class PublicationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sterling-work-record-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'scripts').mkdir()
        for name in ('check_work_record.py', 'install_work_record_hook.py'):
            shutil.copyfile(SCRIPTS / name, self.root / 'scripts' / name)
        shared = self.root / 'backend/app/services/work_record.py'
        shared.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPTS.parent / 'backend/app/services/work_record.py', shared)
        self.run_command('git', 'init', '-q', check=True)
        self.record = self.root / mod.PENDING_PATH
        self.record.parent.mkdir(parents=True)
        self.record.write_text(document())
        self.body = self.root / 'message.txt'
        self.body.write_text('fix: exercise publication boundary\n\n' + PENDING)

    def run_command(self, *args, check=False):
        return subprocess.run(args, cwd=self.root, text=True, capture_output=True, check=check)

    def checker(self, source):
        return self.run_command(sys.executable, str(self.root / 'scripts/check_work_record.py'),
                                '--file', str(self.body), '--tracking-source', source)

    def test_index_gate_rejects_unstaged_record_and_accepts_staged_record(self):
        self.assertEqual(self.checker('worktree').returncode, 0)
        self.assertNotEqual(self.checker('index').returncode, 0)
        self.run_command('git', 'add', mod.PENDING_PATH, check=True)
        self.assertEqual(self.checker('index').returncode, 0)
        self.record.write_text('The working copy has changed after staging.')
        self.assertNotEqual(self.checker('worktree').returncode, 0)
        self.assertEqual(self.checker('index').returncode, 0)

    def test_default_file_gate_never_accepts_an_unstaged_record(self):
        command = (sys.executable, str(self.root / 'scripts/check_work_record.py'), '--file', str(self.body))
        self.assertNotEqual(self.run_command(*command).returncode, 0)
        self.run_command('git', 'add', mod.PENDING_PATH, check=True)
        self.assertEqual(self.run_command(*command).returncode, 0)

    def test_installed_hook_and_head_gate_validate_the_published_snapshot(self):
        self.run_command(sys.executable, str(self.root / 'scripts/install_work_record_hook.py'), check=True)
        commit = ('git', '-c', 'user.name=Work record test', '-c', 'user.email=work-record@example.invalid',
                  'commit', '-q', '--allow-empty', '--file', str(self.body))
        rejected = self.run_command(*commit)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('Pending tracking record unavailable from index', rejected.stdout + rejected.stderr)
        self.run_command('git', 'add', mod.PENDING_PATH, check=True)
        self.run_command(*commit, check=True)
        self.assertEqual(self.checker('head').returncode, 0)
        self.record.unlink()
        self.run_command('git', 'add', '-u', check=True)
        self.assertNotEqual(self.checker('index').returncode, 0)
        self.assertEqual(self.checker('head').returncode, 0)

    def test_installer_preserves_unrelated_existing_hook(self):
        hook = self.root / '.git/hooks/commit-msg'
        hook.write_text('#!/bin/sh\n# user-owned hook\nexit 0\n')
        result = self.run_command(sys.executable, str(self.root / 'scripts/install_work_record_hook.py'))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(hook.read_text(), '#!/bin/sh\n# user-owned hook\nexit 0\n')

    def test_shared_hook_remains_compatible_with_older_worktree_validator(self):
        self.run_command(sys.executable, str(self.root / 'scripts/install_work_record_hook.py'), check=True)
        (self.root / 'scripts/check_work_record.py').write_text(
            'import argparse\np = argparse.ArgumentParser()\np.add_argument("--file", required=True)\np.parse_args()\n')
        result = self.run_command('sh', str(self.root / '.git/hooks/commit-msg'), str(self.body))
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
