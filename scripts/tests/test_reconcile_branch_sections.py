import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "reconcile_branch_sections",
    Path(__file__).resolve().parents[1] / "reconcile_branch_sections.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

class SectionReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.path = "frontend/src/Example.ts"
        self.file = self.repo / self.path
        self.file.parent.mkdir(parents=True)
        self.base = self.commit("a\nb\nc\nd\ne\n", "baseline")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *args],
            stderr=subprocess.STDOUT, text=True).strip()

    def commit(self, text, message):
        self.file.write_text(text)
        self.git("add", "--", self.path)
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def test_overlapping_older_section_requires_review(self):
        newer = self.commit("a\nnewer\nc\nd\ne\n", "canonical change")
        self.git("checkout", "-q", "--detach", self.base)
        older = self.commit("a\nolder\nc\nd\ne\n", "older branch")
        self.assertEqual(M.overlap_paths(self.repo, self.base,
            newer, older, {self.path}), [self.path])

    def test_independent_sections_are_retained(self):
        newer = self.commit("a\nnewer\nc\nd\ne\n", "canonical change")
        self.git("checkout", "-q", "--detach", self.base)
        other = self.commit("a\nb\nc\nd\nindependent\n", "separate fix")
        self.assertEqual(M.overlap_paths(self.repo, self.base,
            newer, other, {self.path}), [])
        tree = self.git("merge-tree", "--write-tree", newer, other).splitlines()[0]
        self.assertEqual(self.git("show", tree+":"+self.path),
                         "a\nnewer\nc\nd\nindependent")

    def test_identical_implementation_is_not_a_conflict(self):
        newer = self.commit("a\nsame\nc\nd\ne\n", "first implementation")
        self.git("checkout", "-q", "--detach", self.base)
        other = self.commit("a\nsame\nc\nd\ne\n", "other history")
        self.assertEqual(M.overlap_paths(self.repo, self.base,
            newer, other, {self.path}), [])

    def test_scope_is_fail_closed(self):
        self.assertTrue(M.ordinary_source(self.repo, self.base, self.path))
        self.assertFalse(M.ordinary_source(self.repo, self.base, "frontend/src/Missing.ts"))
        self.assertFalse(M.ordinary_source(self.repo, self.base, "backend/app/main.py"))
        self.assertFalse(M.ordinary_source(self.repo, self.base, "frontend/src/auth/Login.tsx"))

    def test_insertions_at_same_boundary_require_review(self):
        self.assertTrue(M.overlaps((5, 0), (5, 0)))
        self.assertFalse(M.overlaps((2, 1), (5, 1)))

if __name__ == "__main__":
    unittest.main()
