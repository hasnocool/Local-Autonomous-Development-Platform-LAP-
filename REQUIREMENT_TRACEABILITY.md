# Requirement traceability

## Traceability chain

```text
Failure class
    |
    v
System requirement / invariant
    |
    v
Enforcement mechanism
    |
    v
Failure-injection test
    |
    v
Observed evidence
    |
    v
Verified acceptance result
```

Every failure class has a permanent ID. New failure classes append to the register; IDs are never reused. A test result must point to a concrete command, exit status and evidence file. Unknown, skipped or inconclusive results are not passes.

## Failure → requirement → control → test

| Failure ID | Requirement/invariant | Enforcement mechanism | Test ID | Evidence |
|---|---|---|---|---|
| F-001 | R-001 bounded execution | Per-command timeout + process cleanup | FI-001 | worker log, exit result, final state |
| F-002 | R-002 no orphan process | Process group + launch-token scan + bounded pipe drain + `NEEDS_RECOVERY`; cgroup containment planned | FI-002 | process-group scan, cleanup result, recovery event |
| F-003 | R-003 quota awareness | Future provider router and persisted cooldown | FI-003 | mock-provider trace |
| F-004 | R-004 bounded fallback | Future router timeout and unavailable state | FI-004 | mock-provider trace |
| F-005 | R-005 preserve feature scope | Baseline manifest + approved deletion patterns + decision record | FI-005 | baseline/current manifests |
| F-006 | R-006 real implementation | Behavioral tests and reviewer | FI-006 | test/review report |
| F-007 | R-007 workspace confinement | Canonical path guard + Bubblewrap | FI-007 | path denial + host file hash |
| F-008 | R-008 durable context | SQLite job record + snapshots + checkpoints | FI-008 | database/event/snapshot hashes |
| F-009 | R-009 resource safety | Admission now; cgroup/GPU enforcement planned | FI-009 | meminfo/cgroup telemetry |
| F-010 | R-010 storage safety | Snapshot cap, disk admission, log cap | FI-010 | disk usage and log sizes |
| F-011 | R-011 required tests | Contract validator + protected_paths read-only mount + post-run hash gate + acceptance commands | FI-011 | test exit status, protected-path evidence |
| F-012 | R-012 independent review | Separate reviewer command; future identity attestation | FI-012 | reviewer report/exit status |
| F-013 | R-013 bounded retries | Retry budget now; loop-breaker in orchestrator | FI-013 | retry event history |
| F-014 | R-014 observability | Bounded logs, process status, timeout, exit code | FI-014 | command log/events |
| F-015 | R-015 single writer | Global execution lock | FI-015 | lock conflict output |
| F-016 | R-016 canonical docs | Required paths/review; future doc lint | FI-016 | doc check/review |
| F-017 | R-017 context-budget recovery | Durable state substrate; model adapter deferred | FI-017 | checkpoint/restart record |
| F-018 | R-018 bounded overhead | Minimal CLI; future GUI resource budget | FI-018 | host process telemetry |
| F-019 | R-019 schema validation | JSON spec validator now; adapter validation later | FI-019 | malformed payload test/log |
| F-020 | R-020 evidence-only completion | Supervisor state machine and evidence gate | FI-020 | evidence JSON + completion event |

## Job-level traceability

Every job specification contains:

- Requirement IDs and descriptions.
- Failure-class IDs addressed.
- One or more acceptance checks per requirement.
- A behavioral test command.
- A separate review command with a different reviewer ID.
- Required documentation/deliverable paths.

The completion evidence includes a `requirement_traceability` object, listing each requirement, mapped check IDs and pass status. The evaluator rejects any required check that fails. Project-specific semantic feature/API baselines remain the responsibility of the project acceptance contract.

## Evidence quality

Evidence must be reproducible and attributable: command argv, environment policy, job/attempt, tool/provider version where applicable, timestamps, exit status, log path/hash and final state. Screenshots, agent narratives and unverified summaries may supplement evidence but cannot replace executable results.
