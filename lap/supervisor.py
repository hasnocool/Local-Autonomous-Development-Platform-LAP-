# filename: lap/supervisor.py
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any

from .errors import AdmissionError, LockError, RecoveryRequired, StateError, WorkspaceError
from .runner import run_command, terminate_process_group
from .spec import JobSpec
from .storage import Store
from .util import (atomic_write_json, linux_process_group_exists, linux_process_info,
                   process_groups_for_token, read_boot_id, sha256_file, utc_now)
from .workspace import check_path_in_workspace, create_snapshot, inventory_workspace, restore_snapshot, validate_workspace

DEFAULT_POLICY = {
    "max_log_bytes": 10485760,
    "max_snapshot_bytes": 2147483648,
    "min_available_memory_mb": 3072,
    "min_free_disk_mb": 2048,
    "max_parallel_jobs": 1,
    "max_attempts": 5,
}


class FileLock:
    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        try:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.handle.close()
            raise LockError(f"execution lock is already held: {self.path.name}") from exc
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.handle:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()


class Supervisor:
    def __init__(self, state_dir: Path):
        if os.name != "posix" or not Path("/proc/sys/kernel/random/boot_id").is_file():
            raise StateError("LAP v0.1 requires Linux with /proc process identity and boot-id support")
        self.state_dir = state_dir.expanduser().resolve(strict=False)
        self.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.state_dir.chmod(0o700)
        except OSError:
            pass
        self.store = Store(self.state_dir)
        self.policy_path = self.state_dir / "policy.json"
        if not self.policy_path.exists():
            atomic_write_json(self.policy_path, DEFAULT_POLICY)
        try:
            self.policy = {**DEFAULT_POLICY, **json.loads(self.policy_path.read_text(encoding="utf-8"))}
        except (OSError, json.JSONDecodeError) as exc:
            raise StateError(f"cannot read policy file {self.policy_path}: {exc}") from exc
        for key in DEFAULT_POLICY:
            if not isinstance(self.policy[key], int) or self.policy[key] <= 0:
                raise StateError(f"policy {key} must be a positive integer")
        if self.policy["max_parallel_jobs"] != 1:
            raise StateError("v0.1 supports exactly one active job; max_parallel_jobs must remain 1")
        self.snapshots_dir = self.state_dir / "snapshots"
        self.logs_dir = self.state_dir / "logs"
        self.evidence_dir = self.state_dir / "evidence"
        self.locks_dir = self.state_dir / "locks"
        for path in (self.snapshots_dir, self.logs_dir, self.evidence_dir, self.locks_dir):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)

    def submit(self, spec: JobSpec) -> dict[str, Any]:
        workspace = validate_workspace(spec.workspace, self.state_dir)
        if workspace != spec.workspace:
            raise WorkspaceError("workspace path changed during validation")
        job_id = spec.job_id
        snapshot_path = self.snapshots_dir / f"{job_id}-attempt-0001.tar"
        snapshot_path, baseline = create_snapshot(workspace, snapshot_path, self.policy["max_snapshot_bytes"])
        snapshot_sha256 = sha256_file(snapshot_path)
        log_path = self.logs_dir / f"{job_id}-worker-001.log"
        evidence_path = self.evidence_dir / f"{job_id}-attempt-001.json"
        try:
            self.store.create_job(spec.to_dict(), baseline, snapshot_path, log_path, evidence_path)
        except BaseException:
            snapshot_path.unlink(missing_ok=True)
            raise
        self.store.event(job_id, "BASELINE_CAPTURED", {
            "file_count": baseline["file_count"], "total_bytes": baseline["total_bytes"],
            "git_head": self._git_head(workspace), "snapshot_sha256": snapshot_sha256,
        })
        return self.store.get_job(job_id)  # type: ignore[return-value]

    @staticmethod
    def _git_head(workspace: Path) -> str | None:
        import subprocess
        try:
            result = subprocess.run(["git", "-C", str(workspace), "rev-parse", "HEAD"],
                                    capture_output=True, text=True, timeout=3, check=False)
            return result.stdout.strip() if result.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    def _write_failure_evidence(self, job: dict[str, Any], spec: dict[str, Any],
                                stage: str, error: str,
                                worker_result: Any | None = None) -> dict[str, Any]:
        evidence = {
            "schema_version": 1, "job_id": job["job_id"], "attempt": job["attempts"],
            "generated_at": utc_now(), "worker_id": spec["worker_id"],
            "stage": stage, "error": error,
            "worker_result": worker_result.to_dict() if worker_result else None,
            "checks": [], "completion": "INCOMPLETE",
            "requirement_traceability": {
                requirement["id"]: {
                    "description": requirement["description"],
                    "failure_ids": requirement["failure_ids"],
                    "checks": [], "passed": False,
                } for requirement in spec["requirements"]
            },
        }
        destination = Path(job["evidence_path"])
        try:
            atomic_write_json(destination, evidence)
            return {"evidence_path": str(destination), "evidence_sha256": sha256_file(destination)}
        except OSError as exc:
            return {"evidence_error": f"{type(exc).__name__}: {exc}"}

    def _resource_admission(self, workspace: Path) -> None:
        available_mb = None
        try:
            for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
                if line.startswith("MemAvailable:"):
                    available_mb = int(line.split()[1]) // 1024
                    break
        except (OSError, ValueError):
            pass
        if available_mb is not None and available_mb < self.policy["min_available_memory_mb"]:
            raise AdmissionError(
                f"only {available_mb} MiB RAM is available; policy requires "
                f"{self.policy['min_available_memory_mb']} MiB"
            )
        free_mb = shutil.disk_usage(workspace).free // (1024 * 1024)
        if free_mb < self.policy["min_free_disk_mb"]:
            raise AdmissionError(
                f"only {free_mb} MiB disk is free; policy requires {self.policy['min_free_disk_mb']} MiB"
            )
        if hasattr(os, "getloadavg"):
            load1 = os.getloadavg()[0]
            cpus = os.cpu_count() or 1
            if load1 > cpus * 4:
                raise AdmissionError(f"host load average is too high for admission: {load1:.2f} on {cpus} CPUs")

    async def run_job(self, job_id: str, unsafe_unsandboxed: bool = False) -> dict[str, Any]:
        with FileLock(self.locks_dir / "global-execution.lock"), FileLock(self.locks_dir / f"{job_id}.lock"):
            job = await asyncio.to_thread(self.store.get_job, job_id)
            if not job:
                raise StateError(f"unknown job: {job_id}")
            if job["status"] != "QUEUED":
                raise StateError(f"job must be QUEUED to run; current state is {job['status']}")
            spec = job["spec"]
            workspace = Path(job["workspace"]).resolve(strict=True)
            validate_workspace(workspace, self.state_dir)
            await asyncio.to_thread(self._resource_admission, workspace)
            worker_token = secrets.token_urlsafe(32)
            await asyncio.to_thread(
                self.store.transition, job_id, {"QUEUED"}, "ADMITTED",
                {"run_token": worker_token}, "RESOURCE_ADMITTED", {"policy": self.policy}
            )
            await asyncio.to_thread(self.store.event, job_id, "EXECUTION_MODE", {
                "sandboxed": not unsafe_unsandboxed,
                "network_access": spec["network_access"],
            })

            async def spawned(pid: int, pgid: int, start_ticks: int | None, boot_id: str | None) -> None:
                current = await asyncio.to_thread(self.store.get_job, job_id)
                assert current is not None
                expected = {current["status"]}
                next_status = "RUNNING" if current["status"] == "ADMITTED" else "VERIFYING"
                await asyncio.to_thread(
                    self.store.transition, job_id, expected, next_status,
                    {"pid": pid, "pgid": pgid, "process_start_ticks": start_ticks, "boot_id": boot_id},
                    "PROCESS_STARTED", {"pid": pid, "pgid": pgid, "phase": next_status}
                )

            try:
                worker_log = Path(job["log_path"])
                worker_result = await run_command(
                    spec["command"], workspace, worker_log, spec["timeout_seconds"],
                    spec["network_access"],
                    {**spec["env"], "LAP_JOB_ID": job_id, "LAP_RUN_TOKEN": worker_token,
                     "LAP_PROTECTED_PATHS": json.dumps(spec["acceptance"]["protected_paths"])},
                    unsafe_unsandboxed, self.policy["max_log_bytes"], spawned,
                )
                current = await asyncio.to_thread(self.store.get_job, job_id)
                assert current is not None
                if current["status"] == "CANCELLED":
                    return current
                if not worker_result.cleanup_confirmed:
                    reason = "worker process group could not be confirmed stopped"
                    failure_evidence = await asyncio.to_thread(
                        self._write_failure_evidence, job, spec, "worker_cleanup", reason, worker_result
                    )
                    await asyncio.to_thread(
                        self.store.transition, job_id, {"RUNNING"}, "NEEDS_RECOVERY",
                        {"last_error": reason,
                         "cleanup_uncertain": int(worker_result.untracked_descendant)},
                        "WORKER_CLEANUP_UNCONFIRMED",
                        {"result": worker_result.to_dict(), **failure_evidence}
                    )
                    return await asyncio.to_thread(self.store.get_job, job_id)  # type: ignore[return-value]
                if worker_result.timed_out or worker_result.exit_code != 0:
                    reason = "worker command timed out" if worker_result.timed_out else \
                             f"worker command exited with status {worker_result.exit_code}"
                    failure_evidence = await asyncio.to_thread(
                        self._write_failure_evidence, job, spec, "worker_execution", reason, worker_result
                    )
                    await asyncio.to_thread(
                        self.store.transition, job_id, {"RUNNING"}, "FAILED",
                        {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
                         "run_token": None, "exit_code": worker_result.exit_code, "last_error": reason},
                        "WORKER_FAILED", {"reason": reason, "result": worker_result.to_dict(), **failure_evidence}
                    )
                    return await asyncio.to_thread(self.store.get_job, job_id)  # type: ignore[return-value]
                await asyncio.to_thread(
                    self.store.transition, job_id, {"RUNNING"}, "VERIFYING",
                    {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
                     "run_token": None, "exit_code": worker_result.exit_code, "last_error": None},
                    "WORKER_EXITED_SUCCESSFULLY", worker_result.to_dict()
                )
                evidence = await self._run_acceptance(job, spec, workspace, worker_result,
                                                      unsafe_unsandboxed, spawned)
                failed = [item for item in evidence["checks"] if item["required"] and not item["passed"]]
                if failed:
                    reason = "acceptance gate failed: " + ", ".join(item["id"] for item in failed)
                    evidence["completion"] = "REJECTED"
                    await asyncio.to_thread(atomic_write_json, Path(job["evidence_path"]), evidence)
                    evidence_hash = await asyncio.to_thread(sha256_file, Path(job["evidence_path"]))
                    await asyncio.to_thread(
                        self.store.transition, job_id, {"VERIFYING"}, "FAILED",
                        {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
                         "run_token": None, "last_error": reason},
                        "COMPLETION_REJECTED", {"failed_checks": [x["id"] for x in failed],
                                                "evidence_path": job["evidence_path"],
                                                "evidence_sha256": evidence_hash}
                    )
                else:
                    evidence["completion"] = "VERIFIED"
                    await asyncio.to_thread(atomic_write_json, Path(job["evidence_path"]), evidence)
                    evidence_hash = await asyncio.to_thread(sha256_file, Path(job["evidence_path"]))
                    await asyncio.to_thread(
                        self.store.transition, job_id, {"VERIFYING"}, "COMPLETED",
                        {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
                         "run_token": None, "last_error": None},
                        "COMPLETION_VERIFIED", {"evidence_path": job["evidence_path"],
                                                 "evidence_sha256": evidence_hash}
                    )
                return await asyncio.to_thread(self.store.get_job, job_id)  # type: ignore[return-value]
            except asyncio.CancelledError:
                current = await asyncio.to_thread(self.store.get_job, job_id)
                if current and current["status"] in {"ADMITTED", "RUNNING", "VERIFYING"}:
                    failure_evidence = await asyncio.to_thread(
                        self._write_failure_evidence, job, spec, "supervisor_cancelled", "supervisor task cancelled"
                    )
                    groups = {current["pgid"]} if current.get("pgid") and current.get("boot_id") == read_boot_id() else set()
                    if current.get("run_token"):
                        groups |= await asyncio.to_thread(process_groups_for_token, current["run_token"])
                    for group_id in groups:
                        await terminate_process_group(group_id, read_boot_id())
                    remains = any([await asyncio.to_thread(linux_process_group_exists, group_id)
                                   for group_id in groups])
                    cleanup_uncertain = bool(current.get("cleanup_uncertain"))
                    new_status = "NEEDS_RECOVERY" if remains or cleanup_uncertain else "INTERRUPTED"
                    fields = {"last_error": "supervisor task cancelled",
                              "cleanup_uncertain": int(cleanup_uncertain)}
                    if not remains and not cleanup_uncertain:
                        fields.update({"pid": None, "pgid": None, "process_start_ticks": None,
                                       "boot_id": None, "run_token": None})
                    await asyncio.to_thread(
                        self.store.transition, job_id, {current["status"]}, new_status,
                        fields, "SUPERVISOR_CANCELLED",
                        {"process_group_remaining": remains, "cleanup_uncertain": cleanup_uncertain,
                         **failure_evidence}
                    )
                raise
            except BaseException as exc:
                current = await asyncio.to_thread(self.store.get_job, job_id)
                if current and current["status"] in {"ADMITTED", "RUNNING", "VERIFYING"}:
                    failure_evidence = await asyncio.to_thread(
                        self._write_failure_evidence, job, spec, "supervisor_error",
                        f"{type(exc).__name__}: {exc}"
                    )
                    groups = {current["pgid"]} if current.get("pgid") and current.get("boot_id") == read_boot_id() else set()
                    if current.get("run_token"):
                        groups |= await asyncio.to_thread(process_groups_for_token, current["run_token"])
                    remains = any([await asyncio.to_thread(linux_process_group_exists, group_id)
                                   for group_id in groups])
                    cleanup_uncertain = isinstance(exc, RecoveryRequired) and not remains
                    uncertain = isinstance(exc, RecoveryRequired) or remains
                    new_status = "NEEDS_RECOVERY" if uncertain else "FAILED"
                    fields = {"last_error": f"{type(exc).__name__}: {exc}",
                              "cleanup_uncertain": int(cleanup_uncertain)}
                    if not remains and not cleanup_uncertain:
                        fields.update({"pid": None, "pgid": None, "process_start_ticks": None,
                                       "boot_id": None, "run_token": None})
                    await asyncio.to_thread(
                        self.store.transition, job_id, {current["status"]}, new_status,
                        fields, "SUPERVISOR_RECOVERY_REQUIRED" if uncertain else "SUPERVISOR_ERROR",
                        {"error": repr(exc), "process_group_remaining": remains,
                         "cleanup_uncertain": cleanup_uncertain, **failure_evidence}
                    )
                raise

    @staticmethod
    def _evaluate_file_check(workspace: Path, check: dict[str, Any]) -> tuple[bool, str | None]:
        path = check_path_in_workspace(workspace, check["path"])
        if not path.is_file():
            return False, None
        if check["kind"] == "file_exists":
            return True, None
        if path.stat().st_size > 5 * 1024 * 1024:
            return False, "file exceeds 5 MiB content-check limit"
        try:
            return check["text"] in path.read_text(encoding="utf-8"), None
        except (OSError, UnicodeError) as exc:
            return False, str(exc)

    async def _run_acceptance(self, job: dict[str, Any], spec: dict[str, Any], workspace: Path,
                              worker_result: Any, unsafe_unsandboxed: bool,
                              spawned) -> dict[str, Any]:
        acceptance = spec["acceptance"]
        baseline = job["baseline"]
        allowed_deletions = acceptance["allowed_deletions"]
        checks: list[dict[str, Any]] = []

        current_manifest = await asyncio.to_thread(inventory_workspace, workspace)
        current_names = set(current_manifest["files"])
        baseline_names = set(baseline["files"])
        deleted = [relative for relative in baseline_names - current_names if relative not in allowed_deletions]
        modified = sorted(
            relative for relative in (baseline_names & current_names)
            if baseline["files"][relative] != current_manifest["files"][relative]
        )
        added = sorted(current_names - baseline_names)
        approved_deleted = sorted(relative for relative in baseline_names - current_names
                                  if relative in allowed_deletions)
        approvals = {item["path"]: item for item in acceptance.get("deletion_approvals", [])}
        checks.append({"id": "INTEGRITY-NO-UNDECLARED-DELETIONS", "kind": "baseline_integrity",
                       "requirement_ids": [r["id"] for r in spec["requirements"]],
                       "required": True, "passed": not deleted, "deleted_paths": sorted(deleted),
                       "approved_deleted_paths": approved_deleted,
                       "deletion_decisions": [approvals[path] for path in approved_deleted],
                       "modified_paths": modified, "added_paths": added,
                       "baseline_file_count": baseline["file_count"],
                       "current_file_count": current_manifest["file_count"]})

        for relative in acceptance["required_paths"]:
            try:
                path = await asyncio.to_thread(check_path_in_workspace, workspace, relative)
                passed = await asyncio.to_thread(path.is_file)
                path_error = None
            except WorkspaceError as exc:
                passed = False
                path_error = str(exc)
            checks.append({"id": f"DOC-PATH:{relative}", "kind": "required_path",
                           "requirement_ids": [r["id"] for r in spec["requirements"]],
                           "required": True, "passed": passed, "path": relative,
                           "error": path_error})

        attempt = job["attempts"]
        for check in acceptance["checks"]:
            result: dict[str, Any] = {"id": check["id"], "kind": check["kind"],
                                      "requirement_ids": check["requirement_ids"],
                                      "required": check["required"], "passed": False}
            if check["kind"] in {"file_exists", "file_contains"}:
                result["path"] = check["path"]
                try:
                    result["passed"], file_error = await asyncio.to_thread(
                        self._evaluate_file_check, workspace, check
                    )
                    if file_error:
                        result["error"] = file_error
                except WorkspaceError as exc:
                    result["passed"] = False
                    result["error"] = str(exc)
            else:
                check_token = secrets.token_urlsafe(32)
                await asyncio.to_thread(
                    self.store.transition, job["job_id"], {"VERIFYING"}, "VERIFYING",
                    {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
                     "run_token": check_token}, "CHECK_LAUNCH_INTENT",
                    {"check_id": check["id"]}
                )
                log_path = self.logs_dir / f"{job['job_id']}-attempt-{attempt:03d}-{check['id']}.log"
                command_result = await run_command(
                    check["argv"], workspace, log_path, check["timeout_seconds"],
                    spec["network_access"],
                    {**spec["env"], "LAP_JOB_ID": job["job_id"], "LAP_RUN_TOKEN": check_token,
                     "LAP_PROTECTED_PATHS": json.dumps(acceptance["protected_paths"])},
                    unsafe_unsandboxed, self.policy["max_log_bytes"], spawned,
                )
                result["command"] = command_result.to_dict()
                if not command_result.cleanup_confirmed:
                    raise RecoveryRequired(f"process group for acceptance check {check['id']} remains active")
                result["passed"] = not command_result.timed_out and command_result.exit_code == 0
            checks.append(result)

        review = acceptance["review"]
        review_token = secrets.token_urlsafe(32)
        await asyncio.to_thread(
            self.store.transition, job["job_id"], {"VERIFYING"}, "VERIFYING",
            {"pid": None, "pgid": None, "process_start_ticks": None, "boot_id": None,
             "run_token": review_token}, "REVIEW_LAUNCH_INTENT",
            {"reviewer_id": review["reviewer_id"]}
        )
        review_log = self.logs_dir / f"{job['job_id']}-attempt-{attempt:03d}-independent-review.log"
        review_result = await run_command(
            review["argv"], workspace, review_log, review["timeout_seconds"],
            spec["network_access"],
            {**spec["env"], "LAP_JOB_ID": job["job_id"], "LAP_RUN_TOKEN": review_token,
             "LAP_PROTECTED_PATHS": json.dumps(acceptance["protected_paths"])},
            unsafe_unsandboxed, self.policy["max_log_bytes"], spawned,
        )
        if not review_result.cleanup_confirmed:
            raise RecoveryRequired("independent reviewer process group remains active")
        checks.append({"id": "INDEPENDENT-REVIEW", "kind": "review",
                       "reviewer_id": review["reviewer_id"],
                       "requirement_ids": review["requirement_ids"], "required": True,
                       "passed": not review_result.timed_out and review_result.exit_code == 0,
                       "command": review_result.to_dict()})

        final_manifest = await asyncio.to_thread(inventory_workspace, workspace)
        protected = acceptance["protected_paths"]

        def is_protected(relative: str) -> bool:
            return any(relative == prefix or relative.startswith(prefix.rstrip("/") + "/")
                       for prefix in protected)

        baseline_files = baseline["files"]
        final_files = final_manifest["files"]
        protected_changed = sorted(
            relative for relative in set(baseline_files) | set(final_files)
            if is_protected(relative) and baseline_files.get(relative) != final_files.get(relative)
        )
        checks.append({"id": "INTEGRITY-PROTECTED-PATHS-UNCHANGED", "kind": "protected_paths",
                       "requirement_ids": [r["id"] for r in spec["requirements"]],
                       "required": True, "passed": not protected_changed,
                       "protected_paths": protected, "changed_paths": protected_changed})

        traceability = {}
        for requirement in spec["requirements"]:
            relevant = [c for c in checks if requirement["id"] in c.get("requirement_ids", []) and c["required"]]
            traceability[requirement["id"]] = {
                "description": requirement["description"],
                "failure_ids": requirement["failure_ids"],
                "checks": [c["id"] for c in relevant],
                "passed": bool(relevant) and all(c["passed"] for c in relevant),
            }
        return {
            "schema_version": 1, "job_id": job["job_id"], "attempt": attempt,
            "generated_at": utc_now(), "worker_id": spec["worker_id"],
            "worker_result": worker_result.to_dict(), "checks": checks,
            "requirement_traceability": traceability,
            "completion": "PENDING",
        }

    def status(self, job_id: str) -> dict[str, Any]:
        job = self.store.get_job(job_id)
        if not job:
            raise StateError(f"unknown job: {job_id}")
        return job

    def _known_process_groups(self, job: dict[str, Any]) -> set[int]:
        groups: set[int] = set()
        pgid = job.get("pgid")
        pid = job.get("pid")
        if pgid and pid and job.get("boot_id") == read_boot_id():
            identity = linux_process_info(int(pid))
            if (identity and identity["pgrp"] == int(pgid)
                    and identity["start_ticks"] == job.get("process_start_ticks")):
                groups.add(int(pgid))
        if job.get("run_token"):
            groups |= process_groups_for_token(job["run_token"])
        return groups

    @staticmethod
    def _has_unidentified_recorded_group(job: dict[str, Any], groups: set[int]) -> bool:
        pgid = job.get("pgid")
        return bool(
            pgid and job.get("boot_id") == read_boot_id()
            and int(pgid) not in groups and linux_process_group_exists(int(pgid))
        )

    def cancel(self, job_id: str) -> dict[str, Any]:
        job = self.store.get_job(job_id)
        if not job:
            raise StateError(f"unknown job: {job_id}")
        if job["status"] not in {"ADMITTED", "RUNNING", "VERIFYING"}:
            raise StateError(f"job cannot be cancelled from state {job['status']}")
        groups = self._known_process_groups(job)
        for group_id in groups:
            asyncio.run(terminate_process_group(group_id, read_boot_id()))
        remains = any(linux_process_group_exists(group_id) for group_id in groups)
        unidentified_group = self._has_unidentified_recorded_group(job, groups)
        cleanup_uncertain = bool(job.get("cleanup_uncertain")) or unidentified_group
        new_status = "NEEDS_RECOVERY" if remains or cleanup_uncertain else "CANCELLED"
        fields: dict[str, Any] = {
            "last_error": "process cleanup could not be fully confirmed" if remains or cleanup_uncertain else None,
            "cleanup_uncertain": int(cleanup_uncertain),
        }
        if not remains and not cleanup_uncertain:
            fields.update({"pid": None, "pgid": None, "process_start_ticks": None,
                           "boot_id": None, "run_token": None})
        self.store.transition(job_id, {job["status"]}, new_status, fields,
                              event="JOB_CANCELLED" if new_status == "CANCELLED" else "CANCEL_REQUIRES_RECOVERY",
                              details={"remaining_groups": sorted(groups), "cleanup_uncertain": cleanup_uncertain,
                                       "unidentified_recorded_group": unidentified_group})
        return self.status(job_id)

    def recover(self) -> list[dict[str, Any]]:
        results = []
        with FileLock(self.locks_dir / "global-execution.lock"):
            for job in self.store.recoverable_jobs():
                groups = self._known_process_groups(job)
                for group_id in groups:
                    asyncio.run(terminate_process_group(group_id, read_boot_id()))
                remains = any(linux_process_group_exists(group_id) for group_id in groups)
                unidentified_group = self._has_unidentified_recorded_group(job, groups)
                cleanup_uncertain = bool(job.get("cleanup_uncertain")) or unidentified_group
                if remains or cleanup_uncertain:
                    if job["status"] != "NEEDS_RECOVERY":
                        self.store.transition(job["job_id"], {job["status"]}, "NEEDS_RECOVERY",
                                              {"last_error": "process cleanup cannot be confirmed",
                                               "cleanup_uncertain": int(cleanup_uncertain)},
                                              event="RECOVERY_REQUIRED",
                                              details={"previous_status": job["status"],
                                                       "remaining_groups": sorted(groups),
                                                       "cleanup_uncertain": cleanup_uncertain,
                                                       "unidentified_recorded_group": unidentified_group})
                else:
                    self.store.transition(job["job_id"], {job["status"]}, "INTERRUPTED",
                                          {"pid": None, "pgid": None, "process_start_ticks": None,
                                           "boot_id": None, "run_token": None, "cleanup_uncertain": 0,
                                           "last_error": "supervisor restarted; process cleanup confirmed"},
                                          event="JOB_INTERRUPTED",
                                          details={"previous_status": job["status"],
                                                   "remaining_groups": sorted(groups)})
                results.append(self.status(job["job_id"]))
        return results

    def resolve_recovery(self, job_id: str, confirm_no_processes: bool = False) -> dict[str, Any]:
        if not confirm_no_processes:
            raise StateError("explicit --confirm-no-processes acknowledgement is required")
        job = self.store.get_job(job_id)
        if not job:
            raise StateError(f"unknown job: {job_id}")
        if job["status"] != "NEEDS_RECOVERY":
            raise StateError(f"job is not awaiting recovery resolution: {job['status']}")
        groups = self._known_process_groups(job)
        active = sorted(group for group in groups if linux_process_group_exists(group))
        unidentified = self._has_unidentified_recorded_group(job, groups)
        if active or unidentified:
            raise StateError(
                f"cannot resolve while process ownership is unresolved: active_groups={active}, "
                f"unidentified_recorded_group={unidentified}"
            )
        self.store.transition(job_id, {"NEEDS_RECOVERY"}, "INTERRUPTED",
                              {"pid": None, "pgid": None, "process_start_ticks": None,
                               "boot_id": None, "run_token": None, "cleanup_uncertain": 0,
                               "last_error": "operator confirmed no job processes remain"},
                              event="OPERATOR_CONFIRMED_RECOVERY",
                              details={"operator_confirmation": True, "known_groups": sorted(groups)})
        return self.status(job_id)

    def retry(self, job_id: str, force: bool = False) -> dict[str, Any]:
        with FileLock(self.locks_dir / f"{job_id}.lock"):
            job = self.store.get_job(job_id)
            if not job:
                raise StateError(f"unknown job: {job_id}")
            if job["status"] not in {"FAILED", "INTERRUPTED", "CANCELLED"}:
                raise StateError(f"job cannot be retried from state {job['status']}")
            if not job["spec"]["idempotent"] and not force:
                raise StateError("job is not declared idempotent; pass --force only after reviewing possible external side effects")
            next_attempt = job["attempts"] + 1
            if next_attempt > self.policy["max_attempts"]:
                raise StateError("maximum job attempts reached")
            workspace = Path(job["workspace"]).resolve(strict=True)
            validate_workspace(workspace, self.state_dir)
            snapshot_path = self.snapshots_dir / f"{job_id}-attempt-{next_attempt:04d}.tar"
            snapshot_path, attempt_manifest = create_snapshot(workspace, snapshot_path, self.policy["max_snapshot_bytes"])
            self.store.add_snapshot(job_id, next_attempt, snapshot_path, attempt_manifest)
            evidence_path = self.evidence_dir / f"{job_id}-attempt-{next_attempt:03d}.json"
            log_path = self.logs_dir / f"{job_id}-worker-{next_attempt:03d}.log"
            self.store.transition(job_id, {job["status"]}, "QUEUED",
                                  {"attempts": next_attempt, "log_path": str(log_path),
                                   "evidence_path": str(evidence_path), "exit_code": None,
                                   "last_error": None}, event="JOB_REQUEUED",
                                  details={"attempt": next_attempt, "forced_non_idempotent": force})
            return self.status(job_id)

    def restore(self, job_id: str, destination: Path, attempt: int | None = None) -> dict[str, Any]:
        job = self.store.get_job(job_id)
        if not job:
            raise StateError(f"unknown job: {job_id}")
        snapshot = self.store.get_snapshot(job_id, attempt)
        if not snapshot:
            raise StateError(f"no snapshot exists for job {job_id} and attempt {attempt}")
        archive = Path(snapshot["path"])
        restore_snapshot(archive, destination)
        restored_manifest = inventory_workspace(destination)
        if restored_manifest["files"] != snapshot["manifest"]["files"]:
            raise WorkspaceError("restored snapshot does not match its recorded file manifest")
        return {"job_id": job_id, "attempt": snapshot["attempt"], "restored_to": str(destination.resolve()),
                "snapshot_sha256": sha256_file(archive), "manifest_verified": True}
