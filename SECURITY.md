# Security policy

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Report a vulnerability** feature for this repository. If private reporting is unavailable, contact the maintainer privately before creating a public issue. Do not include vault databases, backups, passwords, recovery codes, SMTP credentials, or other personal data in a report.

## Security design and checks

- Vault entries and sensitive settings are encrypted with Fernet keys derived from the master password.
- PBKDF2 iteration metadata is range-checked before key derivation. Legacy vaults and backups remain supported.
- Backups are encrypted; restore verifies the wrapper KDF bounds and requires the backup's OTP or an unused recovery code when 2FA is enabled.
- HIBP checks use the k-anonymity range API: only the first five hexadecimal characters of the SHA-1 digest are sent; matching is local.
- `python -m unittest discover -s tests -v` runs the isolated security regression suite.
- `pip-audit -r requirements.txt` checks pinned dependencies against the vulnerability database. CI runs this on pushes, pull requests, and weekly.

## Scope and limits

This is a local desktop application. A compromised Windows account, malware with access to the logged-in process, or an unlocked session can expose data. The checks in this repository do not replace an independent cryptographic review or a penetration test on a clean Windows installation.

The master-key KDF remains bounded PBKDF2-HMAC-SHA256 to preserve existing vault and backup compatibility. A versioned Argon2id migration should only be introduced after independent cryptographic review and migration testing.


Direct runtime/build dependencies are pinned in `requirements.txt`; the resolved transitive set is in `requirements.lock.txt`. Regenerate the lock with `pip-compile --output-file=requirements.lock.txt requirements.txt`, then run `pip-audit` on both files.
