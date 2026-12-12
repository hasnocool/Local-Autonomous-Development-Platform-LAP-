# filename: lap/cli.py
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from .errors import LapError
from .spec import load_spec
from .supervisor import Supervisor
from .util import atomic_write_json


def _state_dir(value: str | None) -> Path:
    return Path(value).expanduser() if value else Path(os.environ.get(
        "LAP_STATE_DIR", "~/.local/state/lap")).expanduser()


def _print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lap", description="Local Autonomous Development Platform supervisor")
    parser.add_argument("--state-dir", help="state directory (default: ~/.local/state/lap)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="initialize durable state and policy")
    submit = sub.add_parser("submit", help="validate, baseline, snapshot and queue a JSON job specification")
    submit.add_argument("spec", type=Path)

    run = sub.add_parser("run", help="run a queued job and enforce its acceptance gates")
    run.add_argument("job_id")
    run.add_argument("--unsafe-unsandboxed", action="store_true",
                      help="explicitly allow host execution if bubblewrap is unavailable; trusted commands only")

    status = sub.add_parser("status", help="show one job")
    status.add_argument("job_id")
    listing = sub.add_parser("list", help="list recent jobs")
    listing.add_argument("--limit", type=int, default=100)

    cancel = sub.add_parser("cancel", help="terminate a running job process group")
    cancel.add_argument("job_id")
    sub.add_parser("recover", help="reconcile active jobs after supervisor restart")
    resolve = sub.add_parser("resolve", help="operator-confirm a cleanup-uncertain recovery after checking processes")
    resolve.add_argument("job_id")
    resolve.add_argument("--confirm-no-processes", action="store_true", required=True,
                         help="confirm you inspected the host and no process from this job remains")

    retry = sub.add_parser("retry", help="requeue a failed or interrupted job with a new recovery snapshot")
    retry.add_argument("job_id")
    retry.add_argument("--force", action="store_true",
                       help="acknowledge possible side effects before retrying a non-idempotent job")

    restore = sub.add_parser("restore", help="restore a job snapshot to a new/empty directory")
    restore.add_argument("job_id")
    restore.add_argument("destination", type=Path)
    restore.add_argument("--attempt", type=int, help="specific attempt snapshot (default: latest)")

    events = sub.add_parser("events", help="show the durable event history for a job")
    events.add_argument("job_id")

    policy = sub.add_parser("show-policy", help="show active resource and safety policy")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        supervisor = Supervisor(_state_dir(args.state_dir))
        if args.command == "init":
            _print_json({"state_dir": str(supervisor.state_dir), "database": str(supervisor.store.db_path),
                         "policy": supervisor.policy})
        elif args.command == "submit":
            spec = load_spec(args.spec)
            job = supervisor.submit(spec)
            _print_json({"job_id": job["job_id"], "status": job["status"],
                         "snapshot": job["snapshot_path"], "log": job["log_path"]})
        elif args.command == "run":
            result = asyncio.run(supervisor.run_job(args.job_id, args.unsafe_unsandboxed))
            _print_json({"job_id": result["job_id"], "status": result["status"],
                         "last_error": result["last_error"], "evidence": result["evidence_path"]})
            return 0 if result["status"] == "COMPLETED" else 2
        elif args.command == "status":
            _print_json(supervisor.status(args.job_id))
        elif args.command == "list":
            _print_json(supervisor.store.list_jobs(max(1, min(args.limit, 1000))))
        elif args.command == "cancel":
            _print_json(supervisor.cancel(args.job_id))
        elif args.command == "recover":
            _print_json(supervisor.recover())
        elif args.command == "resolve":
            _print_json(supervisor.resolve_recovery(args.job_id, args.confirm_no_processes))
        elif args.command == "retry":
            _print_json(supervisor.retry(args.job_id, args.force))
        elif args.command == "restore":
            restored = supervisor.restore(args.job_id, args.destination, args.attempt)
            _print_json(restored)
        elif args.command == "events":
            _print_json(supervisor.store.events(args.job_id))
        elif args.command == "show-policy":
            _print_json(supervisor.policy)
        return 0
    except LapError as exc:
        print(f"lap: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("lap: interrupted; run `lap recover` to reconcile durable job state", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
