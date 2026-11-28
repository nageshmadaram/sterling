import importlib.util
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

path = Path(__file__).resolve().parents[1]
path = path / "sterling_storage_card.py"

spec = importlib.util.spec_from_file_location(
    "storage_helper", path
)

helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class StorageViewsTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        root = Path(self.tmp.name)

        self.expected = root / "production"
        self.view = root / "Code"
        self.original = self.expected / "Sterling"
        self.unknown = root / "unknown"

        for directory in (
            self.expected, self.view,
            self.original, self.unknown
        ):
            directory.mkdir(exist_ok=True)

        self.storage = object.__new__(helper.Storage)
        self.allowed = {self.view: self.original}

    def check(self, mounts, **kwargs):

        properties = {
            "MountPoints": [
                str(p).encode() + b"\0"
                for p in mounts
            ]
        }

        with patch.object(
            self.storage, "props",
            return_value=properties
        ):
            return self.storage.mounted(
                "test-device", False, **kwargs
            )

    def test_canonical_mount(self):
        self.assertEqual(
            self.check(
                [self.expected],
                expected=self.expected,
                views=self.allowed
            ),
            self.expected
        )

    def test_authorized_view(self):
        with patch.object(
            helper.subprocess, "run",
            return_value=SimpleNamespace(returncode=0)
        ), patch.object(
            helper.os.path, "samestat",
            return_value=True
        ):
            self.assertEqual(
                self.check(
                    [self.expected, self.view],
                    expected=self.expected,
                    views=self.allowed
                ),
                self.expected
            )

    def test_unknown_view_refused(self):
        with self.assertRaises(helper.StorageError):
            self.check(
                [self.expected, self.unknown],
                expected=self.expected,
                views=self.allowed
            )

    def test_missing_canonical_refused(self):
        with self.assertRaises(helper.StorageError):
            self.check(
                [self.view],
                expected=self.expected,
                views=self.allowed
            )

    def test_wrong_identity_refused(self):
        with patch.object(
            helper.subprocess, "run",
            return_value=SimpleNamespace(returncode=0)
        ), patch.object(
            helper.os.path, "samestat",
            return_value=False
        ):
            with self.assertRaises(helper.StorageError):
                self.check(
                    [self.expected, self.view],
                    expected=self.expected,
                    views=self.allowed
                )

    def test_unmounted_view_refused(self):
        with patch.object(
            helper.subprocess, "run",
            return_value=SimpleNamespace(returncode=1)
        ):
            with self.assertRaises(helper.StorageError):
                self.check(
                    [self.expected, self.view],
                    expected=self.expected,
                    views=self.allowed
                )

    def test_symlink_refused(self):
        self.view.rmdir()
        self.view.symlink_to(self.original)

        with self.assertRaises(helper.StorageError):
            self.check(
                [self.expected, self.view],
                expected=self.expected,
                views=self.allowed
            )

    def test_outer_mount_remains_strict(self):
        with self.assertRaises(helper.StorageError):
            self.check([self.expected, self.view])


if __name__ == "__main__":
    unittest.main()
