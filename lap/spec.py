# filename: lap/spec.py
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import SpecError

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")
_ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PROTECTED_ENV = {"HOME", "PATH", "TMPDIR", "PYTHONPATH", "LD_PRELOAD", "LD_LIBRARY_PATH"}


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"{label} must be a non-empty string")
    if "\x00" in value:
        raise SpecError(f"{label} contains a NUL byte")
    return value


def _argv(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise SpecError(f"{label} must be a non-empty argv array; shell strings are not accepted")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item or "\x00" in item:
            raise SpecError(f"{label}[{index}] must be a non-empty string without NUL")
        result.append(item)
    return result


@dataclass(frozen=True)
class JobSpec:
    job_id: str
    title: str
    workspace: Path
    worker_id: str
    command: list[str]
    timeout_seconds: int
    network_access: bool
    env: dict[str, str]
    idempotent: bool
    requirements: list[dict[str, Any]]
    acceptance: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JobSpec":
        if not isinstance(data, dict):
            raise SpecError("Job spec root must be a JSON object")
        job_id = str(data.get("job_id") or uuid.uuid4())
        if not _ID.fullmatch(job_id):
            raise SpecError("job_id must contain 1-96 safe identifier characters")
        title = _nonempty_string(data.get("title"), "title")
        workspace_raw = _nonempty_string(data.get("workspace"), "workspace")
        try:
            workspace = Path(workspace_raw).expanduser().resolve(strict=True)
        except OSError as exc:
            raise SpecError(f"workspace cannot be resolved: {exc}") from exc
        if not workspace.is_dir():
            raise SpecError("workspace must be an existing directory")
        worker_id = _nonempty_string(data.get("worker_id", "implementation-worker"), "worker_id")
        command = _argv(data.get("command"), "command")
        timeout = data.get("timeout_seconds", 3600)
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 86400:
            raise SpecError("timeout_seconds must be an integer from 1 through 86400")
        network_access = data.get("network_access", False)
        if not isinstance(network_access, bool):
            raise SpecError("network_access must be a boolean")
        idempotent = data.get("idempotent", False)
        if not isinstance(idempotent, bool):
            raise SpecError("idempotent must be a boolean")
        env_raw = data.get("env", {})
        if not isinstance(env_raw, dict):
            raise SpecError("env must be an object")
        env: dict[str, str] = {}
        for key, value in env_raw.items():
            if not isinstance(key, str) or not _ENV_KEY.fullmatch(key) or key in _PROTECTED_ENV or key.startswith("LAP_"):
                raise SpecError(f"environment variable {key!r} is invalid or reserved")
            if not isinstance(value, str) or "\x00" in value:
                raise SpecError(f"env.{key} must be a string without NUL")
            env[key] = value

        requirements = data.get("requirements")
        if not isinstance(requirements, list) or not requirements:
            raise SpecError("requirements must be a non-empty array of {id, description, failure_ids}")
        req_ids: set[str] = set()
        normalized_requirements: list[dict[str, Any]] = []
        for req in requirements:
            if not isinstance(req, dict):
                raise SpecError("each requirement must be an object")
            req_id = _nonempty_string(req.get("id"), "requirement.id")
            if not _ID.fullmatch(req_id) or req_id in req_ids:
                raise SpecError(f"invalid or duplicate requirement id: {req_id}")
            description = _nonempty_string(req.get("description"), f"{req_id}.description")
            failure_ids = req.get("failure_ids", [])
            if not isinstance(failure_ids, list) or any(
                not isinstance(x, str) or not re.fullmatch(r"F-[0-9]{3}", x) for x in failure_ids
            ):
                raise SpecError(f"{req_id}.failure_ids must be an array of F-NNN identifiers")
            req_ids.add(req_id)
            normalized_requirements.append({"id": req_id, "description": description, "failure_ids": failure_ids})

        acceptance = data.get("acceptance")
        if not isinstance(acceptance, dict):
            raise SpecError("acceptance must be an object")
        required_paths = acceptance.get("required_paths", [])
        protected_paths = acceptance.get("protected_paths", [])
        allowed_deletions = acceptance.get("allowed_deletions", [])
        if not isinstance(required_paths, list) or not required_paths or any(not isinstance(p, str) or not p for p in required_paths):
            raise SpecError("acceptance.required_paths must contain at least one non-empty relative documentation/deliverable path")
        if not isinstance(protected_paths, list) or not protected_paths or any(not isinstance(p, str) or not p for p in protected_paths):
            raise SpecError("acceptance.protected_paths must name at least one tests/reviewer/contract path to protect")
        if not isinstance(allowed_deletions, list) or any(not isinstance(p, str) or not p for p in allowed_deletions):
            raise SpecError("acceptance.allowed_deletions must be an array of exact relative paths")
        for label, paths in (("required_paths", required_paths), ("protected_paths", protected_paths), ("allowed_deletions", allowed_deletions)):
            for p in paths:
                if (Path(p).is_absolute() or Path(p) == Path(".") or ".." in Path(p).parts
                        or any(ch in p for ch in "*?[]")):
                    raise SpecError(f"acceptance.{label} contains an unsafe or non-exact path: {p}")

        normalized_protected = [Path(item).as_posix().rstrip("/") for item in protected_paths]
        if len(set(normalized_protected)) != len(normalized_protected):
            raise SpecError("acceptance.protected_paths cannot contain duplicates")
        for index, item in enumerate(normalized_protected):
            if any(other != item and item.startswith(other + "/") for other in normalized_protected):
                raise SpecError("acceptance.protected_paths cannot contain a path nested under another protected path")

        for protected in protected_paths:
            target = (workspace / protected).resolve(strict=True)
            try:
                target.relative_to(workspace)
            except ValueError as exc:
                raise SpecError(f"acceptance.protected_paths escapes the workspace: {protected}") from exc
            if not target.is_file() and not target.is_dir():
                raise SpecError(f"acceptance.protected_paths entry is not a file/directory: {protected}")

        deletion_approvals = acceptance.get("deletion_approvals", [])
        if not isinstance(deletion_approvals, list):
            raise SpecError("acceptance.deletion_approvals must be an array")
        approved_paths: set[str] = set()
        normalized_deletion_approvals: list[dict[str, str]] = []
        for approval in deletion_approvals:
            if not isinstance(approval, dict):
                raise SpecError("each deletion approval must be an object")
            path = _nonempty_string(approval.get("path"), "deletion_approval.path")
            reason = _nonempty_string(approval.get("reason"), f"deletion_approval[{path}].reason")
            decision_id = _nonempty_string(approval.get("decision_id"), f"deletion_approval[{path}].decision_id")
            approved_by = _nonempty_string(approval.get("approved_by"), f"deletion_approval[{path}].approved_by")
            if Path(path).is_absolute() or ".." in Path(path).parts or any(ch in path for ch in "*?[]"):
                raise SpecError(f"deletion approval contains an unsafe or non-exact path: {path}")
            if path in approved_paths:
                raise SpecError(f"duplicate deletion approval for {path}")
            approved_paths.add(path)
            normalized_deletion_approvals.append({"path": path, "reason": reason,
                                                   "decision_id": decision_id, "approved_by": approved_by})
        if set(allowed_deletions) != approved_paths:
            raise SpecError("every allowed_deletions path must have exactly one explicit decision/reason/approver record")

        checks = acceptance.get("checks")
        if not isinstance(checks, list) or not checks:
            raise SpecError("acceptance.checks must contain at least one required behavioral check")
        covered: set[str] = set()
        check_ids: set[str] = set()
        normalized_checks: list[dict[str, Any]] = []
        has_behavioral = False
        for check in checks:
            if not isinstance(check, dict):
                raise SpecError("each acceptance check must be an object")
            check_id = _nonempty_string(check.get("id"), "check.id")
            if not _ID.fullmatch(check_id) or check_id in check_ids:
                raise SpecError(f"invalid or duplicate acceptance check id: {check_id}")
            kind = check.get("kind")
            if kind not in {"command", "file_exists", "file_contains"}:
                raise SpecError(f"{check_id}.kind must be command, file_exists, or file_contains")
            requirement_ids = check.get("requirement_ids", [])
            if not isinstance(requirement_ids, list) or not requirement_ids:
                raise SpecError(f"{check_id}.requirement_ids must cover one or more requirements")
            unknown = set(requirement_ids) - req_ids
            if unknown:
                raise SpecError(f"{check_id} references unknown requirements: {sorted(unknown)}")
            required_flag = check.get("required", True)
            if required_flag:
                covered.update(requirement_ids)
            if not isinstance(required_flag, bool):
                raise SpecError(f"{check_id}.required must be a boolean")
            item: dict[str, Any] = {"id": check_id, "kind": kind, "requirement_ids": requirement_ids,
                                    "required": required_flag}
            if kind == "command":
                item["argv"] = _argv(check.get("argv"), f"{check_id}.argv")
                role = check.get("role", "behavioral")
                if role not in {"behavioral", "regression", "security", "documentation", "performance"}:
                    raise SpecError(f"{check_id}.role is invalid")
                item["role"] = role
                has_behavioral |= role == "behavioral"
                command_timeout = check.get("timeout_seconds", 300)
                if not isinstance(command_timeout, int) or isinstance(command_timeout, bool) or not 1 <= command_timeout <= 3600:
                    raise SpecError(f"{check_id}.timeout_seconds must be from 1 through 3600")
                item["timeout_seconds"] = command_timeout
            else:
                path = _nonempty_string(check.get("path"), f"{check_id}.path")
                if Path(path).is_absolute() or ".." in Path(path).parts:
                    raise SpecError(f"{check_id}.path must be workspace-relative")
                item["path"] = path
                if kind == "file_contains":
                    item["text"] = _nonempty_string(check.get("text"), f"{check_id}.text")
            check_ids.add(check_id)
            normalized_checks.append(item)
        if not has_behavioral:
            raise SpecError("at least one command check with role='behavioral' is required")
        uncovered = req_ids - covered
        if uncovered:
            raise SpecError(f"requirements lack acceptance-check traceability: {sorted(uncovered)}")

        review = acceptance.get("review")
        if not isinstance(review, dict):
            raise SpecError("acceptance.review is mandatory; completion requires a separate review command")
        reviewer_id = _nonempty_string(review.get("reviewer_id"), "acceptance.review.reviewer_id")
        if reviewer_id == worker_id:
            raise SpecError("reviewer_id must differ from worker_id")
        review_req_ids = review.get("requirement_ids", [])
        if not isinstance(review_req_ids, list) or set(review_req_ids) != req_ids:
            raise SpecError("acceptance.review.requirement_ids must cover every declared requirement")
        review_argv = _argv(review.get("argv"), "acceptance.review.argv")
        if review_argv == command:
            raise SpecError("review command must be distinct from the worker command")
        review_timeout = review.get("timeout_seconds", 300)
        if not isinstance(review_timeout, int) or isinstance(review_timeout, bool) or not 1 <= review_timeout <= 3600:
            raise SpecError("acceptance.review.timeout_seconds must be from 1 through 3600")

        normalized_acceptance = {
            "required_paths": required_paths,
            "protected_paths": protected_paths,
            "allowed_deletions": allowed_deletions,
            "deletion_approvals": normalized_deletion_approvals,
            "checks": normalized_checks,
            "review": {"reviewer_id": reviewer_id, "requirement_ids": review_req_ids,
                       "argv": review_argv, "timeout_seconds": review_timeout},
        }
        return cls(job_id, title, workspace, worker_id, command, timeout, network_access,
                   env, idempotent, normalized_requirements, normalized_acceptance)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id, "title": self.title, "workspace": str(self.workspace),
            "worker_id": self.worker_id, "command": self.command,
            "timeout_seconds": self.timeout_seconds, "network_access": self.network_access,
            "env": self.env, "idempotent": self.idempotent,
            "requirements": self.requirements, "acceptance": self.acceptance,
        }


def load_spec(path: Path) -> JobSpec:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"cannot read job spec {path}: {exc}") from exc
    return JobSpec.from_dict(data)
