"""Fail CI if the fully pinned dependency lock no longer matches requirements.txt."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
command = [
    sys.executable,
    "-m",
    "piptools",
    "compile",
    "--dry-run",
    "--output-file=requirements.lock.txt",
    "requirements.txt",
]
result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
if result.returncode:
    sys.stderr.write(result.stderr)
    raise SystemExit(result.returncode)


def normalize(text):
    return "\n".join(
        line for line in text.splitlines()
        if line.strip()
        and not line.startswith("WARNING:")
        and line != "Dry-run, so nothing updated."
    )


fresh = normalize(result.stdout + "\n" + result.stderr)
locked = normalize((ROOT / "requirements.lock.txt").read_text(encoding="utf-8-sig"))
if fresh != locked:
    print("Dependency lock is stale. Run pip-compile to regenerate requirements.lock.txt.")
    raise SystemExit(1)
print("Dependency lock matches requirements.txt.")
