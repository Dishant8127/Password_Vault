"""Round-2 tests: memory-hard KDF + silent upgrade, decoy/backup isolation,
password-history cleanup, metadata cache and an end-to-end vault lifecycle."""
import json
import sqlite3
import unittest
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.fernet import Fernet

from core import backup, database, decoy
from core.crypto import (
    build_fernet, decrypt_entry, default_kdf_params, derive_key, encrypt_entry,
    kdf_is_current, normalize_kdf_params,
)
from core.rekey import upgrade_kdf_if_needed
from gui import auth_controller
from test_security_controls import IsolatedVaultTest


class KdfParameterTests(unittest.TestCase):
    def test_argon2id_is_deterministic_and_parameter_bound(self):
        salt = b"s" * 16
        p = default_kdf_params()
        k1 = derive_key("correct horse", salt, params=p)
        self.assertEqual(k1, derive_key("correct horse", salt, params=p))
        self.assertNotEqual(k1, derive_key("correct horse!", salt, params=p))
        self.assertNotEqual(k1, derive_key("correct horse", b"t" * 16, params=p))
        self.assertNotEqual(k1, derive_key("correct horse", salt, 200_000))
        Fernet(k1)                                    # valid Fernet key

    def test_header_parameters_are_validated(self):
        for bad in [
            {"kdf": "argon2id", "m": 10 ** 9, "t": 3, "p": 4},      # RAM exhaustion
            {"kdf": "argon2id", "m": 1024, "t": 3, "p": 4},         # below OWASP minimum
            {"kdf": "argon2id", "m": 65536, "t": 0, "p": 4},
            {"kdf": "argon2id", "m": 65536, "t": 3, "p": 99},
            {"kdf": "pbkdf2", "i": 10},
            {"kdf": "md5", "i": 1_000_000},
            "argon2id", None, {"m": 65536},
        ]:
            with self.assertRaises(ValueError, msg=bad):
                normalize_kdf_params(bad)
        self.assertTrue(kdf_is_current(default_kdf_params()))
        self.assertFalse(kdf_is_current({"kdf": "pbkdf2", "i": 600_000}))
        self.assertFalse(kdf_is_current({"kdf": "argon2id", "m": 19456, "t": 2, "p": 1}))


class SilentUpgradeTests(IsolatedVaultTest):
    def _populate_legacy_vault(self):
        database.init_verifier(self.fernet)
        self.entry_id = database.add_entry_db(
            self.fernet, {"service": "Bank", "login": "me", "password": "p4ss-one"})
        database.save_password_history(self.fernet, self.entry_id, "older-password")
        database.save_security_value("otp_secret", encrypt_entry(self.fernet, {"otp_secret": "ABCDEF"}))
        fake_f = decoy.build_decoy_fernet("fake_vault", self.salt)
        database.ensure_fake_vault_seeded(fake_f)

    def test_legacy_vault_is_rekeyed_to_argon2id_without_data_loss(self):
        self._populate_legacy_vault()
        old_salt = database.load_salt()
        params = database.get_kdf_params()
        self.assertEqual(params["kdf"], "pbkdf2")

        new_f, upgraded = upgrade_kdf_if_needed(
            self.master_password, self.fernet, self.db_path, params, old_salt)
        self.assertTrue(upgraded)
        self.assertNotEqual(database.load_salt(), old_salt)
        self.assertTrue(kdf_is_current(database.get_kdf_params()))

        # everything still opens with the SAME master password on the new KDF
        key = derive_key(self.master_password, database.load_salt(), params=database.get_kdf_params())
        self.assertEqual(key, derive_key(self.master_password, database.load_salt(), params=default_kdf_params()))
        row = database.fetch_all_entries()[0]
        self.assertEqual(decrypt_entry(new_f, row[2])["password"], "p4ss-one")
        self.assertEqual(database.get_password_history(new_f, self.entry_id)[0]["password"], "older-password")
        self.assertEqual(decrypt_entry(new_f, database.load_security_value("otp_secret"))["otp_secret"], "ABCDEF")
        fake_new = decoy.build_decoy_fernet("fake_vault", database.load_salt())
        self.assertTrue(database.fetch_all_entries(fake=True))
        for r in database.fetch_all_entries(fake=True):
            decrypt_entry(fake_new, r[2])
        # the old key can no longer open the vault
        with self.assertRaises(Exception):
            decrypt_entry(self.fernet, row[2])
        # idempotent
        again, upgraded_again = upgrade_kdf_if_needed(
            self.master_password, new_f, self.db_path, database.get_kdf_params(), database.load_salt())
        self.assertFalse(upgraded_again)
        self.assertIs(again, new_f)

    def test_failed_upgrade_changes_nothing(self):
        self._populate_legacy_vault()
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE password_history SET password_enc = ?", (b"corrupt-token",))
            conn.commit()
        salt_before, params_before = database.load_salt(), database.get_kdf_params()
        messages = []
        f, upgraded = upgrade_kdf_if_needed(
            self.master_password, self.fernet, self.db_path, params_before, salt_before, log=messages.append)
        self.assertFalse(upgraded)
        self.assertIs(f, self.fernet)
        self.assertEqual(database.load_salt(), salt_before)
        self.assertEqual(database.get_kdf_params(), params_before)
        self.assertEqual(decrypt_entry(self.fernet, database.fetch_all_entries()[0][2])["password"], "p4ss-one")
        self.assertTrue(messages)


class Argon2BackupTests(IsolatedVaultTest):
    def _argon_vault(self):
        database.set_kdf_params(default_kdf_params())
        database.rotate_salt = None
        f = build_fernet(derive_key(self.master_password, database.load_salt(), params=database.get_kdf_params()))
        database.init_verifier(f)
        database.add_entry_db(f, {"service": "Mail", "login": "me", "password": "argon-pass"})
        return f

    def test_backup_header_carries_kdf_and_round_trips(self):
        f = self._argon_vault()
        out = self.temp_dir.name + "/bk"
        path = backup.auto_export_backup(f, out_dir=out)
        header = json.loads(open(path, "rb").read().decode())
        self.assertEqual(header["kdf"], default_kdf_params())
        self.assertNotIn("kdf_iterations", header)
        backup.restore_from_vault(self.master_password, path, clear_existing=False)
        self.assertEqual(database.get_kdf_params(), default_kdf_params())

    def test_legacy_pbkdf2_backups_keep_the_old_header(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Old", "password": "x"})
        path = backup.auto_export_backup(self.fernet, out_dir=self.temp_dir.name + "/bk")
        header = json.loads(open(path, "rb").read().decode())
        self.assertNotIn("kdf", header)
        self.assertEqual(header["kdf_iterations"], 200_000)
        backup.restore_from_vault(self.master_password, path, clear_existing=False)

    def test_tampered_backup_kdf_header_is_rejected(self):
        f = self._argon_vault()
        path = backup.auto_export_backup(f, out_dir=self.temp_dir.name + "/bk")
        header = json.loads(open(path, "rb").read().decode())
        header["kdf"]["m"] = 10 ** 9
        open(path, "wb").write(json.dumps(header).encode())
        with self.assertRaises(ValueError):
            backup.restore_from_vault(self.master_password, path)


class DecoyIsolationTests(IsolatedVaultTest):
    def test_decoy_session_cannot_overwrite_or_export_real_backups(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "password": "real"})
        out = self.temp_dir.name + "/bk"
        good = backup.auto_export_backup(self.fernet, out_dir=out)
        before = open(good, "rb").read()
        fake_f = decoy.build_decoy_fernet("fake_vault", self.salt)
        with self.assertRaises(PermissionError):
            backup.auto_export_backup(fake_f, out_dir=out)
        with self.assertRaises(PermissionError):
            backup.export_encrypted_file(fake_f, self.temp_dir.name + "/x.vault")
        with self.assertRaises(PermissionError):
            backup.import_encrypted_file(fake_f, good, backup_password=self.master_password)
        self.assertEqual(open(good, "rb").read(), before)
        backup.restore_from_vault(self.master_password, good, clear_existing=False)


class PasswordHistoryCleanupTests(IsolatedVaultTest):
    def _history_rows(self, entry_id):
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute("SELECT COUNT(*) FROM password_history WHERE entry_id=?", (entry_id,)).fetchone()[0]

    def test_permanent_delete_removes_old_passwords(self):
        eid = database.add_entry_db(self.fernet, {"service": "Mail", "password": "new"})
        database.save_password_history(self.fernet, eid, "old-1")
        self.assertEqual(self._history_rows(eid), 1)
        database.hard_delete_entry_db(eid)
        self.assertEqual(self._history_rows(eid), 0)

    def test_auto_purge_removes_history_of_expired_entries(self):
        eid = database.add_entry_db(self.fernet, {"service": "Mail", "password": "new"})
        database.save_password_history(self.fernet, eid, "old-1")
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE entries SET is_deleted=1, updated_at='2020-01-01T00:00:00+00:00' WHERE id=?", (eid,))
            conn.commit()
        self.assertEqual(database.auto_purge_expired_deleted(days=30), 1)
        self.assertEqual(self._history_rows(eid), 0)


class EndToEndLifecycleTests(IsolatedVaultTest):
    """New vault -> entries -> backup -> password change -> old backup restore."""

    def test_full_lifecycle_on_argon2id(self):
        database.set_kdf_params(default_kdf_params())
        pw1 = "First Master Phrase 7731!"
        f1 = build_fernet(derive_key(pw1, database.load_salt(), params=database.get_kdf_params()))
        database.init_verifier(f1)
        eid = database.add_entry_db(f1, {"service": "Bank", "login": "me", "password": "bank-pw", "notes": "n"})
        database.save_password_history(f1, eid, "bank-old")
        backup1 = backup.auto_export_backup(f1, out_dir=self.temp_dir.name + "/bk")

        class Dialog:
            calls = 0
            def __init__(self, *a, **k):
                Dialog.calls += 1
                self.result = pw1 if Dialog.calls == 1 else "Second Master Phrase 5519#"

        controller = SimpleNamespace(fernet=f1, fake_mode=False)
        with (patch.object(auth_controller, "MasterPasswordDialog", Dialog),
              patch.object(auth_controller, "show_toast"),
              patch.object(auth_controller, "auto_export_backup"),
              patch.object(auth_controller, "rotate_backups"),
              patch.object(auth_controller, "set_force_reset_flag")):
            auth_controller.change_master_password(None, f1, controller)
        f2 = controller.fernet
        self.assertIsNot(f2, f1)
        self.assertTrue(auth_controller._verify_entered_master_password("Second Master Phrase 5519#"))
        self.assertFalse(auth_controller._verify_entered_master_password(pw1))
        self.assertTrue(kdf_is_current(database.get_kdf_params()))
        self.assertEqual(decrypt_entry(f2, database.fetch_all_entries()[0][2])["password"], "bank-pw")
        self.assertEqual(database.get_password_history(f2, eid)[0]["password"], "bank-old")

        # the pre-change backup still restores with the OLD password (documented behaviour)
        backup.restore_from_vault(pw1, backup1, clear_existing=True)
        f_back = build_fernet(derive_key(pw1, database.load_salt(), params=database.get_kdf_params()))
        self.assertEqual(decrypt_entry(f_back, database.fetch_all_entries()[0][2])["password"], "bank-pw")


if __name__ == "__main__":
    unittest.main()
