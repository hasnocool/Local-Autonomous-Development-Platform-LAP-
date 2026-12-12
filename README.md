# Local Autonomous Development Platform (LAP)

**LAP is a local, durable supervisor for autonomous software-development jobs.** Its first release deliberately prioritizes job durability, workspace preservation, process cleanup and independent completion gates. It does not launch a multi-agent workforce.

## What is implemented

- SQLite job ledger using WAL, `synchronous=FULL`, transactional state transitions and an append-only event history.
- A durable job specification with explicit requirements, acceptance checks, a distinct reviewer identity and traceability IDs.
- Workspace inventory and an external pre-execution TAR snapshot for every attempt.
- A default-fail-closed Bubblewrap sandbox: system paths read-only, workspace writable, `.git` read-only, temporary home, no network unless explicitly allowed.
- Explicit `--unsafe-unsandboxed` opt-in for trusted local commands when Bubblewrap is unavailable.
- Process groups plus supervisor-issued run tokens for detached-descendant discovery, bounded captured logs, command deadlines and startup recovery.
- Required `protected_paths` for tests/reviewer scripts; Bubblewrap mounts them read-only and the supervisor verifies their hashes again after acceptance checks.
- One global execution slot by default, a 3 GiB available-RAM admission reserve, 2 GiB free-disk reserve, bounded snapshots/logs and retry limits.
- A completion gate that checks the worker exit code, baseline-file preservation, required documentation paths, declared behavioral/regression/security/documentation checks and a separate reviewer command.
- Evidence JSON stored outside the workspace and inaccessible to the sandboxed worker.
- CLI commands for submit, run, status, list, cancel, recover, explicit recovery resolution, retry, restore and event history.

## What is not yet implemented

- Hard CPU, RAM, GPU or I/O enforcement through cgroups/systemd scopes. The current release performs admission checks and concurrency control; those are not substitutes for kernel-enforced limits.
- Automatic model-provider quota routing, billing/quota reconciliation, multi-provider failover or inference-server lifecycle management.
- A GUI, agent-harness adapters, a multi-agent scheduler or semantic AI code reviewer. The review command is an independent process and must be configured by the operator; a separate process does not, by itself, prove cognitive independence.
- Full behavioral equivalence proofs for arbitrary feature/API changes. Baseline-file deletion detection catches a class of regressions; feature manifests and tests must express the behavior that must remain.
- Non-Linux platform support is not implemented. LAP v0.1 requires Linux `/proc` process identity and boot-ID support.
- A guarantee that arbitrary hostile subprocesses can always be killed if they deliberately scrub the supervisor token, escape their process group and close inherited pipes. Such cases are best-effort detected and reported as `NEEDS_RECOVERY`; kernel-enforced cgroups are required for a stronger containment guarantee.

## Requirements

- Python 3.12 or newer.
- Linux with `/proc` process identity and boot-ID support for process-group control and recovery.
- [Bubblewrap](https://github.com/containers/bubblewrap) for sandboxed execution. Safe mode refuses to run without it.
- No third-party Python runtime dependencies.

## Install

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
lap init
```

On Debian/Ubuntu, Bubblewrap is commonly packaged as `bubblewrap`:

```bash
sudo apt install bubblewrap
```

Check availability:

```bash
command -v bwrap
lap show-policy
```

Do not enable unsandboxed execution for agents or commands you do not trust. If you use `--unsafe-unsandboxed`, the worker runs with the user's normal host permissions; workspace path validation is not an operating-system filesystem sandbox.

## Run the demonstration

The demonstration creates a temporary project from the included fixture, generates a job specification with absolute paths, then submits and executes it. Use Bubblewrap for normal execution:

```bash
python scripts/run_demo.py
```

For a trusted fixture only, in an environment without Bubblewrap:

```bash
python scripts/run_demo.py --unsafe-unsandboxed
```

## Submit a real project job

1. Create a job JSON based on `examples/job_spec.template.json`.
2. Set `workspace` to the absolute project path.
3. Define all requested requirements, with permanent requirement IDs and failure-class links.
4. Add at least one behavioral command check, regression checks, required documentation paths, `protected_paths` covering test/reviewer/acceptance assets, and a separate reviewer command.
5. Run:

```bash
lap submit ./job.json
lap list
lap run JOB_ID
lap status JOB_ID
lap events JOB_ID
lap show-policy
```

Safe mode is the default. On systems without Bubblewrap, `lap run JOB_ID` will refuse to run. Use `lap run JOB_ID --unsafe-unsandboxed` only for a command you trust and only after understanding the security implications.

## Continuous integration and target-host validation

GitHub Actions runs the unit/failure-injection suite on Python 3.12 and 3.13, validates package installation and the CLI, compiles all Python sources, and parses the machine-readable JSON documents. The workflow is `.github/workflows/ci.yml`; it uses read-only repository permissions and SHA-pinned official actions.

Before connecting a coding agent on your Linux machine, complete the installation in this README, install Bubblewrap, and run `./scripts/validate_host.sh`. The script requires Linux, Python 3.12+, and Bubblewrap and deliberately fails if safe mode cannot be exercised. See `HOST_VALIDATION.md` for the containment, supervisor-crash, snapshot-restore and system-evidence drills. Passing hosted CI is not a substitute for those target-host checks.

## Recovery

```bash
lap recover
lap status JOB_ID
lap restore JOB_ID ./recovered-project
```

`recover` terminates a recorded process group when it can identify it safely. Jobs interrupted by supervisor death become `INTERRUPTED` once known processes are stopped; uncertain process cleanup remains `NEEDS_RECOVERY` and is never silently downgraded. After inspecting the host process table and confirming that no job process remains, an operator may explicitly resolve it:

```bash
lap resolve JOB_ID --confirm-no-processes
```

The supervisor does not silently rerun a task because it cannot assume that external side effects are idempotent.

Before retrying:

```bash
lap retry JOB_ID                 # only when job spec declares idempotent=true
lap retry JOB_ID --force         # explicit acknowledgement of possible external side effects
lap run JOB_ID
```

The initial baseline is retained for regression/deletion checks. Each retry creates another recovery snapshot.

## Durable state layout

By default, state is stored outside the project at `~/.local/state/lap/`:

```text
~/.local/state/lap/
├── lap.sqlite3                 # durable job state and event ledger
├── policy.json                 # operator resource/safety policy
├── snapshots/                  # attempt snapshots, outside the workspace
├── logs/                       # bounded worker/check/review logs
├── evidence/                   # supervisor-generated acceptance evidence
└── locks/                      # process-shared execution locks
```

Change it with `--state-dir` or `LAP_STATE_DIR`. Do not place the state directory inside a workspace. Back it up independently.

## Completion contract

A job reaches `COMPLETED` only when the worker exits successfully and every required supervisor-run gate passes. The agent's response is not used as proof. The evidence file records each check, its command result/log, requirement traceability, worker result and the completion decision.

This is a foundation, not a guarantee of correctness. The quality of the acceptance tests and reviewer command determines how strongly the system can validate the requested behavior. Review `QUALITY_GATES.md` and `SECURITY_MODEL.md` before connecting a model or harness.

## Documentation map

See `docs/INDEX.md`, `HOST_VALIDATION.md` and the project-root specifications. The implementation plan is in `TODO.md` and machine-readable `TODO.json`. The current environment verification is recorded in `TEST_REPORT.md`. Architectural decisions are recorded in `docs/decisions/`.
