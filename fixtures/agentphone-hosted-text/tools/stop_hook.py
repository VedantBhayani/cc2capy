"""Claude Code Stop hook (SPEC 10): run the tests when Claude tries to stop; exit 2 sends it back to work.

Exits 0 immediately when stop_hook_active is true, so it can never loop (Anthropic hooks guide).
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        return 0
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    proc = subprocess.run([str(py), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        sys.stderr.write("Tests are failing. Fix them before stopping.\n" + proc.stdout[-3000:])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
