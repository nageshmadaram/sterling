import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconcile_branch_patches import merge_bytes, combine_clean_results, hunk_key

class PatchReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.base = b"a\nb\nc\nd\ne\nf\ng\n"

    def test_canonical_and_independent_edit(self):
        ours = b"a\nnewer\nc\nd\ne\nf\ng\n"
        theirs = b"a\nb\nc\nd\ne\nindependent\ng\n"
        self.assertEqual(merge_bytes(ours, self.base, theirs),
            ("CLEAN", b"a\nnewer\nc\nd\ne\nindependent\ng\n"))

    def test_conflicting_older_edit_is_held(self):
        ours = b"a\nnewer\nc\nd\ne\nf\ng\n"
        theirs = b"a\nolder\nc\nd\ne\nf\ng\n"
        self.assertEqual(merge_bytes(ours, self.base, theirs),
                         ("OVERLAP_REVIEW", None))

    def test_existing_change_remains_present(self):
        ours = b"a\nnewer\nc\nd\ne\nindependent\ng\n"
        theirs = b"a\nnewer\nc\nd\ne\nf\ng\n"
        self.assertEqual(merge_bytes(ours, self.base, theirs), ("PRESENT", ours))

    def test_merge_compatible_variants(self):
        left = b"a\nleft\nc\nd\ne\nf\ng\n"
        right = b"a\nb\nc\nd\ne\nright\ng\n"
        self.assertEqual(combine_clean_results(self.base, [right, left, left]),
                         b"a\nleft\nc\nd\ne\nright\ng\n")

    def test_competing_variant_is_held(self):
        left = b"a\nleft\nc\nd\ne\nf\ng\n"
        right = b"a\nright\nc\nd\ne\nf\ng\n"
        self.assertIsNone(combine_clean_results(self.base, [left, right]))

    def test_binary_and_invalid_text_are_held(self):
        self.assertEqual(merge_bytes(self.base, self.base, b"x\0y"),
                         ("STRUCTURAL_REVIEW", None))
        self.assertEqual(merge_bytes(self.base, self.base, b"\xff"),
                         ("STRUCTURAL_REVIEW", None))

    def test_exact_change_key_is_not_timestamp_dependent(self):
        self.assertEqual(hunk_key("x", ("100644", "blob", "a"),
                                  ("100644", "blob", "b")),
                         ("x", ("100644", "blob", "a"), ("100644", "blob", "b")))

if __name__ == "__main__":
    unittest.main()
