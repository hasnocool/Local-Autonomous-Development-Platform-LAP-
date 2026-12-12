# Job lifecycle

## Durable states

| State | Meaning | Terminal? |
|---|---|---|
| `QUEUED` | Validated contract, baseline and snapshot persisted. | No |
| `ADMITTED` | Resource checks passed; supervisor owns execution slot. | No |
| `RUNNING` | Worker process group is active. | No |
| `VERIFYING` | Worker exited successfully; acceptance/reviewer commands are running. | No |
| `COMPLETED` | Every required acceptance and review check passed; evidence persisted. | Yes |
| `FAILED` | Worker or a required gate failed. | Yes |
| `CANCELLED` | Process group termination was confirmed. | Yes |
| `INTERRUPTED` | Supervisor restart/cancellation interrupted job; no live group remains. | Yes, pending retry |
| `NEEDS_RECOVERY` | Process cleanup or state ownership remains uncertain. | No, operator action required |

## Allowed transitions

```text
QUEUED -> ADMITTED -> RUNNING -> VERIFYING -> COMPLETED
             |           |            |
             +-----------+------------+----> FAILED
             +-----------+------------+----> CANCELLED
             +-----------+------------+----> INTERRUPTED
             +-----------+------------+----> NEEDS_RECOVERY

FAILED / INTERRUPTED / CANCELLED --(snapshot + retry policy)--> QUEUED
NEEDS_RECOVERY --(operator resolves process/data ambiguity)--> INTERRUPTED
```

The database transition is conditional on the expected prior state. Concurrent or stale transitions are rejected.

## Durable job record

A job stores: ID, title, workspace, immutable input specification, requirement IDs, acceptance contract, status, timestamps, attempt count, worker/check PID and process-group identity, boot ID, exit code, last error, initial baseline manifest, recovery snapshot references, logs and evidence location. Event history records state transitions, process starts, resource admission, snapshots and completion decisions.

## Checkpoints

- Before execution: inventory + TAR recovery snapshot outside workspace.
- Before each retry: new attempt snapshot; original baseline remains authoritative for protected-file checks.
- After execution: worker log and exit result.
- During verification: per-check logs and results.
- At completion/failure: atomic evidence JSON and SHA-256 recorded in event ledger.

## Timeouts and process cleanup

Each command has its own bounded timeout. Worker and test processes start in a new POSIX session/process group and receive an unpredictable supervisor-issued launch token. On worker exit, the supervisor scans Linux process environments for token-bearing descendants, terminates every identified process group, and bounds output-pipe draining independently from leader exit. A child that strips the token and escapes its process group may remain unidentifiable; the job is conservatively marked `NEEDS_RECOVERY` when inherited output remains open. This is best-effort process cleanup, not a substitute for per-job cgroup containment.

## Recovery and retries

A restarted supervisor reconciles `ADMITTED`, `RUNNING` and `VERIFYING` jobs. Process identity is scoped to the current OS boot and process group; uncertain ownership results in `NEEDS_RECOVERY`. The system never automatically retries an arbitrary failed command. A job must declare `idempotent=true`, or the operator must explicitly pass `--force` after reviewing external side effects.

## Cancellation

Cancellation is a state change only after process termination is confirmed. If it cannot be confirmed, the state is `NEEDS_RECOVERY`, not `CANCELLED`.

## Durability boundary

The supervisor survives worker/model-session loss and can reconcile after its own restart. It does not guarantee survival of disk failure, host power loss before filesystem flush, kernel defects or external side effects. Back up the state directory and use durable storage. Test restores regularly.
