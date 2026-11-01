# Publishing updates

The app checks the public `Dishant8127/Password_Vault_Releases` repository for a newer release. It accepts a release only when the Ed25519 signature on `latest.json` is valid, then checks the downloaded installer against the signed SHA-256 digest. The source repository can stay private.

## One-time GitHub setup

In the **private source repository** (`Dishant8127/Password_Vault`), open **Settings → Secrets and variables → Actions** and create these repository secrets:

- `RELEASES_TOKEN`: a fine-grained token with access only to `Password_Vault_Releases` and **Contents: Read and write**.
- `UPDATE_SIGNING_PRIVATE_KEY`: the single-line base64 value in `%LOCALAPPDATA%\PasswordVaultReleaseSigning\update_ed25519_private.b64` on the release maintainer's computer. Do not commit it or send it in chat. Keep a secure offline backup; anyone with this key can sign an installer the app will trust.

The matching public key is embedded in `core/update_signing.py`; that public value is safe to publish. Do not replace the private key casually. Rotating it requires embedding the new public key in an app release before signing later updates with the new private key.

## Publish each update

1. Pick the next `MAJOR.MINOR.PATCH` version (for example, `2.0.1`). Set `APP_VERSION` in `core/config.py` to it. In `version_info.txt`, update both `filevers` and `prodvers` to four numbers (for `2.0.1`, use `(2, 0, 1, 0)`) and update `FileVersion` and `ProductVersion` to `2.0.1.0`. Commit and push these changes to `main`. The workflow supplies this same version to Inno Setup automatically; no version edit in `Password Vault.iss` is needed for the release workflow.
2. In the private repo, open **Actions → Publish Windows release → Run workflow** and run it on `main`.
3. Wait for the workflow to pass. It runs the Windows tests, builds the app and Inno Setup installer, signs the manifest, and publishes both installer and manifest as a GitHub release in the public releases repo.
4. Install that release once on a test Windows account, then open the app again to verify the update check sees no newer version.

The running app asks before downloading and asks again before starting the installer. With no Authenticode certificate, Windows may show an unknown-publisher/SmartScreen warning. The updater verifies release authenticity and file integrity but cannot remove that Windows warning or show an organization-verified publisher name.

Do not create the same release tag twice. Fix the version and rerun with a new version if publishing fails after a GitHub release was created.
