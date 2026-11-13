"""Static, offline contract tests for operator-only maintenance script.

These deliberately do NOT imply a live backup, broker, build or deployment passed.
"""
from pathlib import Path
import re
import subprocess

SCRIPT=Path(__file__).resolve().parents[1]/'recover_frozen_identity_and_deploy.sh'


def test_shell_syntax():
    assert subprocess.run(['bash','-n',str(SCRIPT)],capture_output=True).returncode == 0


def test_reviewed_target_and_public_ui_are_pinned_and_forward_only():
    text=SCRIPT.read_text()
    assert 'TARGET=cda0ee8da2b768a7874e4a0a8f7caa7d27146c72' in text
    assert 'PUBLIC=ca2098cd95601a402bebb12292644f029884dd80' in text
    assert 'BASE=56e9300fa23a6b33861dcb99431a8c5e3cf7f077' in text
    assert 'git merge-base --is-ancestor "$BASE" "$TARGET"' in text
    assert 'git merge --ff-only "$TARGET"' in text
    assert not re.search(r'git (?:reset --hard|push --force)|safe off|STERLING_LIVE_EXECUTION=(?:true|1)',text)


def test_release_failure_is_fail_closed_and_precedes_restart():
    s=SCRIPT.read_text()
    gates=['./scripts/sterlingctl freeze','./scripts/sterlingctl verify',
           './scripts/sterlingctl backup','./scripts/sterlingctl restore-check',
           './scripts/sterlingctl maintenance-check',
           'systemctl --user restart sterling-backend.service',
           'bash scripts/deploy_presentation.sh']
    positions=[s.index(t) for t in gates]
    assert positions == sorted(positions)
    assert 'safe_mode_active' in s and "'HALTED'" in s
    assert '[[ "$RUNNING" == "$BASE" ]]' in s
    assert 'FREEZE_PHASE=old' in s and 'FREEZE_PHASE=new' in s
    assert 'original failed full backup' not in s or 'OLD_BACKUP' in s
    assert 'sha256sum -c ORIGINAL.sha256 --quiet' in s


def test_storage_and_restore_protection():
    text=SCRIPT.read_text()
    assert 'NEEDED=$((3*OLD_SIZE+2147483648))' in text
    assert 'findmnt -no FSTYPE' in text
    assert 'prove_restore(p)' in text
    assert 'ST ERLING' not in text
    assert 'rm -rf --one-file-system -- "$RESTORE_DIR"' in text
    assert '[[ "$RESTORE_DIR" == "$BACKUP_ROOT"/.sterling-maintenance-tmp/maintenance-*' in text
