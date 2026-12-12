# filename: scripts/run_demo.py
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run LAP's end-to-end sample in a temporary workspace")
    parser.add_argument("--unsafe-unsandboxed", action="store_true",
                        help="run only the trusted sample fixture without Bubblewrap")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="lap-demo-") as temporary:
        base = Path(temporary)
        workspace = base / "sample_project"
        state = base / "lap-state"
        shutil.copytree(ROOT / "examples" / "sample_project", workspace)
        spec = json.loads((ROOT / "examples" / "job_spec.template.json").read_text(encoding="utf-8"))
        spec["workspace"] = str(workspace)
        spec_path = base / "job.json"
        spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(ROOT)}

        def invoke(*command: str, expect: int = 0) -> subprocess.CompletedProcess[str]:
            result = subprocess.run(
                [sys.executable, "-m", "lap", "--state-dir", str(state), *command],
                cwd=ROOT, env=env, text=True, capture_output=True, check=False,
            )
            if result.returncode != expect:
                print(result.stdout)
                print(result.stderr, file=sys.stderr)
                raise SystemExit(f"command {command!r} returned {result.returncode}, expected {expect}")
            return result

        submitted = json.loads(invoke("submit", str(spec_path)).stdout)
        run_args = ["run", submitted["job_id"]]
        if args.unsafe_unsandboxed:
            run_args.append("--unsafe-unsandboxed")
        result = invoke(*run_args, expect=0 if args.unsafe_unsandboxed or shutil.which("bwrap") else 2)
        print(result.stdout)
        if result.returncode == 0:
            print("Demo completed. The sample project passed its behavior test and separate review.")
        else:
            print("Safe execution was blocked because Bubblewrap is unavailable. Install bwrap or rerun the trusted fixture with --unsafe-unsandboxed.")
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
