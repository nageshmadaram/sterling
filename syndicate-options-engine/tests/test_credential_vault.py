"""Offline unit tests for encrypted legacy broker vault; no Kite or network use."""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from credential_vault import (
    load_broker_credentials,
    save_broker_credentials,
    stage_plaintext_migration,
)


class CredentialVaultTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.base = Path(self.workspace.name)
        self.legacy = self.base / ".env.runtime"
        self.enc = self.base / ".env.runtime.enc"
        self.key = Fernet.generate_key().decode("ascii")
        self.other_key = Fernet.generate_key().decode("ascii")
        p = patch.dict(os.environ, {"SYNDICATE_CREDENTIAL_KEY": self.key})
        p.start()
        self.addCleanup(p.stop)
        self.values = {
            "KITE_API_KEY": "synthetic-test-key",
            "KITE_API_SECRET": "synthetic-test-secret",
            "KITE_ACCESS_TOKEN": "synthetic-test-token",
            "KITE_AUTH_MODE": "oauth",
        }

    def test_encrypted_roundtrip_and_private_permissions(self):
        self.assertEqual({}, load_broker_credentials(str(self.legacy)))
        save_broker_credentials(str(self.legacy), self.values)
        self.assertEqual(self.values, load_broker_credentials(str(self.legacy)))
        raw = self.enc.read_bytes()
        self.assertNotIn(b"synthetic-test-token", raw)
        self.assertEqual(stat.S_IMODE(self.enc.stat().st_mode), 0o600)
        self.assertFalse(self.legacy.exists())

    def test_updates_crypted_file_without_plaintext(self):
        save_broker_credentials(str(self.legacy), self.values)
        modified = {**self.values, "KITE_ACCESS_TOKEN": "replacement-test-token"}
        save_broker_credentials(str(self.legacy), modified)
        self.assertEqual(modified, load_broker_credentials(str(self.legacy)))
        self.assertNotIn(b"synthetic-test-token", self.enc.read_bytes())

    def test_missing_key_refuses_write(self):
        with patch.dict(os.environ, {"SYNDICATE_CREDENTIAL_KEY": ""}):
            with self.assertRaises(RuntimeError):
                save_broker_credentials(str(self.legacy), self.values)
        self.assertFalse(self.enc.exists())

    def test_invalid_key_refuses_write(self):
        with patch.dict(os.environ, {"SYNDICATE_CREDENTIAL_KEY": "invalid-short-key"}):
            with self.assertRaises(RuntimeError):
                save_broker_credentials(str(self.legacy), self.values)

    def test_wrong_key_does_not_decrypt(self):
        save_broker_credentials(str(self.legacy), self.values)
        with patch.dict(os.environ, {"SYNDICATE_CREDENTIAL_KEY": self.other_key}):
            with self.assertRaises(RuntimeError):
                load_broker_credentials(str(self.legacy))

    def test_wrong_key_update_refused_and_vault_preserved(self):
        save_broker_credentials(str(self.legacy), self.values)
        original = self.enc.read_bytes()
        with patch.dict(os.environ, {"SYNDICATE_CREDENTIAL_KEY": self.other_key}):
            with self.assertRaises(RuntimeError):
                save_broker_credentials(
                    str(self.legacy),
                    {**self.values, "KITE_ACCESS_TOKEN": "replacement-test-token"},
                )
        self.assertEqual(original, self.enc.read_bytes())
        self.assertEqual(self.values, load_broker_credentials(str(self.legacy)))

    def test_corrupt_vault_refuses_overwrite_and_preserves_evidence(self):
        save_broker_credentials(str(self.legacy), self.values)
        broken = bytearray(self.enc.read_bytes())
        broken[len(broken) // 2] ^= 1
        self.enc.write_bytes(broken)
        original = self.enc.read_bytes()
        with self.assertRaises(RuntimeError):
            save_broker_credentials(str(self.legacy), self.values)
        self.assertEqual(original, self.enc.read_bytes())

    def test_world_readable_existing_vault_refuses_overwrite(self):
        save_broker_credentials(str(self.legacy), self.values)
        original = self.enc.read_bytes()
        self.enc.chmod(0o644)
        with self.assertRaises(RuntimeError):
            save_broker_credentials(str(self.legacy), self.values)
        self.assertEqual(original, self.enc.read_bytes())

    def test_modified_ciphertext_refused(self):
        save_broker_credentials(str(self.legacy), self.values)
        data = bytearray(self.enc.read_bytes())
        data[len(data) // 2] ^= 1
        self.enc.write_bytes(data)
        with self.assertRaises(RuntimeError):
            load_broker_credentials(str(self.legacy))

    def test_forbidden_execution_or_operator_fields_refused(self):
        for key in ("PAPER_MODE", "SYNDICATE_OPERATOR_TOKEN", "STERLING_LIVE_EXECUTION"):
            with self.subTest(field=key):
                with self.assertRaises(RuntimeError):
                    save_broker_credentials(str(self.legacy), {key: "false"})
        self.assertFalse(self.enc.exists())

    def test_newline_secret_refused(self):
        with self.assertRaises(RuntimeError):
            save_broker_credentials(str(self.legacy), {"KITE_ACCESS_TOKEN": "x\nINJECTED=1"})

    def test_plaintext_file_blocks_save_and_load(self):
        self.legacy.write_text("KITE_API_KEY=synthetic-test-key\n", encoding="utf-8")
        self.legacy.chmod(0o600)
        with self.assertRaises(RuntimeError):
            load_broker_credentials(str(self.legacy))
        with self.assertRaises(RuntimeError):
            save_broker_credentials(str(self.legacy), self.values)
        self.assertFalse(self.enc.exists())
        self.assertTrue(self.legacy.exists())

    def test_explicit_migration_preserves_source_and_verifies_ciphertext(self):
        self.legacy.write_text(
            "KITE_API_KEY=synthetic-test-key\n"
            "KITE_ACCESS_TOKEN=synthetic-test-token\n"
            "PAPER_MODE=false\n"
            "SYNDICATE_OPERATOR_TOKEN=should-not-migrate\n",
            encoding="utf-8",
        )
        self.legacy.chmod(0o600)
        stage_plaintext_migration(str(self.legacy))
        self.assertTrue(self.legacy.exists(), "Migration must not delete plaintext automatically")
        self.assertNotIn(b"synthetic-test-token", self.enc.read_bytes())
        with self.assertRaises(RuntimeError):
            load_broker_credentials(str(self.legacy))
        # This is a disposable temp fixture only, not the operator's real data.
        self.legacy.unlink()
        self.assertEqual(
            {
                "KITE_API_KEY": "synthetic-test-key",
                "KITE_ACCESS_TOKEN": "synthetic-test-token",
            },
            load_broker_credentials(str(self.legacy)),
        )

    def test_legacy_world_readable_refused_without_side_effects(self):
        self.legacy.write_text("KITE_API_KEY=test\n", encoding="utf-8")
        self.legacy.chmod(0o644)
        with self.assertRaises(RuntimeError):
            stage_plaintext_migration(str(self.legacy))
        self.assertFalse(self.enc.exists())

    def test_symlink_vault_destination_refused(self):
        target = self.base / "other"
        target.write_bytes(b"untouched")
        self.enc.symlink_to(target)
        with self.assertRaises(RuntimeError):
            save_broker_credentials(str(self.legacy), self.values)
        self.assertEqual(b"untouched", target.read_bytes())

    def test_duplicate_migration_refused_without_overwrite(self):
        self.legacy.write_text("KITE_API_KEY=test\n", encoding="utf-8")
        self.legacy.chmod(0o600)
        stage_plaintext_migration(str(self.legacy))
        before = self.enc.read_bytes()
        with self.assertRaises(RuntimeError):
            stage_plaintext_migration(str(self.legacy))
        self.assertEqual(before, self.enc.read_bytes())


if __name__ == "__main__":
    unittest.main()
