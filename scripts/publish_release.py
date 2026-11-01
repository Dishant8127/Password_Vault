"""Publish a Windows installer and public update manifest to the releases-only repo."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

# When invoked as `python scripts/publish_release.py`, Python puts `scripts/`
# rather than the repository root on sys.path. Add the root so core imports
# work the same way in GitHub Actions and when imported by the test suite.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.update_signing import sign_update_manifest


OWNER = "Dishant8127"
RELEASES_REPO = "Password_Vault_Releases"
API_ROOT = "https://api.github.com"
ASSET_NAME = "Password_Vault_Setup.exe"
MANIFEST_NAME = "latest.json"


def _request(url, token, method="GET", body=None, content_type="application/vnd.github+json"):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Password-Vault-Release-Publisher",
    }
    if body is not None:
        headers["Content-Type"] = content_type
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API returned HTTP {exc.code}: {detail}") from exc


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file_obj:
        for block in iter(lambda: file_obj.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def publish(version, installer_path, token, signing_private_key_b64):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Version must use MAJOR.MINOR.PATCH format, for example 2.0.0")
    installer = Path(installer_path)
    if not installer.is_file():
        raise FileNotFoundError(f"Installer does not exist: {installer}")

    tag = f"v{version}"
    api_repo = f"{API_ROOT}/repos/{OWNER}/{RELEASES_REPO}"
    release_payload = json.dumps({
        "tag_name": tag,
        "target_commitish": "main",
        "name": f"Password Vault {tag}",
        "body": f"Password Vault Windows installer for version {version}.",
        # Keep an incomplete upload invisible and out of the latest-release slot.
        "draft": True,
        "prerelease": False,
        "make_latest": "true",
    }).encode("utf-8")
    _, raw_release = _request(f"{api_repo}/releases", token, "POST", release_payload)
    release = json.loads(raw_release)

    manifest = sign_update_manifest({
        "schema_version": 1,
        "version": version,
        "tag": tag,
        "installer": ASSET_NAME,
        "download_url": (
            f"https://github.com/{OWNER}/{RELEASES_REPO}/releases/download/"
            f"{tag}/{ASSET_NAME}"
        ),
        "sha256": _sha256(installer),
    }, signing_private_key_b64)
    assets = (
        (ASSET_NAME, installer.read_bytes(), "application/vnd.microsoft.portable-executable"),
        (MANIFEST_NAME, json.dumps(manifest, indent=2).encode("utf-8"), "application/json"),
    )
    upload_root = release["upload_url"].split("{", 1)[0]
    for name, content, content_type in assets:
        upload_url = f"{upload_root}?name={quote(name)}"
        _request(upload_url, token, "POST", content, content_type)
        print(f"Uploaded {name}")

    publish_payload = json.dumps({"draft": False}).encode("utf-8")
    _request(f"{api_repo}/releases/{release['id']}", token, "PATCH", publish_payload)
    print(f"Published {tag} to https://github.com/{OWNER}/{RELEASES_REPO}/releases/tag/{tag}")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python scripts/publish_release.py VERSION INSTALLER_PATH")
    token = os.environ.get("RELEASES_TOKEN")
    if not token:
        raise SystemExit("RELEASES_TOKEN environment variable is missing")
    signing_key = os.environ.get("UPDATE_SIGNING_PRIVATE_KEY")
    if not signing_key:
        raise SystemExit("UPDATE_SIGNING_PRIVATE_KEY environment variable is missing")
    publish(sys.argv[1], sys.argv[2], token, signing_key)


if __name__ == "__main__":
    main()
