# Password Vault

Password Vault is a Windows desktop password manager built with Python and PyQt6. Vault entries are stored in a local SQLite database, with each entry encrypted using Fernet. Optional features such as Have I Been Pwned checks, email alerts, and cloud-folder backups use network access when enabled; the app is not strictly offline.

## Features

- Password strength and reuse checks, plus breach checks through the Have I Been Pwned range API.
- A decoy vault opened with a separately configured decoy password.
- TOTP two-factor authentication and recovery codes.
- Idle locking, encrypted backups, import/export, and recycle bin.

## Security implementation

- Fernet provides authenticated encryption for vault entry blobs.
- New vaults derive the encryption key with PBKDF2-HMAC-SHA256 using 600,000 iterations and a random per-vault salt. Existing vaults keep their recorded KDF setting until the master password is changed, so older vaults remain unlockable.
- Entry names, categories, favorites, and other entry content are read from encrypted blobs; their legacy plaintext copies are cleared after a successful unlock. Operational timestamps, deletion markers, and generic audit event details remain in SQLite, so the database file is not wholly encrypted.
- Decoy password verifiers use per-password salts and PBKDF2. Legacy SHA-256 verifiers are upgraded after a successful real-vault unlock.
- Decoy access logs record the event and source but not the password. On startup, values left in the old plaintext log column are cleared.

## Build

The project uses PyInstaller for packaging. Dependencies are listed in `requirements.txt`; `build_app.py` builds the Windows application directory.
