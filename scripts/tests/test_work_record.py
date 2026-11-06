import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('work_record', Path(__file__).parents[1] / 'check_work_record.py')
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

def test_accepts_complete_record():
    assert mod.validate(VALID) == []

def test_rejects_missing_record():
    assert len(mod.validate('small fix')) >= 7

def test_rejects_missing_tracker_reference():
    assert mod.validate(VALID.replace('5d2fa977dea0', 'invented'))

def test_rejects_truncated_release_fields():
    assert mod.validate(VALID.replace('Require reviewable explanations.', 'x' * 281))

def test_requires_numbered_verification():
    assert mod.validate(VALID.replace('Verification: 1.', 'Verification:'))


def test_rejects_template_placeholders():
    assert mod.validate(VALID.replace('Users can verify shipped changes.', '<user benefit>'))


def test_rejects_details_that_release_ui_would_drop():
    assert mod.validate(VALID + ('User detail: Extra change.\n' * 4))
