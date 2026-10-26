"""TOTP replay protection, neutral decoy table names, stale-backup cleanup, Secret Key nudge."""
import os
import sqlite3
import time
import unittest
from contextlib import closing
from unittest.mock import MagicMock, patch

from core import backup, database, decoy
from core.otp import generate_otp_secret, get_totp, totp_matched_step
from gui import secret_key_ui
from test_security_controls import IsolatedVaultTest


class TotpReplayTests(IsolatedVaultTest):
    T0 = 1_900_000_000  # arbitrary fixed "now"

    def _at(self, t):
        return patch("time.time", return_value=float(t))

    def test_a_code_is_accepted_once_only(self):
        secret = generate_otp_secret()
        with self._at(self.T0):
            code = get_totp(secret).at(self.T0)
            self.assertTrue(database.verify_and_track_otp(secret, code))
            self.assertFalse(database.verify_and_track_otp(secret, code))      # replay
        with self._at(self.T0 + 10):                                           # still inside the window
            self.assertFalse(database.verify_and_track_otp(secret, code))

    def test_next_step_code_works_and_older_codes_stay_dead(self):
        secret = generate_otp_secret()
        old = get_totp(secret).at(self.T0)
        with self._at(self.T0):
            self.assertTrue(database.verify_and_track_otp(secret, old))
        new = get_totp(secret).at(self.T0 + 60)
        with self._at(self.T0 + 60):
            self.assertTrue(database.verify_and_track_otp(secret, new))
        with self._at(self.T0 + 60):
            # the previous step is still inside +/-1 window of the verifier but must stay rejected
            prev = get_totp(secret).at(self.T0 + 30)
            self.assertFalse(database.verify_and_track_otp(secret, prev))

    def test_wrong_and_malformed_codes_do_not_consume_anything(self):
        secret = generate_otp_secret()
        with self._at(self.T0):
            for bad in ["000000", "", "abcdef", "12345", None, "1234567"]:
                self.assertFalse(database.verify_and_track_otp(secret, bad))
            self.assertEqual(database.get_otp_last_step(), 0)
            self.assertTrue(database.verify_and_track_otp(secret, get_totp(secret).at(self.T0)))

    def test_clear_resets_the_window(self):
        secret = generate_otp_secret()
        with self._at(self.T0):
            code = get_totp(secret).at(self.T0)
            self.assertTrue(database.verify_and_track_otp(secret, code))
            database.clear_otp_last_step()
            self.assertTrue(database.verify_and_track_otp(secret, code))

    def test_matched_step_is_the_absolute_time_step(self):
        secret = generate_otp_secret()
        with self._at(self.T0):
            for offset in (-1, 0, 1):
                code = get_totp(secret).at(self.T0, offset)
                self.assertEqual(totp_matched_step(secret, code), self.T0 // 30 + offset)
            self.assertIsNone(totp_matched_step(secret, get_totp(secret).at(self.T0, 3)))


class DecoyTableNameTests(IsolatedVaultTest):
    def _tables(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def test_new_databases_use_neutral_names(self):
        names = self._tables()
        self.assertFalse({n for n in names if "fake" in n or "decoy" in n})
        self.assertTrue({"entries_aux", "auth_aux", "access_aux"} <= names)

    def test_legacy_databases_are_migrated_with_data_intact(self):
        fake_f = decoy.build_decoy_fernet("fake_vault", self.salt)
        database.ensure_fake_vault_seeded(fake_f)
        before = [decoy_row[0] for decoy_row in database.fetch_all_entries(fake=True)]
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("ALTER TABLE entries_aux RENAME TO fake_entries")
            conn.execute("ALTER TABLE auth_aux RENAME TO decoy_passwords")
            conn.execute("ALTER TABLE access_aux RENAME TO decoy_access_log")
            conn.commit()
        database.init_db()
        names = self._tables()
        self.assertFalse({n for n in names if "fake" in n or "decoy" in n})
        after = [r[0] for r in database.fetch_all_entries(fake=True)]
        self.assertEqual(before, after)
        self.assertTrue(before)


class StaleBackupCleanupTests(IsolatedVaultTest):
    def test_only_non_rolling_vault_files_are_listed_and_deleted(self):
        d = self.temp_dir.name + "/bk"
        os.makedirs(d)
        for name in ["Password_vault.vault", "Password_vault.vault.sha256",
                     "old1.vault", "old1.vault.sha256", "old2.vault", "notes.txt"]:
            open(os.path.join(d, name), "w").write("x")
        stale = backup.list_stale_backups(d)
        self.assertEqual([os.path.basename(p) for p in stale], ["old1.vault", "old2.vault"])
        self.assertEqual(backup.delete_backup_files(stale), 2)
        left = sorted(os.listdir(d))
        self.assertEqual(left, ["Password_vault.vault", "Password_vault.vault.sha256", "notes.txt"])

    def test_missing_folder_is_not_an_error(self):
        self.assertEqual(backup.list_stale_backups(self.temp_dir.name + "/nope"), [])


class SecretKeyNudgeTests(IsolatedVaultTest):
    def _ctrl(self, fake=False):
        return MagicMock(fake_mode=fake, fernet=self.fernet)

    def test_declining_snoozes_for_a_week(self):
        with patch.object(secret_key_ui, "ask_yesno", return_value=False) as ask, \
             patch.object(secret_key_ui, "enable_secret_key_flow") as flow:
            self.assertFalse(secret_key_ui.maybe_suggest_secret_key(self._ctrl()))
            self.assertEqual(ask.call_count, 1)
            self.assertFalse(secret_key_ui.maybe_suggest_secret_key(self._ctrl()))   # snoozed
            self.assertEqual(ask.call_count, 1)
            flow.assert_not_called()
        until = float(database.get_meta_value("sk_nudge_snooze_until"))
        self.assertGreater(until, time.time() + 6 * 86400)

    def test_force_overrides_snooze_and_accepting_starts_the_flow(self):
        database.set_meta_value("sk_nudge_snooze_until", time.time() + 99999)
        with patch.object(secret_key_ui, "ask_yesno", return_value=True) as ask, \
             patch.object(secret_key_ui, "enable_secret_key_flow") as flow:
            self.assertTrue(secret_key_ui.maybe_suggest_secret_key(self._ctrl(), force=True))
            flow.assert_called_once()
            self.assertEqual(ask.call_count, 1)

    def test_never_shown_in_decoy_mode_or_when_already_enabled(self):
        with patch.object(secret_key_ui, "ask_yesno") as ask:
            self.assertFalse(secret_key_ui.maybe_suggest_secret_key(self._ctrl(fake=True), force=True))
            database.set_kdf_params({"kdf": "argon2id", "m": 65536, "t": 3, "p": 4, "sk": 1})
            self.assertFalse(secret_key_ui.maybe_suggest_secret_key(self._ctrl(), force=True))
            ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class BackupFormatCompatibilityTests(IsolatedVaultTest):
    """Table names changed; the encrypted backup FILE FORMAT must not."""

    def _payload(self, path, fernet):
        import base64, json
        wrapper = json.loads(open(path, "rb").read().decode())
        token = base64.b64decode(wrapper["token_b64"])
        return json.loads(fernet.decrypt(token).decode())

    def test_backups_keep_the_legacy_decoy_keys_and_round_trip_decoy_data(self):
        database.init_verifier(self.fernet)
        database.add_entry_db(self.fernet, {"service": "Real", "password": "p"})
        fake_f = decoy.build_decoy_fernet("fake_vault", self.salt)
        database.ensure_fake_vault_seeded(fake_f)
        path = backup.auto_export_backup(self.fernet, out_dir=self.temp_dir.name + "/bk")
        sec = self._payload(path, self.fernet)["security_export"]
        self.assertIn("fake_entries", sec)
        self.assertNotIn("entries_aux", sec)
        self.assertTrue(sec["fake_entries"])

        # wipe the decoy vault, restore, decoy entries are back under the NEW table name
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("DELETE FROM entries_aux")
            conn.commit()
        self.assertFalse(database.fetch_all_entries(fake=True))
        backup.restore_from_vault(self.master_password, path, clear_existing=False)
        self.assertTrue(database.fetch_all_entries(fake=True))


class GuiHelperRuntimeTests(IsolatedVaultTest):
    def test_cleanup_prompt_lists_and_deletes_only_on_yes(self):
        from gui import backup_cleanup
        d = self.temp_dir.name + "/bk"
        os.makedirs(d)
        for n in ["Password_vault.vault", "old1.vault", "old2.vault"]:
            open(os.path.join(d, n), "w").write("x")
        with patch.object(backup_cleanup, "BACKUP_DIR", d), \
             patch.object(backup_cleanup, "ask_yesno", return_value=False) as ask, \
             patch.object(backup_cleanup, "show_info"):
            self.assertEqual(backup_cleanup.offer_stale_backup_cleanup(None, "testing"), 0)
            self.assertIn("old1.vault", ask.call_args.args[2])
            self.assertEqual(len(os.listdir(d)), 3)
        with patch.object(backup_cleanup, "BACKUP_DIR", d), \
             patch.object(backup_cleanup, "ask_yesno", return_value=True), \
             patch.object(backup_cleanup, "show_info"):
            self.assertEqual(backup_cleanup.offer_stale_backup_cleanup(None, "testing"), 2)
            self.assertEqual(os.listdir(d), ["Password_vault.vault"])

    def test_cleanup_prompt_is_silent_when_nothing_to_delete(self):
        from gui import backup_cleanup
        with patch.object(backup_cleanup, "BACKUP_DIR", self.temp_dir.name + "/none"), \
             patch.object(backup_cleanup, "ask_yesno") as ask:
            self.assertEqual(backup_cleanup.offer_stale_backup_cleanup(None, "x"), 0)
            ask.assert_not_called()

    def test_emergency_kit_entry_retries_after_typo_and_accepts_the_real_key(self):
        from core import secretkey
        real = secretkey.generate_secret()
        good = secretkey.format_secret(real)
        typed = iter(["PV1-NOPE", good.lower()])
        with patch.object(secret_key_ui, "ask_string", side_effect=lambda *a, **k: next(typed)), \
             patch.object(secret_key_ui, "show_error") as err:
            self.assertEqual(secret_key_ui.recover_with_secret_key(None), real)
            self.assertEqual(err.call_count, 1)

    def test_emergency_kit_entry_cancel_returns_none(self):
        with patch.object(secret_key_ui, "ask_string", return_value=None):
            self.assertIsNone(secret_key_ui.recover_with_secret_key(None))
