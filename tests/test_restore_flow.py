"""Regression coverage for multi-factor full-vault restore prompts."""

import unittest
import os
import tempfile
from unittest.mock import patch

from core.backup import Requires2FAError, find_latest_backup
from core.crypto import SecretKeyRequired
from gui.restore_flow import restore_backup_with_prompts


class RestorePromptFlowTests(unittest.TestCase):
    def test_backup_discovery_finds_rolling_backup_in_the_configured_folder(self):
        with tempfile.TemporaryDirectory() as backup_dir:
            rolling = os.path.join(backup_dir, "Password_vault.vault")
            with open(rolling, "wb") as backup_file:
                backup_file.write(b"encrypted backup")
            self.assertEqual(find_latest_backup(backup_dir), rolling)

    def test_restore_retries_with_both_secret_key_and_two_factor_code(self):
        secret = b"emergency-kit-secret"
        otp = "123456"
        with (
            patch("gui.restore_flow.restore_from_vault", side_effect=[
                SecretKeyRequired("key required"),
                Requires2FAError("2FA required"),
                4,
            ]) as restore,
            patch("gui.restore_flow.recover_with_secret_key", return_value=secret),
            patch("gui.restore_flow.ask_otp", return_value=otp),
            patch("gui.restore_flow.show_error") as show_error,
        ):
            count = restore_backup_with_prompts(None, "backup-password", "backup.vault")

        self.assertEqual(count, 4)
        self.assertEqual(restore.call_count, 3)
        self.assertIsNone(restore.call_args_list[0].kwargs["secret_key"])
        self.assertEqual(restore.call_args_list[1].kwargs["secret_key"], secret)
        self.assertIsNone(restore.call_args_list[1].kwargs["otp_code"])
        self.assertEqual(restore.call_args_list[2].kwargs["secret_key"], secret)
        self.assertEqual(restore.call_args_list[2].kwargs["otp_code"], otp)
        show_error.assert_not_called()

    def test_canceling_a_credential_prompt_aborts_restore(self):
        with (
            patch("gui.restore_flow.restore_from_vault", side_effect=SecretKeyRequired("key required")),
            patch("gui.restore_flow.recover_with_secret_key", return_value=None),
            patch("gui.restore_flow.ask_otp") as ask_otp,
        ):
            self.assertIsNone(restore_backup_with_prompts(None, "password", "backup.vault"))
        ask_otp.assert_not_called()


if __name__ == "__main__":
    unittest.main()
