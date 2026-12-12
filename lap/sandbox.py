# filename: lap/sandbox.py
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .errors import SandboxUnavailable, WorkspaceError
from .util import is_relative_to


def bubblewrap_available() -> bool:
    return shutil.which("bwrap") is not None


def build_sandbox_argv(
    argv: list[str], workspace: Path, network_access: bool,
    env: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Build a fail-closed bubblewrap command.

    The host system paths are mounted read-only; only /workspace and an ephemeral /tmp
    are writable. The workspace's .git metadata is mounted read-only as well.
    """
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise SandboxUnavailable(
            "bubblewrap (bwrap) is not installed. Safe execution is fail-closed; install bubblewrap "
            "or explicitly pass --unsafe-unsandboxed for a trusted local command."
        )
    root = workspace.resolve(strict=True)
    command = [bwrap, "--die-with-parent", "--new-session", "--unshare-all"]
    if network_access:
        command.append("--share-net")
    for system_path in ("/usr", "/etc", "/bin", "/sbin", "/lib", "/lib64", "/opt", "/nix"):
        path = Path(system_path)
        if path.exists():
            command += ["--ro-bind", str(path), str(path)]
    command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/tmp/home"]
    command += ["--dir", "/workspace", "--bind", str(root), "/workspace"]
    sandbox_env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/tmp/home", "TMPDIR": "/tmp", "LANG": "C.UTF-8",
    }
    if env:
        sandbox_env.update(env)
    raw_protected_paths = sandbox_env.pop("LAP_PROTECTED_PATHS", "[]")
    try:
        protected_paths = json.loads(raw_protected_paths)
    except json.JSONDecodeError as exc:
        raise SandboxUnavailable("internal protected-path manifest is invalid") from exc
    if not isinstance(protected_paths, list) or any(not isinstance(item, str) for item in protected_paths):
        raise SandboxUnavailable("internal protected-path manifest must be a string array")
    for relative in protected_paths:
        candidate = (root / relative).resolve(strict=True)
        if not is_relative_to(candidate, root) or candidate == root:
            raise WorkspaceError(f"protected path escapes or equals workspace: {relative}")
        command += ["--ro-bind", str(candidate), f"/workspace/{relative}"]
    git_metadata = root / ".git"
    if git_metadata.exists():
        command += ["--ro-bind", str(git_metadata), "/workspace/.git"]
    command += ["--chdir", "/workspace", "--clearenv"]
    for key, value in sandbox_env.items():
        command += ["--setenv", key, value]
    command += ["--", *argv]
    # bwrap itself receives a minimal environment; secrets are never inherited implicitly.
    host_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"}
    # The host-side bwrap process carries the launch token too, closing the tiny
    # spawn-before-PID-persistence window during supervisor recovery.
    for key in ("LAP_JOB_ID", "LAP_RUN_TOKEN"):
        if key in sandbox_env:
            host_env[key] = sandbox_env[key]
    return command, host_env


def execution_argv(
    argv: list[str], workspace: Path, network_access: bool, env: dict[str, str],
    unsafe_unsandboxed: bool,
) -> tuple[list[str], dict[str, str]]:
    if unsafe_unsandboxed:
        unsafe_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                      "HOME": str(Path.home()), "TMPDIR": "/tmp", "LANG": "C.UTF-8"}
        unsafe_env.update(env)
        return argv, unsafe_env
    return build_sandbox_argv(argv, workspace, network_access, env)
