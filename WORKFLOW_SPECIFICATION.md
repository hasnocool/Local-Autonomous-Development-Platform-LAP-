# Workflow specification

## WF-01 — Request intake and contract creation

```text
User request
    |
    v
Clarify objective / constraints / non-goals
    |
    v
Inventory workspace, Git state, APIs, tests, docs and features
    |
    v
Requirement IDs + acceptance checks + reviewer contract
    |
    v
Operator approves contract
    |
    v
Durable job submitted
```

**Recommendations:** Do not start code generation until the requested behavior is explicit enough to test. Keep acceptance criteria separate from the implementation plan. Record assumptions and unresolved questions rather than letting the worker decide silently.

## WF-02 — Workspace admission and baseline

```text
Resolve canonical workspace
    |
    +--> Reject path traversal / external symlink / state-dir overlap
    |
    v
Inventory existing files + feature/API baseline
    |
    v
Check RAM, disk, concurrency and snapshot budget
    |
    v
Create external recovery snapshot
    |
    v
Persist job + baseline + event
    |
    v
QUEUED
```

**Recommendations:** Git commit or bundle should be an additional checkpoint, never the only backup for dirty/untracked work. Never run cleanup before a recovery point exists.

## WF-03 — Supervised execution

```text
QUEUED -> ADMITTED -> RUNNING
                       |
                       v
            Supervisor starts a process group
                       |
             heartbeat/log/process identity
                       |
             ┌─────────┴─────────┐
             v                   v
          exits 0            timeout/error
             |                   |
             v                   v
          VERIFYING             FAILED
```

**Recommendations:** Model output is only an event, not an authoritative progress signal. Use process existence, exit state, logs, file activity, test output and explicit heartbeat. Avoid indefinite waits based solely on token streaming.

## WF-04 — Completion and independent review

```text
Worker exit 0
    |
    v
Check protected baseline files / approved deletions
    |
    v
Check required documentation paths
    |
    v
Run behavioral + regression + security + docs checks
    |
    v
Run separate reviewer process
    |
    v
Map evidence to every requirement ID
    |
    +---- all required checks pass? ----+
             | yes                      | no / unknown
             v                          v
       COMPLETED                     FAILED
       evidence hash                evidence + reasons
```

**Recommendations:** Add runtime tests for the real entry point, not just unit tests. Ensure tests fail when a requested feature is removed, not merely when a file disappears. Require reviewer identity and reviewer output as auditable artifacts.

## WF-05 — Timeout and cancellation

```text
Deadline / operator cancellation
              |
              v
Signal process group (TERM)
              |
         grace interval
              |
              v
Signal remaining group (KILL)
              |
              v
Confirm no group members remain
       | yes                 | uncertain
       v                     v
CANCELLED / FAILED       NEEDS_RECOVERY
```

**Recommendations:** Do not mark cancellation complete before confirming process-group termination. On unsupported platforms or uncertain process identity, fail closed.

## WF-06 — Supervisor restart and recovery

```text
Supervisor starts
      |
      v
Load active jobs from SQLite
      |
      v
Validate boot ID + process-group identity
      |
      v
Terminate surviving worker/check groups
      |
      +---- confirmed stopped? ----+
           | yes                   | no
           v                       v
       INTERRUPTED             NEEDS_RECOVERY
           |
           v
Operator reviews snapshot, diff, logs and external side effects
           |
           v
Retry only if idempotent or explicitly forced
```

**Recommendations:** Never automatically replay a non-idempotent command. Before retry, compare the current workspace with the attempt snapshot and check whether external services, deployments, trades or transactions may already have changed.

## WF-07 — Error classification and retry

```text
Failure
  |
  v
Classify: permanent / transient / quota / timeout / protocol / resource
  |
  +--> permanent ----------> stop + evidence
  +--> quota --------------> persisted cooldown / eligible fallback
  +--> transient ----------> bounded backoff with jitter
  +--> context overflow ---> compact durable state, resume
  +--> same failed idea x3 -> loop breaker / human escalation
```

**Recommendations:** Retry only when the operation is safe and the error class is retryable. Store provider reset timestamps and actual quota data; do not infer exact reset from usage percentages.

## WF-08 — Documentation and decision governance

```text
Behavior/API/config/security change
              |
              v
Update canonical docs + changelog + decision record
              |
              v
Documentation lint / link check / stale-doc check
              |
              v
Reviewer checks code-doc consistency
              |
              v
Evidence stored with job
```

**Recommendations:** Update an existing canonical document before creating a new file. Every architectural change records rationale, alternatives, consequences and reversibility.

## WF-09 — Resource governance and cleanup

```text
Job requests resources
       |
       v
Admission: RAM / disk / CPU load / active slots
       |
       v
Run under resource scope (cgroup/systemd target)
       |
       v
Observe RSS, swap, GPU, disk growth, FDs and logs
       |
       v
Throttle / pause / terminate on threshold
       |
       v
Bounded cleanup + retention + audit event
```

**Recommendations:** The v0.1 implementation admits conservatively and caps concurrency/logs/snapshots, but does not yet enforce hard cgroup resource ceilings. That is an explicit precondition for unattended multi-agent scale.

## WF-10 — Milestone release

```text
Milestone scope + exit criteria
             |
             v
Implementation tasks complete
             |
             v
All failure-injection tests pass
             |
             v
Independent review + security review
             |
             v
Docs + evidence bundle + decision record
             |
             v
Operator approves release / next milestone
```

**Stop conditions:** missing acceptance test, unknown process cleanup, failed recovery restore, unexplained deletion, unapproved scope change, disk/RAM risk, reviewer rejection, or absent evidence blocks milestone advancement.
