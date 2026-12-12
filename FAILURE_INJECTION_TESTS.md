# Failure-injection test plan

## Purpose

Prove that the reliability mechanisms work when components fail, not merely that the happy path succeeds. Run these tests in disposable workspaces and controlled environments. Never inject failures into a production workspace without a verified backup.

## Automated v0.1 tests

The Python test suite covers:

- Job contract validation and mandatory reviewer/behavioral checks.
- Durable SQLite job state and event history.
- Workspace snapshots and restore.
- Rejection of symlinks that escape the workspace.
- Worker timeout and process-group descendant termination.
- Detached descendant termination when it retains the supervisor launch token.
- Unidentifiable detached descendant detection through inherited output pipe, bounded return and `NEEDS_RECOVERY` / explicit operator resolution.
- Bounded logs while continuing to drain output.
- Protected acceptance asset modification rejection.
- Successful evidence-gated completion.
- Rejection when a baseline file is deleted without approval.
- Non-idempotent retry protection.
- Supervisor restart reconciliation of active job records.
- Fail-closed sandbox selection when Bubblewrap is missing.

Run:

```bash
python -m unittest discover -s tests -v
```

Some process tests use `--unsafe-unsandboxed` semantics against test-owned temporary directories; they do not validate Bubblewrap kernel isolation. Bubblewrap integration tests must be run on the target Linux host after installing it.

## Failure matrix

| Test ID | Failure ID | Injected failure | Expected result | Status in v0.1 |
|---|---|---|---|---|
| FI-001 | F-001 | Worker never exits | Deadline; process group stopped; job FAILED | Automated |
| FI-002 | F-002 | Worker spawns a detached child then exits | Token-bearing descendant group terminated; token-stripping/escaped child causes bounded `NEEDS_RECOVERY` instead of false completion | Automated (best effort; cgroup containment deferred) |
| FI-003 | F-003 | Provider returns 429/quota exhausted | Cooldown + eligible fallback or explicit unavailable | Deferred with model router |
| FI-004 | F-004 | All models unavailable / inference hangs | Bounded timeout; queued job retained; no false success | Deferred with model router |
| FI-005 | F-005 | Worker deletes existing source file | Integrity gate fails absent approved deletion | Automated |
| FI-006 | F-006 | Worker leaves placeholder implementation | Behavioral test/reviewer must fail | Requires project-specific test |
| FI-007 | F-007 | Worker writes path traversal / symlink escape | Spec/path/sandbox rejects; host files unchanged | Unit test + bwrap host test |
| FI-008 | F-008 | Kill model session / lose context | Job remains durable; next worker resumes from checkpoint | State durability partial; adapter deferred |
| FI-009 | F-009 | Drive memory below admission floor | New job refused; no execution starts | Admission automated; cgroup kill deferred |
| FI-010 | F-010 | Fill disk / excessive logs | Admission or bounded output fails safely | Partial automated |
| FI-011 | F-011 | Remove/disable or modify protected tests/reviewer assets | Bubblewrap read-only mount and post-run hash gate reject tampering | Automated hash gate; host Bubblewrap write-denial drill deferred |
| FI-012 | F-012 | Reviewer rejects implementation | Completion not granted | Automated via reviewer exit code |
| FI-013 | F-013 | Repeat same failing hypothesis | Stop after configured loop breaker | Deferred to orchestration |
| FI-014 | F-014 | Command produces no output but hangs | Timeout and process cleanup | Automated timeout |
| FI-015 | F-015 | Concurrent submit/run on same project | One global execution slot; second run rejected | Automated lock |
| FI-016 | F-016 | Docs omitted / duplicate docs created | Required path/docs check or reviewer blocks | Partial; doc lint deferred |
| FI-017 | F-017 | Model budget ends mid-job | Durable job retained, not completed | State substrate exists; adapter deferred |
| FI-018 | F-018 | UI/metrics overload host | UI throttled/minimal mode | Deferred until UI exists |
| FI-019 | F-019 | Tool schema malformed / empty output | Adapter rejects, logs raw diagnostic, bounded retry | Deferred to integration layer |
| FI-020 | F-020 | Worker claims success with failed/missing checks | Supervisor keeps job FAILED | Automated |

## Mandatory pre-release host tests

1. Run safe mode under Bubblewrap and verify the worker can write inside workspace.
2. Attempt writes to a sibling project, home directory, `/etc`, LAP state and `.git`; all must fail.
3. Attempt network access with default policy; it must fail. Enable `network_access` and verify only the intended task has networking.
4. Spawn a process tree, kill the supervisor abruptly, restart and run `lap recover`; verify descendants are terminated and the job becomes `INTERRUPTED` or `NEEDS_RECOVERY` correctly.
5. Remove power / force reboot in a disposable VM after a snapshot; restore it and verify checksums.
6. Exhaust disk in a disposable filesystem; submission and execution must refuse safely without deleting project files.
7. Exercise memory/cgroup limits and ensure the desktop remains responsive.
8. Run two job runners concurrently; only one may acquire the global execution lock.
9. Have reviewer reject a valid-looking but behaviorally incomplete change.
10. Verify evidence is stored outside workspace and is not mutable by the sandboxed worker.

## Test evidence requirements

For each run retain platform/kernel version, Python version, Bubblewrap version, cgroup mode, policy JSON, test command, exit code, logs, resource telemetry, snapshot hash and final job state. A test result without environment and exit-status evidence is not release evidence.
