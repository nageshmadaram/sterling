import sys
from pathlib import Path
import subprocess
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconcile_canonical_history import history_witnesses, historical_variant

class CanonicalHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-qb", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.f = self.repo / "Example.ts"
        self.f.write_text("base\n")
        self.git("add", "Example.ts")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "old-fix")
        self.f.write_text("fixed\n")
        self.git("commit", "-qam", "fix")
        self.source = self.git("rev-parse", "HEAD")
        self.oid = self.git("rev-parse", "HEAD:Example.ts")
        self.git("checkout", "-q", "main")
        self.git("merge", "--no-ff", "-qm", "integrate fix", "old-fix")
        self.witness = self.git("rev-parse", "HEAD")
        self.f.write_text("newer valid implementation\n")
        self.git("commit", "-qam", "improve")
        self.head = self.git("rev-parse", "HEAD")
        self.key = ("Example.ts", "100644", self.oid)
        raw = subprocess.check_output(["git", "-C", str(self.repo),
            "log", "--first-parent", "--format=COMMIT:%H", "--raw",
            "--no-abbrev", "--no-renames", "-z", self.head])
        self.witnesses = history_witnesses(raw, {self.key})
        self.variant = {"new": ["100644", "blob", self.oid],
                        "sources": [self.source], "ancestors": [self.base]}

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *args], text=True,
            stderr=subprocess.STDOUT).strip()

    def ancestor(self, a, b):
        return subprocess.run(["git", "-C", str(self.repo), "merge-base",
            "--is-ancestor", a, b], capture_output=True).returncode == 0

    def decision(self, variant=None, allowed=None, path="Example.ts"):
        return historical_variant(path,
            self.variant if variant is None else variant,
            self.witnesses, self.ancestor,
            {self.source} if allowed is None else allowed)

    def test_first_parent_merge_witness(self):
        self.assertEqual(self.witnesses[self.key], self.witness)
        self.assertEqual(self.decision(), self.witness)

    def test_no_pre_fork_reversion_assumption(self):
        self.assertIsNone(self.decision({**self.variant, "ancestors": [self.head]}))

    def test_all_forks_must_be_covered(self):
        self.assertIsNone(self.decision({**self.variant, "ancestors": [self.base, self.head]}))

    def test_local_only_is_held(self):
        self.assertIsNone(self.decision(allowed=set()))

    def test_path_identity_required(self):
        self.assertIsNone(self.decision(path="Other.ts"))

    def test_deletion_or_mode_change_is_held(self):
        self.assertIsNone(self.decision({**self.variant, "new": None}))
        self.assertIsNone(self.decision({**self.variant, "new": ["100755", "blob", self.oid]}))

if __name__ == "__main__":
    unittest.main()
