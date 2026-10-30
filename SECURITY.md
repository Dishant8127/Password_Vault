# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Report a vulnerability** feature for this repository. If private reporting is unavailable, contact the maintainer privately before creating a public issue. Do not include vault databases, backups, passwords, recovery codes, SMTP credentials, or other personal data in a report.

## Security design

**Encryption and key derivation**

- Vault entries and sensitive settings are encrypted with Fernet (AES + HMAC, authenticated) keys derived from the master password.
- New vaults use **Argon2id** (64 MiB, 3 passes, 4 lanes). Legacy PBKDF2 vaults are re-keyed to Argon2id automatically right after the first successful unlock, in one transaction that rolls back on any error. The upgrade is one-way (a vault that has been upgraded cannot be opened by older builds), so the app asks for confirmation before it runs.
- KDF parameters read from a database or backup header are range-checked before use (a tampered header cannot demand gigabytes of RAM or a trivial iteration count).
- Optional **Secret Key** (see below) mixes a random 128-bit value that is stored in neither the database nor any backup.

**Passwords, 2FA and recovery codes**

- Master-password policy: 12+ characters, 8+ distinct characters, no repeated chunk, and an estimated strength of at least ~50 bits. This applies to long passwords too: passwords made mostly of common words, famous phrases, keyboard walks (`qwerty...`) or sequential runs (`abcdef`, `123456`) are rejected. The check is a deny-list plus a pessimistic estimate; it cannot detect personal information (names, birthdays) used in a password.
- Interactive login lockout escalates (60 s, 120 s, 240 s ... capped at 1 h) and resets after a successful login.
- 2FA (TOTP) failures are counted in the vault database and trigger a timed lockout that is shown as a countdown. Every OTP prompt, including the SMTP-settings gate, uses the same shared counter. Enforcement of the countdown happens in the OTP dialog.
- Each TOTP code is accepted once; re-entering it (or an older one) inside its ~90 s validity window is refused.
- Recovery codes are 12 characters (60 bits, no look-alike symbols), stored as salted PBKDF2-300k hashes (`rc1$...`) and are single use. Legacy unsalted SHA-256 codes in old vaults/backups are still accepted until regenerated.
- Failed logins, lockouts and decoy logins are written to the audit log.

**Backups, restore and storage**

- Backups are encrypted; restore verifies the wrapper KDF bounds and requires the backup's OTP or an unused recovery code when 2FA is enabled. Restore/import accept only the documented settings keys.
- A decoy session can never create, export or import real backups.
- `REQUIRE_SECRET_KEY_FOR_CLOUD_BACKUP` (core/config.py, default off) lets a high-security deployment refuse to write password-only backups into a cloud-synced folder (OneDrive, Dropbox, Google Drive, iCloud, MEGA, pCloud, Nextcloud and similar). Without the Secret Key the Settings backup card warns that a cloud copy is protected by the master password only.
- Master-password rotation, Secret Key enabling and backup restore keep database changes in one transaction and roll back if protected data cannot be re-encrypted or restored.
- Permanent deletion and the 30-day auto-purge also delete an entry's password history.
- After a master-password change or enabling the Secret Key the app lists other `.vault` backup files that are still protected only by the previous key and offers to delete them.
- Startup refuses to use the vault database when its app-data directory or database ACL could not be restricted.
- The data and backup folders were renamed (`password_vault` -> `simple_vault`, `Password_vault_backups` -> `simple_vault_backups`). Existing data is moved across on first start; if the move fails the old folder keeps being used so nothing is lost.

**Network**

- Every SMTP connection (alert e-mail and Settings -> Test Connection) uses certificate- and hostname-verified TLS. The STARTTLS fallback uses the same verified context and never sends credentials if TLS cannot be established. Alert e-mail templates HTML-escape device, user and code values.
- HIBP checks use the k-anonymity range API: only the first five hexadecimal characters of the SHA-1 digest are sent; matching is local.

**Process and supply chain**

- A rotating `app.log` in the protected app-data folder is written by every build (including the packaged, console-less one). A redaction layer removes encrypted tokens, Secret Keys and `password=`/`otp:`-style values before anything reaches the file.
- **Only one copy of the app can run at a time** (an operating-system file lock, released automatically if the process dies; the installer sees the app through a named mutex). A second copy that stayed unlocked could otherwise keep writing with an old key after the first one re-keyed the vault.
- Metadata (alert e-mail, SMTP user name, display name, custom category names) is sealed with the vault key (`enc1:` + Fernet token), migrated automatically at the first sign-in, re-sealed on every re-key, and carried inside the encrypted backup payload.
- After importing a CSV the app offers a best-effort secure delete of the plain-text file (copies on SSDs, cloud-synced folders and the Recycle Bin may remain).
- Every SQLite connection is closed in a `try/finally` (a regression test enforces it), so an error cannot leave the database locked.
- Idle lock returns to the login flow and drops GUI references to the master password and key; Python does not guarantee memory zeroization.
- `python -m unittest discover -s tests -v` runs the isolated security regression suite.
- `requirements.lock.txt` and `requirements-ci.lock.txt` pin transitive versions with artifact hashes; install them with `pip install --require-hashes -r <lockfile>`.
- CI audits the application and CI-tool lockfiles against the vulnerability database on pushes, pull requests, and weekly.

Direct runtime/build dependencies are declared in `requirements.txt`, with hashed transitive pins in `requirements.lock.txt`. CI tools are declared in `requirements-ci.in`, with hashed transitive pins in `requirements-ci.lock.txt`. Regenerate each lock with `pip-compile --generate-hashes --allow-unsafe --output-file=<lockfile> <input-file>` and verify both with `python scripts/check_lockfile.py`.

## Secret Key (optional)

Settings -> Security -> **Add a Secret Key** mixes a second, random 128-bit value into the vault key:

    vault_key = HKDF(salt = Secret Key, ikm = Argon2id(master password, salt))

- The Secret Key is **never written to the database or to any backup file**. Someone who only steals those files cannot even start a password-guessing attack.
- It is shown once (the Emergency Kit screen); to continue, the person must re-type the last 8 characters, so a blind click is not enough. Settings -> Secret Key offers **Show Emergency Kit** (master password + 2FA required) and **Verify my copy** (checks that the saved copy really is the key). The key is otherwise kept in a small local file protected with **Windows DPAPI** (bound to your Windows account), so day-to-day unlocks need only the master password.
- **The app fails closed.** If DPAPI is not available, or the file's access rights cannot be restricted, the Secret Key is not saved at all and the setup is refused before anything is changed. (Older builds could fall back to a plaintext copy; such a file is upgraded to DPAPI automatically at the next unlock when possible.) The unprotected file format exists only on non-Windows development machines.
- On a new PC, after a Windows reinstall, or if the local file is lost, the app asks for the Emergency Kit key and then re-caches it on that device (if it cannot be cached safely it asks again next time).
- Enabling it and every later master-password change re-encrypt the whole vault in one transaction; the new key file is staged first and only replaces the old one after the database commit. If activating the key file fails AFTER the commit (antivirus or sync lock), the app keeps working with the new key, tells the user to keep the Emergency Kit, and the next sign-in can use the staged key or asks for the kit.
- Backup headers record that a Secret Key is required (`"kdf":{"sk":1,...}`); stripping that flag does not help an attacker because the key would still be wrong.

**It is irreversible without the kit.** Losing the Emergency Kit key *and* every device that has it cached means the vault can never be opened again, not even by its owner. There is deliberately no "forgot my Secret Key" path, because any such path would also work for an attacker holding the stolen files.

## Known limitations

- **2FA is an access gate, not a cryptographic factor.** The authenticator secret lives inside the vault it would have to protect and a TOTP code changes every 30 seconds, so it cannot be key material. Someone holding `vault.db` or a backup plus the master password can decrypt it without the authenticator code **unless the Secret Key is enabled**; the Secret Key is the factor that really protects a stolen file.
- **Without the Secret Key, a stolen `vault.db` or backup can be attacked offline.** Argon2id makes each guess expensive, but a short or guessable master password can still fall. Use a random 14+ character password or a 5+ word passphrase and enable the Secret Key.
- **Lockouts only slow down use of the application.** The lockout counters are stored in the vault database, so they do not limit offline guessing and cannot stop someone who controls the file.
- **Old backups keep opening with the old password / old key.** The app offers to delete other backup files in its backup folder, but copies elsewhere and cloud version history (e.g. OneDrive) must be cleared by you.
- **The Secret Key's local file protects against a copied app folder and other Windows accounts, not against malware running as the same Windows user.**
- **The decoy vault is not forensically deniable.** Its tables use neutral names, but the structure is still recognisable and its key is derived from the public salt.
- **Some metadata is visible without the key:** number of entries, update timestamps and ciphertext lengths. (The alert e-mail, SMTP user name, display name and custom category names are sealed with the vault key.)
- `anti_debug()` only checks `sys.gettrace()` and is not a security boundary; Python cannot guarantee key zeroization in memory.

## Scope and limits

This is a local desktop application. A compromised Windows account, malware with access to the logged-in process, or an unlocked session can expose data. The checks in this repository (including the automated tests, which exercise the logic but not the Qt screens) do not replace an independent cryptographic review or a penetration test on a clean Windows installation.
