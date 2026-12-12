# filename: lap/workspace.py
from __future__ import annotations

import os
import tarfile
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

from .errors import WorkspaceError
from .util import is_relative_to, sha256_file

DEFAULT_EXCLUDES = {
    ".git", ".lap", "target", "node_modules", ".venv", "venv", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "dist", "build",
    ".cache", "htmlcov",
}


def validate_workspace(workspace: Path, state_dir: Path) -> Path:
    root = workspace.expanduser().resolve(strict=True)
    state = state_dir.expanduser().resolve(strict=False)
    if not root.is_dir() or root == Path("/") or root == Path.home().resolve():
        raise WorkspaceError("workspace must be a project directory, not filesystem root or home")
    if is_relative_to(state, root):
        raise WorkspaceError("LAP state directory must be outside the workspace")
    if is_relative_to(root, state):
        raise WorkspaceError("workspace must not be inside the LAP state directory")
    return root


def _iter_entries(root: Path) -> Iterator[tuple[Path, str]]:
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name, reverse=True)
        except OSError as exc:
            raise WorkspaceError(f"cannot inventory {directory}: {exc}") from exc
        for entry in entries:
            path = Path(entry.path)
            rel = path.relative_to(root).as_posix()
            if entry.name in DEFAULT_EXCLUDES:
                continue
            if entry.is_symlink():
                resolved = path.resolve(strict=False)
                if not is_relative_to(resolved, root):
                    raise WorkspaceError(f"workspace contains a symlink escaping the workspace: {rel} -> {resolved}")
                yield path, rel
            elif entry.is_dir(follow_symlinks=False):
                yield path, rel
                stack.append(path)
            elif entry.is_file(follow_symlinks=False):
                yield path, rel


def inventory_workspace(root: Path, max_files: int = 100_000) -> dict[str, Any]:
    root = root.resolve(strict=True)
    files: dict[str, dict[str, Any]] = {}
    total_bytes = 0
    count = 0
    for path, relative in _iter_entries(root):
        if path.is_dir() and not path.is_symlink():
            continue
        if path.is_symlink():
            target = os.readlink(path)
            files[relative] = {"type": "symlink", "target": target}
        else:
            count += 1
            if count > max_files:
                raise WorkspaceError(f"workspace exceeds inventory limit ({max_files} files)")
            try:
                size = path.stat(follow_symlinks=False).st_size
                files[relative] = {"type": "file", "size": size, "sha256": sha256_file(path)}
                total_bytes += size
            except OSError as exc:
                raise WorkspaceError(f"cannot hash {relative}: {exc}") from exc
    return {"files": files, "file_count": count, "total_bytes": total_bytes}


def create_snapshot(root: Path, destination: Path, max_bytes: int) -> tuple[Path, dict[str, Any]]:
    root = root.resolve(strict=True)
    manifest = inventory_workspace(root)
    if manifest["total_bytes"] > max_bytes:
        raise WorkspaceError(
            f"snapshot estimate {manifest['total_bytes']} exceeds configured limit {max_bytes}; "
            "raise the policy limit explicitly or reduce the workspace"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    statvfs = os.statvfs(destination.parent)
    free = statvfs.f_bavail * statvfs.f_frsize
    reserve = 64 * 1024 * 1024
    if free < manifest["total_bytes"] + reserve:
        raise WorkspaceError("insufficient free disk space for a safe workspace snapshot and reserve")
    temporary = destination.with_suffix(destination.suffix + ".partial")
    temporary.unlink(missing_ok=True)
    try:
        with tarfile.open(temporary, mode="w", format=tarfile.PAX_FORMAT) as archive:
            for path, relative in _iter_entries(root):
                archive.add(path, arcname=relative, recursive=False)
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return destination, manifest


def restore_snapshot(snapshot: Path, destination: Path) -> None:
    destination = destination.expanduser().resolve(strict=False)
    if destination.exists() and any(destination.iterdir()):
        raise WorkspaceError("restore destination must be a new or empty directory")
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(snapshot, mode="r:") as archive:
            archive.extractall(destination, filter="data")
    except (tarfile.TarError, OSError, ValueError) as exc:
        raise WorkspaceError(f"snapshot restore failed: {exc}") from exc


def check_path_in_workspace(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise WorkspaceError(f"unsafe workspace-relative path: {relative}")
    path = (root / Path(*rel.parts)).resolve(strict=False)
    if not is_relative_to(path, root.resolve(strict=True)):
        raise WorkspaceError(f"path escapes workspace: {relative}")
    return path
