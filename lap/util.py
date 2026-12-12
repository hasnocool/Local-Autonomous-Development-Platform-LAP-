# filename: lap/util.py
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def read_boot_id() -> str | None:
    path = Path("/proc/sys/kernel/random/boot_id")
    try:
        return path.read_text(encoding="ascii").strip()
    except OSError:
        return None


def linux_process_info(pid: int) -> dict[str, int | str] | None:
    """Return Linux process group and start ticks; None if the PID is gone."""
    stat_path = Path(f"/proc/{pid}/stat")
    try:
        raw = stat_path.read_text(encoding="utf-8")
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None
    close = raw.rfind(")")
    if close < 0:
        return None
    fields = raw[close + 2 :].split()  # starts at field 3 (state)
    try:
        return {"state": fields[0], "pgrp": int(fields[2]), "start_ticks": int(fields[19])}
    except (IndexError, ValueError):
        return None


def linux_process_group_exists(pgid: int) -> bool:
    """Check whether a process group still has at least one /proc member."""
    proc = Path("/proc")
    try:
        entries = list(proc.iterdir())
    except OSError:
        return False
    for entry in entries:
        if not entry.name.isdigit():
            continue
        info = linux_process_info(int(entry.name))
        if info and info["pgrp"] == pgid and info.get("state") not in {"Z", "X"}:
            return True
    return False


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def process_groups_for_token(token: str) -> set[int]:
    """Find process groups carrying a supervisor-issued launch token in /proc environ."""
    found: set[int] = set()
    proc = Path("/proc")
    needle = b"LAP_RUN_TOKEN=" + token.encode("ascii", errors="strict")
    try:
        entries = list(proc.iterdir())
    except OSError:
        return found
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            environment = (entry / "environ").read_bytes()
        except (OSError, PermissionError, ProcessLookupError):
            continue
        if needle in environment.split(b"\0"):
            info = linux_process_info(int(entry.name))
            if info and info["pgrp"] > 0:
                found.add(info["pgrp"])
    return found
