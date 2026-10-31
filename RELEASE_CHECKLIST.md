# Release checklist and support runbook (version 2.0.0)

The automated tests exercise the logic (crypto, database, backup, policy, logging, flows with
the Qt dialogs replaced). They do **not** exercise real Windows DPAPI, the Qt screens, the
packaged EXE or a clean machine. Do these steps on Windows before shipping.

## 1. Before building (developer machine)
- [ ] `python -m unittest discover -s tests -v`  -> all tests pass (also green in CI on `windows-latest`,
      which runs the Secret Key tests against the real DPAPI for the first time).
- [ ] `pip install --require-hashes -r requirements.lock.txt`, then `pip-audit -r requirements.lock.txt`
      -> no known vulnerabilities (fix or document each finding).
- [ ] `python scripts/check_lockfile.py` passes.
- [ ] Decide `REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP` in `core/config.py` for this client (default `False`).
      For a high-security deployment set it to `True`.

## 2. Build and sign
- [ ] `python build_app.py`, then run `dist/Password_Vault/Password_Vault.exe`.
- [ ] Code-sign the EXE and the installer (Inno Setup `Password Vault.iss`), publish the installer's SHA-256.
- [ ] Antivirus / SmartScreen: confirm the signed build installs without warnings.

## 3. Test the BUILT app on a clean Windows 10/11 machine (or VM), not the dev machine
- [ ] First start creates the vault; a master password like `Password1234` or `abcdefghijklmnopqrstuvwxyz` is refused.
- [ ] Lock / unlock, wrong password x3 (lockout escalates), idle lock.
- [ ] Settings -> Security -> **Add a Secret Key**: the Emergency Kit appears; wrong re-typed characters are refused;
      correct ones continue. A `secret.key` file with `"mode": "dpapi"` exists in the app data folder.
- [ ] Lock and unlock again with only the master password. Settings -> **Verify my copy** reports a match.
- [ ] Rename `secret.key` away: unlock asks for the Emergency Kit key; typing it works; rename back.
- [ ] Settings -> **Show Emergency Kit** asks for the master password (and 2FA) first.
- [ ] Enable 2FA, use a code twice in a row (second use is refused), 3 wrong codes (countdown lockout).
- [ ] SMTP: Settings -> Test Connection works with a real Gmail app password; a TLS-intercepting proxy is refused.
- [ ] Backup now, restore on a second machine: asks for the Emergency Kit key and the 2FA code.
- [ ] Decoy login: Settings has no Backup / Export / Import cards; nothing real can be exported.
- [ ] Check `app.log` (app data folder) has entries and contains no passwords, tokens or keys.
- [ ] Start a second copy while the first is open: it must refuse with "already running".
- [ ] Open `vault.db` in a text/hex viewer: your e-mail, display name and category names must not appear.
- [ ] Import a CSV: the app offers to delete the plain-text file; check it is gone.
- [ ] Re-run the Secret Key setup while an antivirus is active: the vault must stay usable even if it shows the
      "keep your kit" warning.

## 4. Upgrade test with REAL v1 data
- [ ] Copy a real vault folder created by the previous version into `%APPDATA%\Password_Vault`; copy its backup folder into `Password_Vault_Backups` under OneDrive or the home folder before starting.
- [ ] Start the new version: it uses only `Password_Vault` / `Password_Vault_Backups`; the "Security upgrade
      available" prompt appears; after upgrading all entries, history, 2FA and backups still work.
- [ ] Confirm the old version can no longer open the upgraded vault (expected, one-way).

## 5. Release notes the client must read
- The upgrade to Argon2id is one-way; copy the vault folder first.
- The Secret Key is shown once. Without the master password AND the key (or a device that has it cached) the
  vault can never be opened. There is no recovery path by design.
- A new PC needs: installer + backup file + master password + Emergency Kit key (+ 2FA code).
- Old backup files and cloud version history keep opening with the OLD password / key; delete them after a
  password change or after adding the Secret Key.

## 6. Support runbook
| Situation | What to do |
|---|---|
| "I forgot my master password" | Not recoverable. Restore from a backup only helps if the password is known. |
| "I lost my Emergency Kit" and the device still unlocks | Settings -> Secret Key -> Show Emergency Kit (re-authenticate), save it again. |
| "I lost the kit and the PC" | Not recoverable. |
| "App will not start" | Ask for `app.log` (secrets are redacted). Common cause: the app-data folder's permissions could not be restricted. |
| "Secret Key cannot be enabled" | Windows data protection (DPAPI) is unavailable for that account; nothing was changed. |
| Where is the data? | `%APPDATA%\Password_Vault` (vault.db, secret.key, app.log) and `Password_Vault_Backups` under OneDrive or the home folder. |

## 7. What to tell the client (accurate wording)
"With the Secret Key enabled, a stolen database or backup file cannot be attacked by guessing the password,
because the key needed is not stored in them. Two-factor authentication protects the app, not the file."
Do not claim the application is "unhackable": malware on an unlocked, logged-in PC can still see what you see.
Obtain an independent security review before claiming more than this.
