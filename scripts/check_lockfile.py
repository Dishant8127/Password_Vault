"""Fail CI when application or CI-tool dependency locks are stale."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK_PAIRS = (
    ("requirements.txt", "requirements.lock.txt"),
    ("requirements-ci.in", "requirements-ci.lock.txt"),
)


def normalize(text):
    return "\n".join(
        line for line in text.splitlines()
        if line.strip()
        and not line.startswith("WARNING:")
        and line != "Dry-run, so nothing updated."
    )


for source, lockfile in LOCK_PAIRS:
    command = [
        sys.executable,
        "-m",
        "piptools",
        "compile",
        "--dry-run",
        "--generate-hashes",
        "--allow-unsafe",
        f"--output-file={lockfile}",
        source,
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    fresh = normalize(result.stdout + "\n" + result.stderr)
    locked = normalize((ROOT / lockfile).read_text(encoding="utf-8-sig"))
    if fresh != locked:
        print(f"Dependency lock is stale. Regenerate {lockfile} from {source}.")
        raise SystemExit(1)
    print(f"{lockfile} matches {source}.")
