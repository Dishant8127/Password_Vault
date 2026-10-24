# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Report a vulnerability** feature for this repository. If private reporting is unavailable, contact the maintainer privately before creating a public issue. Do not include vault databases, backups, passwords, recovery codes, SMTP credentials, or other personal data in a report.

## Security design and checks

- Vault entries and sensitive settings are encrypted with Fernet keys derived from the master password.
- PBKDF2 iteration metadata is range-checked before key derivation. Legacy vaults and backups remain supported.
- Backups are encrypted; restore verifies the wrapper KDF bounds and requires the backup's OTP or an unused recovery code when 2FA is enabled.
- Interactive 2FA failures are persisted in the vault database and trigger a timed lockout; sensitive actions deny access if verification raises an error.
- Master-password rotation and backup restore keep database changes in one transaction and roll back if protected data cannot be re-encrypted or restored.
- Idle lock returns to the login flow and drops GUI references to the master password and key; Python does not guarantee memory zeroization.
- Startup refuses to use the vault database when its app-data directory or database ACL could not be restricted.
- HIBP checks use the k-anonymity range API: only the first five hexadecimal characters of the SHA-1 digest are sent; matching is local.
- `python -m unittest discover -s tests -v` runs the isolated security regression suite.
- `requirements.lock.txt` and `requirements-ci.lock.txt` pin transitive versions with artifact hashes; install them with `pip install --require-hashes -r <lockfile>`.
- CI audits the application and CI-tool lockfiles against the vulnerability database on pushes, pull requests, and weekly.

## Scope and limits

This is a local desktop application. A compromised Windows account, malware with access to the logged-in process, or an unlocked session can expose data. The checks in this repository do not replace an independent cryptographic review or a penetration test on a clean Windows installation.

The master-key KDF remains bounded PBKDF2-HMAC-SHA256 to preserve existing vault and backup compatibility. A versioned Argon2id migration should only be introduced after independent cryptographic review and migration testing.


Direct runtime/build dependencies are declared in `requirements.txt`, with hashed transitive pins in `requirements.lock.txt`. CI tools are declared in `requirements-ci.in`, with hashed transitive pins in `requirements-ci.lock.txt`. Regenerate each lock with `pip-compile --generate-hashes --allow-unsafe --output-file=<lockfile> <input-file>` and verify both with `python scripts/check_lockfile.py`.


## Hardening changelog (security review, October 2026)

- Master-password policy now rejects dictionary words, keyboard walks, sequential runs (`1234`, `abcd`) and repeated chunks; long passphrases (20+ characters) are still accepted.
- Recovery codes are 10 characters (50 bits, no look-alike symbols) and are stored as salted PBKDF2 hashes (`rc1$...`). Legacy unsalted SHA-256 codes in old vaults and backups are still accepted and are replaced the next time codes are regenerated.
- Interactive login lockout now escalates (60 s, 120 s, 240 s ... capped at 1 h) and resets only after a successful login.
- Failed logins, lockouts and decoy logins are written to the audit log.
- SMTP alerts use certificate- and hostname-verified TLS. The STARTTLS fallback uses the same verified context and never sends credentials if TLS cannot be established.
- Alert e-mail templates HTML-escape device, user and code values.
- Backup restore/import only accepts the documented settings keys; crafted backups can no longer write lockout state, KDF parameters or arbitrary rows.
- Login errors no longer show raw exception text; verification codes are no longer printed to stdout.
- After a master-password change the user is told that older backup files still open with the previous password.
- `tests/test_hardening.py` covers every change above.

## Known limitations (design-level, not fixed by these changes)

- **2FA is an application gate, not a cryptographic factor.** The vault key comes from the master password alone, so someone holding `vault.db` or a backup plus the master password can decrypt it without the authenticator code.
- **The decoy vault is not forensically deniable.** Table names (`fake_entries`, `decoy_passwords`) reveal the feature and the decoy key is derived from the public salt.
- **Metadata is visible without the key:** number of entries, update timestamps and ciphertext lengths.
- **KDF is PBKDF2-HMAC-SHA256.** Vaults created before the 600,000-iteration default keep their older setting until the master password is changed. A versioned memory-hard KDF (Argon2id or scrypt) needs a reviewed migration.
- **TOTP codes can be reused inside their validity window** (no used-step tracking).
- **Old backups keep working with the old password.** Delete them (including cloud version history) if a password was exposed.
- `anti_debug()` only checks `sys.gettrace()` and is not a security boundary; Python cannot guarantee key zeroization in memory.
