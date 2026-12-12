# filename: tests/test_supervisor.py
from __future__ import annotations

import asyncio
import os
import subprocess
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lap.errors import StateError
from lap.spec import JobSpec
from lap.supervisor import Supervisor
from lap.util import read_boot_id
from tests.helpers import make_spec, make_workspace


class SupervisorTests(unittest.TestCase):
    def _supervisor(self, state: Path) -> Supervisor:
        supervisor = Supervisor(state)
        supervisor.policy["min_available_memory_mb"] = 1
        supervisor.policy["min_free_disk_mb"] = 1
        return supervisor

    def test_success_requires_behavioral_check_and_review(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            worker_script = workspace / "worker.py"
            worker_script.write_text(
                "from pathlib import Path\nPath('src/result.py').write_text('42\\n', encoding='utf-8')\n",
                encoding="utf-8",
            )
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "worker.py"]))
            supervisor = self._supervisor(base / "state")
            submitted = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(submitted["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "COMPLETED", result["last_error"])
            evidence = json.loads(Path(result["evidence_path"]).read_text(encoding="utf-8"))
            self.assertEqual(evidence["completion"], "VERIFIED")
            self.assertTrue(evidence["requirement_traceability"]["REQ-001"]["passed"])
            self.assertTrue(any(check["id"] == "INDEPENDENT-REVIEW" and check["passed"] for check in evidence["checks"]))

    def test_undeclared_baseline_file_deletion_blocks_completion(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            worker_script = workspace / "worker.py"
            worker_script.write_text(
                "from pathlib import Path\nPath('src/result.py').write_text('42\\n')\nPath('keep.txt').unlink()\n",
                encoding="utf-8",
            )
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "worker.py"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(job["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "FAILED")
            evidence = json.loads(Path(result["evidence_path"]).read_text(encoding="utf-8"))
            integrity = next(check for check in evidence["checks"] if check["id"] == "INTEGRITY-NO-UNDECLARED-DELETIONS")
            self.assertFalse(integrity["passed"])
            self.assertIn("keep.txt", integrity["deleted_paths"])

    def test_recovery_and_non_idempotent_retry_guard(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "pass"], idempotent=False))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            supervisor.store.transition(job["job_id"], {"QUEUED"}, "ADMITTED")
            supervisor.store.transition(job["job_id"], {"ADMITTED"}, "RUNNING",
                                        {"pid": 99999999, "pgid": 99999999, "boot_id": read_boot_id()})
            recovered = supervisor.recover()
            self.assertEqual(recovered[0]["status"], "INTERRUPTED")
            with self.assertRaises(StateError):
                supervisor.retry(job["job_id"])
            retried = supervisor.retry(job["job_id"], force=True)
            self.assertEqual(retried["status"], "QUEUED")
            self.assertEqual(retried["attempts"], 2)
            self.assertTrue(Path(retried["snapshot_path"]).is_file())

    def test_recovery_finds_process_before_pid_registration(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "pass"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            token = "test-prelaunch-token-7f2b4c"
            supervisor.store.transition(job["job_id"], {"QUEUED"}, "ADMITTED", {"run_token": token})
            supervisor.store.transition(job["job_id"], {"ADMITTED"}, "RUNNING")
            env = {**os.environ, "LAP_JOB_ID": job["job_id"], "LAP_RUN_TOKEN": token}
            process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                        env=env, start_new_session=True,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                recovered = supervisor.recover()
                self.assertEqual(recovered[0]["status"], "INTERRUPTED")
                process.wait(timeout=3)
                self.assertIsNotNone(process.returncode)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=3)

    def test_restore_verifies_latest_attempt_manifest(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "raise SystemExit(1)"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            supervisor.store.transition(job["job_id"], {"QUEUED"}, "ADMITTED")
            supervisor.store.transition(job["job_id"], {"ADMITTED"}, "FAILED", {"last_error": "test"})
            retried = supervisor.retry(job["job_id"], force=False)
            self.assertIsNotNone(retried)
            workspace.joinpath("keep.txt").write_text("changed after snapshot", encoding="utf-8")
            restored = supervisor.restore(job["job_id"], base / "restored", attempt=2)
            self.assertTrue(restored["manifest_verified"])
            self.assertEqual((base / "restored" / "keep.txt").read_text(), "must not disappear\n")

    def test_worker_agent_cannot_set_completion_by_claim(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            script = workspace / "worker.py"
            script.write_text("print('I am complete')\n", encoding="utf-8")
            spec_data = make_spec(workspace, [sys.executable, "worker.py"])
            spec_data["acceptance"]["checks"][0]["argv"] = [sys.executable, "-c", "raise SystemExit(1)"]
            spec = JobSpec.from_dict(spec_data)
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(job["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "FAILED")

    def test_failed_worker_persists_failure_evidence(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "raise SystemExit(7)"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(job["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "FAILED")
            evidence_path = Path(result["evidence_path"])
            self.assertTrue(evidence_path.is_file())
            evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
            self.assertEqual(evidence["completion"], "INCOMPLETE")
            self.assertEqual(evidence["worker_result"]["exit_code"], 7)
            self.assertFalse(evidence["requirement_traceability"]["REQ-001"]["passed"])
            self.assertTrue(evidence["worker_result"]["log_sha256"])

    def test_modifying_protected_acceptance_assets_blocks_completion(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            worker = workspace / "worker.py"
            worker.write_text(
                "from pathlib import Path\n"
                "Path('src/result.py').write_text('42\\n', encoding='utf-8')\n"
                "Path('keep.txt').write_text('tampered\\n', encoding='utf-8')\n",
                encoding="utf-8",
            )
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "worker.py"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(job["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "FAILED")
            evidence = json.loads(Path(result["evidence_path"]).read_text(encoding="utf-8"))
            protected = next(x for x in evidence["checks"] if x["id"] == "INTEGRITY-PROTECTED-PATHS-UNCHANGED")
            self.assertFalse(protected["passed"])
            self.assertIn("keep.txt", protected["changed_paths"])

    def test_untracked_detached_child_keeps_job_in_needs_recovery(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            pid_file = base / "detached-child.pid"
            child_code = (
                "import os,time; "
                f"open({str(pid_file)!r},'w').write(str(os.getpid())); "
                "time.sleep(30)"
            )
            script = workspace / "worker.py"
            script.write_text(
                "import os,subprocess,sys\n"
                "env=os.environ.copy(); env.pop('LAP_RUN_TOKEN', None)\n"
                f"subprocess.Popen([sys.executable, '-c', {child_code!r}], env=env, start_new_session=True)\n",
                encoding="utf-8",
            )
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "worker.py"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            result = asyncio.run(supervisor.run_job(job["job_id"], unsafe_unsandboxed=True))
            self.assertEqual(result["status"], "NEEDS_RECOVERY")
            self.assertEqual(result["cleanup_uncertain"], 1)
            self.assertNotEqual(result["status"], "COMPLETED")
            child_pid = int(pid_file.read_text(encoding="ascii"))
            try:
                os.kill(child_pid, 9)
            except ProcessLookupError:
                pass

    def test_recovery_does_not_kill_unrelated_reused_process_group(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            supervisor = self._supervisor(base / "state")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "pass"]))
            job = supervisor.submit(spec)
            process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                                       start_new_session=True, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            try:
                supervisor.store.transition(job["job_id"], {"QUEUED"}, "ADMITTED")
                supervisor.store.transition(job["job_id"], {"ADMITTED"}, "RUNNING",
                                             {"pid": process.pid, "pgid": process.pid,
                                              "process_start_ticks": 1, "boot_id": read_boot_id()})
                recovered = supervisor.recover()[0]
                self.assertEqual(recovered["status"], "NEEDS_RECOVERY")
                self.assertTrue(process.poll() is None, "stale PID identity must not terminate an unrelated process")
                self.assertEqual(recovered["cleanup_uncertain"], 1)
            finally:
                process.terminate()
                process.wait(timeout=3)
            resolved = supervisor.resolve_recovery(job["job_id"], True)
            self.assertEqual(resolved["status"], "INTERRUPTED")

    def test_cleanup_uncertain_requires_operator_confirmation(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "pass"]))
            supervisor = self._supervisor(base / "state")
            job = supervisor.submit(spec)
            supervisor.store.transition(job["job_id"], {"QUEUED"}, "ADMITTED",
                                        {"run_token": "test-uncertain-token", "cleanup_uncertain": 1})
            supervisor.store.transition(job["job_id"], {"ADMITTED"}, "NEEDS_RECOVERY",
                                        {"last_error": "unknown detached descendant"})
            recovered = supervisor.recover()
            self.assertEqual(recovered[0]["status"], "NEEDS_RECOVERY")
            with self.assertRaises(StateError):
                supervisor.resolve_recovery(job["job_id"], False)
            resolved = supervisor.resolve_recovery(job["job_id"], True)
            self.assertEqual(resolved["status"], "INTERRUPTED")
            self.assertEqual(resolved["cleanup_uncertain"], 0)


if __name__ == "__main__":
    unittest.main()
