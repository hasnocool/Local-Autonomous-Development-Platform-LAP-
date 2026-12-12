#!/usr/bin/env bash
# filename: scripts/validate_host.sh
# Validate the current Linux host before allowing LAP to supervise coding agents.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON:-python3}"

fail() {
  printf 'LAP HOST VALIDATION FAILED: %s\n' "$*" >&2
  exit 1
}

command -v "$PYTHON_BIN" >/dev/null 2>&1 || fail "Python executable not found: $PYTHON_BIN"
"$PYTHON_BIN" - <<'PY' || exit $?
import platform
import sys

if platform.system() != "Linux":
    raise SystemExit("LAP v0.1 requires Linux; this host is " + platform.system())
if sys.version_info < (3, 12):
    raise SystemExit("Python 3.12+ is required; found " + sys.version.split()[0])
print(f"Host: Linux {platform.release()}")
print(f"Python: {sys.version.split()[0]}")
PY

BWRAP="$(command -v bwrap || true)"
if [[ -z "$BWRAP" ]]; then
  cat >&2 <<'MSG'
Bubblewrap (bwrap) is required for safe execution but was not found.
Install it using your distribution package manager, then rerun this script.
Debian/Ubuntu: sudo apt install bubblewrap
Fedora:       sudo dnf install bubblewrap
Arch Linux:   sudo pacman -S bubblewrap
Do not connect autonomous agents using --unsafe-unsandboxed.
MSG
  exit 2
fi

printf 'Bubblewrap: %s\n' "$BWRAP"
"$BWRAP" --version
cd "$ROOT"

printf '\n== Python compilation ==\n'
"$PYTHON_BIN" -m compileall -q lap tests scripts

printf '\n== Unit and failure-injection suite ==\n'
"$PYTHON_BIN" -W error::ResourceWarning -m unittest discover -s tests -v

printf '\n== CLI entry point ==\n'
"$PYTHON_BIN" -m lap --help >/dev/null

printf '\n== Safe-mode end-to-end demo ==\n'
"$PYTHON_BIN" scripts/run_demo.py

printf '\nLAP host validation passed. This does not replace the manual isolation and crash-recovery drills in HOST_VALIDATION.md.\n'
