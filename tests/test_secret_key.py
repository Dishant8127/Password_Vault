"""Tests for the Secret Key feature: format/parse, local storage, KDF mixing,
end-to-end enable + unlock, backup round-trip, and proof that a stolen DB/backup
alone (no Secret Key) can no longer even be attacked."""
import json
import os
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import MagicMock, patch

from core import backup, database, secretkey
from core.crypto import (
    SecretKeyRequired, build_fernet, decrypt_entry, default_kdf_params, derive_key,
    normalize_kdf_params,
)
from core.rekey import enable_secret_key, upgrade_kdf_if_needed
from test_security_controls import IsolatedVaultTest


class FormatTests(unittest.TestCase):
    def test_round_trip_and_checksum(self):
        for _ in range(50):
            secret = secretkey.generate_secret()
            text = secretkey.format_secret(secret)
            self.assertTrue(text.startswith("PV1-"))
            self.assertEqual(secretkey.parse_secret(text), secret)
            # forgiving of case / spacing
            self.assertEqual(secretkey.parse_secret(text.lower().replace("-", " ")), secret)

    def test_typo_is_rejected(self):
        text = secretkey.format_secret(secretkey.generate_secret())
        chars = list(text)
        # flip a character in the body (not a dash) to something different
        for i, ch in enumerate(chars):
            if ch.isalnum():
                chars[i] = "A" if ch != "A" else "B"
                break
        with self.assertRaises(secretkey.SecretKeyError):
            secretkey.parse_secret("".join(chars))

    def test_garbage_input_is_rejected(self):
        for bad in ["", "not-a-key", "PV1-0000", "PV1-" + "O" * 32]:
            with self.assertRaises(secretkey.SecretKeyError):
                secretkey.parse_secret(bad)

    def test_no_two_secrets_collide_in_a_decent_sample(self):
        seen = {secretkey.generate_secret() for _ in range(2000)}
        self.assertEqual(len(seen), 2000)


class LocalStorageTests(IsolatedVaultTest):
    def test_save_load_delete_round_trip(self):
        self.assertIsNone(secretkey.load_local_secret())
        secret = secretkey.generate_secret()
        secretkey.save_local_secret(secret)
        self.assertEqual(secretkey.load_local_secret(), secret)
        secretkey.delete_local_secret()
        self.assertIsNone(secretkey.load_local_secret())

    def test_corrupted_file_is_treated_as_missing_not_crashing(self):
        secretkey.save_local_secret(secretkey.generate_secret())
        with open(secretkey.secret_path(), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertIsNone(secretkey.load_local_secret())

    def test_tampered_checksum_is_rejected(self):
        secret = secretkey.generate_secret()
        secretkey.save_local_secret(secret)
        with open(secretkey.secret_path(), encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["check"] = "ZZ"
        with open(secretkey.secret_path(), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        self.assertIsNone(secretkey.load_local_secret())

    def test_stage_commit_and_discard(self):
        a, b = secretkey.generate_secret(), secretkey.generate_secret()
        secretkey.save_local_secret(a)
        secretkey.stage_local_secret(b)
        self.assertEqual(secretkey.load_local_secret(), a)      # staged file is not active yet
        secretkey.commit_staged_secret()
        self.assertEqual(secretkey.load_local_secret(), b)

        secretkey.stage_local_secret(a)
        secretkey.discard_staged_secret()
        self.assertEqual(secretkey.load_local_secret(), b)      # discard leaves the active key alone

    def test_file_is_not_world_readable_on_posix(self):
        if os.name == "nt":
            self.skipTest("POSIX permission check")
        secretkey.save_local_secret(secretkey.generate_secret())
        mode = os.stat(secretkey.secret_path()).st_mode & 0o777
        self.assertEqual(mode & 0o077, 0, oct(mode))


class KdfMixingTests(unittest.TestCase):
    def test_secret_key_changes_the_derived_key(self):
        salt = b"s" * 16
        params = default_kdf_params()
        k_plain = derive_key("correct horse", salt, params=params)   # sk not requested -> no secret needed
        params_sk = dict(params, sk=1)
        k1 = derive_key("correct horse", salt, params=params_sk, secret=b"1" * 16)
        k2 = derive_key("correct horse", salt, params=params_sk, secret=b"2" * 16)
        self.assertNotEqual(k1, k2)
        self.assertNotEqual(k1, k_plain)
        self.assertEqual(k1, derive_key("correct horse", salt, params=params_sk, secret=b"1" * 16))

    def test_missing_secret_raises_specific_error(self):
        params_sk = dict(default_kdf_params(), sk=1)
        with self.assertRaises(SecretKeyRequired):
            derive_key("correct horse", b"s" * 16, params=params_sk)

    def test_unexpected_secret_is_rejected(self):
        params = default_kdf_params()
        with self.assertRaises(ValueError):
            derive_key("correct horse", b"s" * 16, params=params, secret=b"1" * 16)

    def test_sk_flag_is_validated_like_other_params(self):
        normalize_kdf_params({"kdf": "argon2id", "m": 65536, "t": 3, "p": 4, "sk": 1})
        normalize_kdf_params({"kdf": "pbkdf2", "i": 600_000, "sk": 1})


class EndToEndSecretKeyTests(IsolatedVaultTest):
    def test_enable_then_wrong_or_missing_secret_cannot_open_the_vault(self):
        database.init_verifier(self.fernet)
        eid = database.add_entry_db(self.fernet, {"service": "Bank", "login": "me", "password": "p4ss"})
        secret = secretkey.generate_secret()
        new_f = enable_secret_key(
            self.master_password, self.fernet, self.db_path, database.get_kdf_params(),
            database.load_salt(), secret)
        self.assertTrue(database.vault_uses_secret_key())
        self.assertEqual(decrypt_entry(new_f, database.fetch_all_entries()[0][2])["password"], "p4ss")
        self.assertEqual(secretkey.load_local_secret(), secret)   # staged key committed

        params = database.get_kdf_params()
        salt = database.load_salt()
        # correct password, NO secret (simulates a stolen vault.db alone)
        with self.assertRaises(SecretKeyRequired):
            derive_key(self.master_password, salt, params=params)
        # correct password, WRONG secret (simulates a guessed/incorrect kit)
        wrong_key = build_fernet(derive_key(self.master_password, salt, params=params,
                                            secret=secretkey.generate_secret()))
        with self.assertRaises(Exception):
            decrypt_entry(wrong_key, database.fetch_all_entries()[0][2])
        # correct password + correct secret
        right_key = build_fernet(derive_key(self.master_password, salt, params=params, secret=secret))
        self.assertEqual(decrypt_entry(right_key, database.fetch_all_entries()[0][2])["password"], "p4ss")

    def test_enable_is_atomic_on_failure(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE password_history SET password_enc = ?", (b"corrupt",))
            conn.commit()
            database.save_password_history(self.fernet, 1, "hist")
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE password_history SET password_enc = X'00'")
            conn.commit()
        params_before, salt_before = database.get_kdf_params(), database.load_salt()
        with self.assertRaises(Exception):
            enable_secret_key(self.master_password, self.fernet, self.db_path, params_before,
                              salt_before, secretkey.generate_secret())
        self.assertEqual(database.get_kdf_params(), params_before)
        self.assertEqual(database.load_salt(), salt_before)
        self.assertFalse(database.vault_uses_secret_key())
        self.assertIsNone(secretkey.load_local_secret())          # staged key discarded, nothing committed
        self.assertEqual(decrypt_entry(self.fernet, database.fetch_all_entries()[0][2])["password"], "x")

    def test_password_rotation_keeps_the_secret_key(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        secret = secretkey.generate_secret()
        f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                 database.get_kdf_params(), database.load_salt(), secret)

        from gui import auth_controller
        from unittest.mock import MagicMock
        controller = MagicMock(fernet=f_sk, fake_mode=False)
        with (patch.object(auth_controller, "MasterPasswordDialog") as Dlg,
              patch.object(auth_controller, "show_toast"),
              patch.object(auth_controller, "auto_export_backup"),
              patch.object(auth_controller, "rotate_backups"),
              patch.object(auth_controller, "set_force_reset_flag")):
            new_pw = "A Brand New Phrase 991#"
            Dlg.side_effect = lambda *a, **k: type("D", (), {"result": self.master_password if Dlg.call_count == 1 else new_pw})()
            auth_controller.change_master_password(None, f_sk, controller)
        self.assertTrue(database.vault_uses_secret_key())
        new_f = controller.fernet
        new_params, new_salt = database.get_kdf_params(), database.load_salt()
        key = derive_key(new_pw, new_salt, params=new_params, secret=secretkey.load_local_secret())
        self.assertEqual(build_fernet(key).decrypt(new_f.encrypt(b"x")), b"x")
        self.assertEqual(decrypt_entry(new_f, database.fetch_all_entries()[0][2])["password"], "x")

    def test_rotation_without_local_secret_refuses_and_changes_nothing(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "A", "password": "x"})
        secret = secretkey.generate_secret()
        f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                 database.get_kdf_params(), database.load_salt(), secret)
        secretkey.delete_local_secret()                  # simulate a device without the kit
        params_before, salt_before = database.get_kdf_params(), database.load_salt()

        from gui import auth_controller
        from unittest.mock import MagicMock
        controller = MagicMock(fernet=f_sk, fake_mode=False)
        with (patch.object(auth_controller, "MasterPasswordDialog") as Dlg,
              patch.object(auth_controller, "show_toast") as toast):
            Dlg.side_effect = lambda *a, **k: type("D", (), {"result": self.master_password if Dlg.call_count == 1 else "Another Phrase 55#"})()
            auth_controller.change_master_password(None, f_sk, controller)
        self.assertEqual(database.get_kdf_params(), params_before)
        self.assertEqual(database.load_salt(), salt_before)
        self.assertTrue(toast.called)

    def test_silent_kdf_upgrade_preserves_an_existing_secret_key_flag(self):
        # A PBKDF2 vault that (hypothetically) already had sk=1 must stay sk=1 after the
        # automatic Argon2id upgrade, and must refuse to upgrade without the secret.
        database.init_verifier(self.fernet)
        database.set_kdf_params({"kdf": "pbkdf2", "i": 200_000, "sk": 1})
        secret = secretkey.generate_secret()
        f, upgraded = upgrade_kdf_if_needed(
            self.master_password, self.fernet, self.db_path,
            database.get_kdf_params(), database.load_salt(), secret=None)
        self.assertFalse(upgraded)                       # no secret supplied -> refuses, not crash

        f2, upgraded2 = upgrade_kdf_if_needed(
            self.master_password, self.fernet, self.db_path,
            database.get_kdf_params(), database.load_salt(), secret=secret)
        self.assertTrue(upgraded2)
        self.assertEqual(database.get_kdf_params()["kdf"], "argon2id")
        self.assertTrue(database.get_kdf_params()["sk"])


class BackupRoundTripTests(IsolatedVaultTest):
    def test_backup_header_flags_sk_and_restore_needs_it(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "password": "p4ss"})
        secret = secretkey.generate_secret()
        f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                 database.get_kdf_params(), database.load_salt(), secret)
        path = backup.auto_export_backup(f_sk, out_dir=self.temp_dir.name + "/bk")
        header = json.loads(open(path, "rb").read().decode())
        self.assertTrue(header["kdf"].get("sk"))

        secretkey.delete_local_secret()                  # different machine, no local cache
        with self.assertRaises(SecretKeyRequired):
            backup.restore_from_vault(self.master_password, path, clear_existing=False)

        # with the Emergency Kit key supplied explicitly, restore succeeds
        backup.restore_from_vault(self.master_password, path, clear_existing=False, secret_key=secret)
        self.assertEqual(secretkey.load_local_secret(), secret)    # cached locally after a successful restore

    def test_stolen_backup_alone_cannot_even_attempt_a_guess(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "password": "p4ss"})
        secret = secretkey.generate_secret()
        f_sk = enable_secret_key(self.master_password, self.fernet, self.db_path,
                                 database.get_kdf_params(), database.load_salt(), secret)
        path = backup.auto_export_backup(f_sk, out_dir=self.temp_dir.name + "/bk")
        raw = open(path, "rb").read()
        self.assertNotIn(secretkey.format_secret(secret).encode(), raw)
        header = json.loads(raw.decode())
        secretkey.delete_local_secret()                  # attacker's copy of the file has no local cache
        # an attacker with ONLY this file (correct password guess included) is refused
        with self.assertRaises(SecretKeyRequired):
            backup.restore_from_vault(self.master_password, path)

    def test_tampered_sk_flag_in_backup_header_does_not_bypass_protection(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "password": "p4ss"})
        secret = secretkey.generate_secret()
        enable_secret_key(self.master_password, self.fernet, self.db_path,
                          database.get_kdf_params(), database.load_salt(), secret)
        path = backup.auto_export_backup(database.fetch_all_entries and build_fernet(
            derive_key(self.master_password, database.load_salt(), params=database.get_kdf_params(),
                      secret=secret)), out_dir=self.temp_dir.name + "/bk")
        header = json.loads(open(path, "rb").read().decode())
        header["kdf"]["sk"] = 0                            # attacker strips the flag
        open(path, "wb").write(json.dumps(header).encode())
        secretkey.delete_local_secret()
        # restore now "succeeds" at the KDF step but yields the WRONG key (sk not mixed in),
        # so ciphertext does not decrypt and restore_from_vault raises instead of importing junk.
        with self.assertRaises(Exception):
            backup.restore_from_vault(self.master_password, path, clear_existing=False)


if __name__ == "__main__":
    unittest.main()


class EnableFlowRuntimeTests(IsolatedVaultTest):
    """Runs the real enable_secret_key_flow() (only the Qt dialogs are replaced)."""

    def test_flow_switches_every_screen_to_the_new_key_and_new_entries_stay_readable(self):
        from types import SimpleNamespace
        from gui import secret_key_ui
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Bank", "login": "me", "password": "p4ss"})
        view_a, view_b = SimpleNamespace(fernet=self.fernet), SimpleNamespace(fernet=self.fernet)
        controller = MagicMock(fernet=self.fernet, fake_mode=False)
        controller.findChildren.return_value = [view_a, view_b, SimpleNamespace(no_key=1)]

        with patch.object(secret_key_ui, "ask_string", return_value=self.master_password), \
             patch("gui.auth_controller._verify_entered_master_password", return_value=True), \
             patch.object(secret_key_ui, "ask_yesno", return_value=True), \
             patch.object(secret_key_ui, "_show_kit", return_value=True), \
             patch.object(secret_key_ui, "show_info") as info, \
             patch.object(secret_key_ui, "show_error") as err, \
             patch.object(secret_key_ui, "DB_FILE", self.db_path), \
             patch("core.backup.auto_export_backup"), \
             patch("gui.backup_cleanup.offer_stale_backup_cleanup"):
            secret_key_ui.enable_secret_key_flow(controller)

        err.assert_not_called()
        info.assert_called()
        self.assertTrue(database.vault_uses_secret_key())
        new_f = controller.fernet
        self.assertIsNot(new_f, self.fernet)
        self.assertIs(view_a.fernet, new_f)          # every screen switched together
        self.assertIs(view_b.fernet, new_f)
        # an entry added through a screen AFTER the switch must be readable with the vault key
        eid = database.add_entry_db(view_a.fernet, {"service": "New", "password": "after"})
        params, salt = database.get_kdf_params(), database.load_salt()
        key = build_fernet(derive_key(self.master_password, salt, params=params,
                                      secret=secretkey.load_local_secret()))
        rows = {r[0]: r for r in database.fetch_all_entries()}
        self.assertEqual(decrypt_entry(key, rows[eid][2])["password"], "after")

    def test_cancelled_kit_changes_nothing(self):
        from gui import secret_key_ui
        controller = MagicMock(fernet=self.fernet, fake_mode=False)
        with patch.object(secret_key_ui, "ask_string", return_value=self.master_password), \
             patch("gui.auth_controller._verify_entered_master_password", return_value=True), \
             patch.object(secret_key_ui, "ask_yesno", return_value=True), \
             patch.object(secret_key_ui, "_show_kit", return_value=False), \
             patch.object(secret_key_ui, "show_warning"):
            secret_key_ui.enable_secret_key_flow(controller)
        self.assertFalse(database.vault_uses_secret_key())
        self.assertIs(controller.fernet, self.fernet)
