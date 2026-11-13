"""Identity and fail-closed behavior of the credential-free Travis PR gate."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import travis_pr_gate as gate

MERGE = "a" * 40
BASE = "b" * 40
HEAD = "c" * 40
BODY = """ci: exercise the fallback gate

Todo ID: pending:travis-gate-test
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Validate the committed release evidence.
User detail: Require the real head commit and a complete durable record.
Why it matters: Incomplete evidence must fail.
Verification: 1. Check exact PR head and saved pending record.
Validation: Synthetic unit test.
Delivery status: Test only; no release.
"""
DOCUMENT = """# Pending records

```sterling-work-record
""" + json.dumps({
    "id": "pending:travis-gate-test", "status": "pending",
    "title": "CI check", "branch": "fix/test", "goal": "Validate commit",
    "scope": "Travis gate", "blocker": "Operator tracker unavailable",
    "plan": ["Verify merge ancestry"], "verification": ["Check exact SHA"],
    "validation": ["Synthetic unit test"], "reconciliation": "Save to live To-do and read it back",
}) + """
```
"""


def fake_git(*args):
    if args == ("rev-parse", "--verify", "HEAD"):
        return MERGE + "\n"
    if args == ("rev-list", "--parents", "-n", "1", "HEAD"):
        return f"{MERGE} {BASE} {HEAD}\n"
    if args == ("show", "-s", "--format=%B", HEAD):
        return BODY
    if args == ("show", f"HEAD:{gate.PENDING_PATH}"):
        return DOCUMENT
    raise AssertionError("Unexpected Git operation " + repr(args))


class TravisGateTests(unittest.TestCase):
    def test_pr_merge_checks_exact_second_parent(self):
        with patch.object(gate, "git", side_effect=fake_git):
            self.assertEqual(gate.reviewed_head({
                "TRAVIS_PULL_REQUEST": "539", "TRAVIS_PULL_REQUEST_SHA": HEAD,
            }), HEAD)

    def test_pr_does_not_accept_mismatching_head(self):
        with patch.object(gate, "git", side_effect=fake_git):
            with self.assertRaisesRegex(gate.GateError, "expected base"):
                gate.reviewed_head({
                    "TRAVIS_PULL_REQUEST": "539", "TRAVIS_PULL_REQUEST_SHA": "d" * 40,
                })

    def test_pr_missing_head_fails_closed(self):
        with patch.object(gate, "git", side_effect=fake_git):
            with self.assertRaisesRegex(gate.GateError, "head SHA"):
                gate.reviewed_head({"TRAVIS_PULL_REQUEST": "539"})

    def test_committed_pending_record_passes(self):
        with patch.object(gate, "git", side_effect=fake_git):
            self.assertEqual(gate.run({
                "TRAVIS_PULL_REQUEST": "539", "TRAVIS_PULL_REQUEST_SHA": HEAD,
            }), 0)

    def test_missing_pending_record_fails(self):
        def missing(*args):
            if args == ("show", f"HEAD:{gate.PENDING_PATH}"):
                return "# No saved record\n"
            return fake_git(*args)
        with patch.object(gate, "git", side_effect=missing):
            self.assertEqual(gate.run({
                "TRAVIS_PULL_REQUEST": "539", "TRAVIS_PULL_REQUEST_SHA": HEAD,
            }), 1)

    def test_mainline_merge_validates_second_parent_not_merge_wrapper(self):
        with patch.object(gate, "git", side_effect=fake_git):
            self.assertEqual(gate.reviewed_head({"TRAVIS_PULL_REQUEST": "false"}), HEAD)
            self.assertEqual(gate.run({"TRAVIS_PULL_REQUEST": "false"}), 0)

    def test_mainline_direct_commit_validates_checkout(self):
        def direct(*args):
            if args == ("rev-list", "--parents", "-n", "1", "HEAD"):
                return f"{MERGE} {BASE}\n"
            return fake_git(*args)
        with patch.object(gate, "git", side_effect=direct):
            self.assertEqual(gate.reviewed_head({"TRAVIS_PULL_REQUEST": "false"}), MERGE)

    def test_invalid_octopus_merge_fails_closed(self):
        def octopus(*args):
            if args == ("rev-list", "--parents", "-n", "1", "HEAD"):
                return f"{MERGE} {BASE} {HEAD} {'d'*40}\n"
            return fake_git(*args)
        with patch.object(gate, "git", side_effect=octopus):
            with self.assertRaisesRegex(gate.GateError, 'ancestry'):
                gate.reviewed_head({"TRAVIS_PULL_REQUEST": "false"})


if __name__ == "__main__":
    unittest.main()
