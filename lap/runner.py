# filename: lap/runner.py
from __future__ import annotations

import asyncio
import os
import signal
from pathlib import Path
from typing import Awaitable, Callable

from .sandbox import execution_argv
from .util import linux_process_group_exists, process_groups_for_token, read_boot_id, sha256_file


class CommandResult:
    def __init__(self, argv: list[str], exit_code: int | None, timed_out: bool,
                 duration_seconds: float, log_path: Path, log_bytes: int,
                 pgid: int, cleanup_confirmed: bool, remaining_groups: set[int],
                 untracked_descendant: bool, log_sha256: str | None):
        self.argv = argv
        self.exit_code = exit_code
        self.timed_out = timed_out
        self.duration_seconds = duration_seconds
        self.log_path = str(log_path)
        self.log_bytes = log_bytes
        self.pgid = pgid
        self.cleanup_confirmed = cleanup_confirmed
        self.remaining_groups = sorted(remaining_groups)
        self.untracked_descendant = untracked_descendant
        self.log_sha256 = log_sha256

    def to_dict(self) -> dict:
        return {"argv": self.argv, "exit_code": self.exit_code, "timed_out": self.timed_out,
                "duration_seconds": round(self.duration_seconds, 3), "log_path": self.log_path,
                "log_bytes": self.log_bytes, "pgid": self.pgid,
                "cleanup_confirmed": self.cleanup_confirmed,
                "remaining_groups": self.remaining_groups,
                "untracked_descendant": self.untracked_descendant,
                "log_sha256": self.log_sha256}


async def _write_limited(path: Path, stream: asyncio.StreamReader, limit: int) -> int:
    written = 0
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
    handle = await asyncio.to_thread(path.open, "wb")
    try:
        while chunk := await stream.read(64 * 1024):
            remaining = max(0, limit - written)
            if remaining:
                payload = chunk[:remaining]
                await asyncio.to_thread(handle.write, payload)
                written += len(payload)
        if written >= limit:
            marker = b"\n[LAP: output truncated; stream was drained to avoid blocking the child process]\n"
            await asyncio.to_thread(handle.write, marker)
        await asyncio.to_thread(handle.flush)
    finally:
        await asyncio.to_thread(handle.close)
    return written


async def terminate_process_group(pgid: int, boot_id: str | None, grace_seconds: float = 1.5) -> None:
    """Terminate a process group only on the same boot and while the group exists."""
    if os.name != "posix" or not pgid or boot_id != read_boot_id():
        return
    if not await asyncio.to_thread(linux_process_group_exists, pgid):
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = asyncio.get_running_loop().time() + grace_seconds
    while asyncio.get_running_loop().time() < deadline:
        if not await asyncio.to_thread(linux_process_group_exists, pgid):
            return
        await asyncio.sleep(0.1)
    if await asyncio.to_thread(linux_process_group_exists, pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    final_deadline = asyncio.get_running_loop().time() + 2.0
    while asyncio.get_running_loop().time() < final_deadline:
        if not await asyncio.to_thread(linux_process_group_exists, pgid):
            return
        await asyncio.sleep(0.1)


async def _terminate_owned_groups(pgid: int, env: dict[str, str], grace_seconds: float = 0.5) -> set[int]:
    groups = {pgid}
    token = env.get("LAP_RUN_TOKEN")
    if token:
        groups.update(await asyncio.to_thread(process_groups_for_token, token))
    for group_id in groups:
        await terminate_process_group(group_id, read_boot_id(), grace_seconds=grace_seconds)
    remaining: set[int] = set()
    for group_id in groups:
        if await asyncio.to_thread(linux_process_group_exists, group_id):
            remaining.add(group_id)
    return remaining


async def _wait_for_process_exit(process: asyncio.subprocess.Process, timeout_seconds: float) -> bool:
    """Wait for the leader's exit status without waiting for inherited pipe EOF.

    asyncio.subprocess.Process.wait() can remain pending while a detached descendant
    keeps stdout open. The child watcher still publishes ``returncode`` independently.
    """
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while process.returncode is None:
        if asyncio.get_running_loop().time() >= deadline:
            return False
        await asyncio.sleep(0.025)
    return True


async def _bounded_log_drain(process: asyncio.subprocess.Process, log_task: asyncio.Task[int],
                             log_path: Path, max_log_bytes: int,
                             timeout_seconds: float = 2.0) -> tuple[int, bool]:
    try:
        return await asyncio.wait_for(log_task, timeout=timeout_seconds), False
    except asyncio.TimeoutError:
        # Close our read end as well as cancelling the task. Otherwise asyncio's
        # subprocess transport remains open while a detached child owns the write end.
        transport = getattr(process, "_transport", None)
        if transport is not None:
            try:
                pipe_transport = transport.get_pipe_transport(1)
                if pipe_transport is not None:
                    pipe_transport.close()
            except (AttributeError, OSError):
                pass
        log_task.cancel()
        await asyncio.gather(log_task, return_exceptions=True)
        try:
            size = await asyncio.to_thread(lambda: log_path.stat().st_size)
            return min(size, max_log_bytes), True
        except OSError:
            return 0, True


async def run_command(
    argv: list[str], workspace: Path, log_path: Path, timeout_seconds: int,
    network_access: bool, env: dict[str, str], unsafe_unsandboxed: bool,
    max_log_bytes: int,
    on_spawn: Callable[[int, int, int | None, str | None], Awaitable[None]] | None = None,
) -> CommandResult:
    command, process_env = execution_argv(argv, workspace, network_access, env, unsafe_unsandboxed)
    started = asyncio.get_running_loop().time()
    process = await asyncio.create_subprocess_exec(
        *command, cwd=str(workspace), env=process_env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,
    )
    pgid = process.pid  # start_new_session makes the child a new process-group leader.
    process_info = None
    try:
        from .util import linux_process_info
        process_info = await asyncio.to_thread(linux_process_info, process.pid)
    except Exception:
        process_info = None
    assert process.stdout is not None
    log_task = asyncio.create_task(_write_limited(log_path, process.stdout, max_log_bytes))
    if on_spawn:
        try:
            await on_spawn(process.pid, pgid,
                           process_info["start_ticks"] if process_info else None, read_boot_id())
        except BaseException:
            # If durable PID registration fails, do not leave an untracked child running.
            await _terminate_owned_groups(pgid, process_env)
            if process.returncode is None:
                process.kill()
                await _wait_for_process_exit(process, 2.0)
            await _bounded_log_drain(process, log_task, log_path, max_log_bytes, 2.0)
            raise
    timed_out = False
    exit_code: int | None = None
    cleanup_confirmed = False
    remaining_groups: set[int] = set()
    untracked_descendant = False
    log_bytes = 0
    try:
        exited = await _wait_for_process_exit(process, timeout_seconds)
        if not exited:
            timed_out = True
            await _terminate_owned_groups(pgid, process_env, grace_seconds=0.5)
            if process.returncode is None:
                process.kill()
                await _wait_for_process_exit(process, 2.0)
        exit_code = process.returncode
        # A coding command must not leave background descendants running after it exits.
        # The launch token also finds descendants that deliberately call setsid().
        remaining_groups = await _terminate_owned_groups(pgid, process_env, grace_seconds=0.5)
        cleanup_confirmed = not remaining_groups
        log_bytes, pipe_still_open = await _bounded_log_drain(process, log_task, log_path, max_log_bytes, 2.0)
        if pipe_still_open:
            # An inherited stdout pipe can remain open even when the tracked process
            # groups have exited (for example, a child that scrubbed its environment).
            # Never wait indefinitely for EOF: mark the task unsafe for completion.
            untracked_descendant = True
            cleanup_confirmed = False
    except asyncio.CancelledError:
        await _terminate_owned_groups(pgid, process_env)
        if process.returncode is None:
            process.kill()
            await _wait_for_process_exit(process, 2.0)
        await _bounded_log_drain(process, log_task, log_path, max_log_bytes, 2.0)
        raise
    except BaseException:
        await _terminate_owned_groups(pgid, process_env)
        if process.returncode is None:
            process.kill()
            await _wait_for_process_exit(process, 2.0)
        await _bounded_log_drain(process, log_task, log_path, max_log_bytes, 2.0)
        raise
    try:
        log_sha256 = await asyncio.to_thread(sha256_file, log_path)
    except OSError:
        log_sha256 = None
    return CommandResult(argv, exit_code, timed_out,
                         asyncio.get_running_loop().time() - started, log_path,
                         log_bytes, pgid, cleanup_confirmed,
                         remaining_groups, untracked_descendant, log_sha256)
