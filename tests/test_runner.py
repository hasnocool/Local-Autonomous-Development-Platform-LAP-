# filename: tests/test_runner.py
from __future__ import annotations

import asyncio
import os
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lap.runner import run_command
from lap.util import linux_process_group_exists


class RunnerTests(unittest.TestCase):
    def test_timeout_terminates_child_process_group(self):
        with TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            captured: dict[str, int] = {}

            async def on_spawn(pid: int, pgid: int, start_ticks, boot_id):
                captured["pgid"] = pgid

            command = [sys.executable, "-c",
                       "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); time.sleep(60)"]
            result = asyncio.run(run_command(command, workspace, Path(tmp) / "out.log", 0.4,
                                             False, {}, True, 4096, on_spawn))
            self.assertTrue(result.timed_out)
            self.assertIn("pgid", captured)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and linux_process_group_exists(captured["pgid"]):
                time.sleep(0.05)
            self.assertFalse(linux_process_group_exists(captured["pgid"]))

    def test_output_is_bounded_and_stream_is_drained(self):
        with TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "workspace"
            workspace.mkdir()
            result = asyncio.run(run_command(
                [sys.executable, "-c", "print('x' * 1000000)"], workspace,
                Path(tmp) / "output.log", 5, False, {}, True, 256,
            ))
            self.assertEqual(result.exit_code, 0)
            self.assertLessEqual(result.log_bytes, 256)
            self.assertIn("output truncated", Path(result.log_path).read_text(encoding="utf-8"))

    def test_detached_descendant_with_launch_token_is_terminated(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "workspace"
            workspace.mkdir()
            command = [sys.executable, "-c", (
                "import subprocess,sys; "
                "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'], start_new_session=True); "
                "print(p.pid, flush=True)"
            )]
            result = asyncio.run(run_command(
                command, workspace, base / "detached.log", 5, False,
                {"LAP_RUN_TOKEN": "test-token-detached-child"}, True, 4096,
            ))
            self.assertEqual(result.exit_code, 0)
            self.assertTrue(result.cleanup_confirmed, result.to_dict())
            self.assertEqual(result.remaining_groups, [])

    def test_untracked_detached_descendant_causes_bounded_recovery_failure(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = base / "workspace"
            workspace.mkdir()
            pid_file = base / "detached.pid"
            child_code = (
                "import os,time; "
                f"open({str(pid_file)!r},'w').write(str(os.getpid())); "
                "time.sleep(30)"
            )
            parent_code = (
                "import os,subprocess,sys; env=os.environ.copy(); env.pop('LAP_RUN_TOKEN',None); "
                f"subprocess.Popen([sys.executable,'-c',{child_code!r}],env=env,start_new_session=True)"
            )
            started = time.monotonic()
            result = asyncio.run(run_command(
                [sys.executable, "-c", parent_code], workspace, base / "untracked.log", 5,
                False, {"LAP_RUN_TOKEN": "test-token-cleared-child"}, True, 4096,
            ))
            elapsed = time.monotonic() - started
            self.assertLess(elapsed, 5.0, "runner must not wait forever for inherited stdout EOF")
            self.assertFalse(result.cleanup_confirmed)
            self.assertTrue(result.untracked_descendant)
            self.assertTrue(pid_file.is_file())
            child_pid = int(pid_file.read_text(encoding="ascii"))
            try:
                os.kill(child_pid, 9)
            except ProcessLookupError:
                pass


if __name__ == "__main__":
    unittest.main()
