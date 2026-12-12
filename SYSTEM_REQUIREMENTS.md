# System requirements

## Status and scope

This document defines the twenty baseline failure classes for LAP v0.1. A failure identifier is permanent; its description may be refined, but identifiers must never be recycled. Each requirement is testable and is linked to an enforcement mechanism and a failure-injection test in `REQUIREMENT_TRACEABILITY.md`.

**Priority meanings:** P0 = required before unattended coding; P1 = required before sustained use; P2 = important scale/UX capability.

## Failure-class register

| ID | Failure class | Required system behavior | Priority |
|---|---|---|---|
| F-001 | Agent or command timeout | Every worker/check has a deadline; timeout is recorded; no silent infinite wait. | P0 |
| F-002 | Orphaned child process | Every execution owns a process group/scope; cancellation and recovery terminate descendants; uncertain cleanup blocks re-execution. | P0 |
| F-003 | Model quota/rate-limit exhaustion | Classify quota vs transient throttling; honor provider reset/Retry-After; persist cooldown and quota state. | P1 |
| F-004 | Fallback unavailable or inference hang | Route only to eligible fallback; bound connection/response time; mark unavailable when no valid provider exists. | P1 |
| F-005 | Silent scope change or functionality removal | Baseline requirements/features; require recorded authorization and replacement evidence for removals. | P0 |
| F-006 | Stubs, placeholders or skeletons | Required behavior must be exercised by acceptance tests; forbidden placeholder patterns and TODO-only implementations fail review. | P0 |
| F-007 | Workspace escape or hallucinated paths | Resolve all paths against canonical workspace; sandbox write access to workspace only; reject escaping symlinks and unsafe relative paths. | P0 |
| F-008 | Context loss or forgotten project state | Persist requirement contract, job state, plan, checkpoints, decisions and evidence outside the agent session. | P0 |
| F-009 | CPU/RAM/GPU exhaustion and OOM | Admission, concurrency caps, resource telemetry and kernel-enforced limits before scaling workers. | P0/P1 |
| F-010 | Disk exhaustion from caches/logs/artifacts | Bound snapshots/logs, measure free space, enforce retention and safe cache cleanup. | P0 |
| F-011 | Missing tests or weak guardrails | Requirements map to executable behavioral and regression checks; required checks cannot be omitted silently. | P0 |
| F-012 | No independent reviewer | A reviewer process distinct from the implementation worker evaluates the diff and requirement evidence. | P0 |
| F-013 | Retry loops and repeated failed hypotheses | Classify errors; bounded attempts/backoff; stop after three same-hypothesis failures without new evidence. | P0/P1 |
| F-014 | Silent hang or hidden tool error | Record command start/exit, heartbeat/progress, log output, timeout and process status. | P0 |
| F-015 | Concurrent edits/clobbering | Single-writer workspace lease by default; isolated Git worktrees for future parallelism; conflict detection before merge. | P0 |
| F-016 | Documentation drift and duplicated docs | One canonical document per subject; changes to interfaces/behavior update docs and change log. | P1 |
| F-017 | Turn/token/budget exhaustion | Persist resumable jobs independent of model context; budget exhaustion pauses safely instead of pretending completion. | P1 |
| F-018 | Heavy GUI/agent overhead harms host | Minimal control surface; resource budgets for UI, telemetry and background services; benchmark before adding dashboards. | P2 |
| F-019 | Malformed tool output/protocol failure | Validate schemas; bound payloads; classify malformed responses; preserve raw diagnostic evidence. | P1 |
| F-020 | Unverified task completion | Only supervisor-generated evidence can transition a job to `COMPLETED`; worker self-report is informational only. | P0 |

## Global invariants

### INV-001 — Preserve existing functionality

Before changes, inventory the workspace, existing tests, public interfaces, feature flags, docs and current Git revision/status. Existing files and features are protected by default. Deletion or replacement requires a documented decision, approved deletion list, replacement behavior, compatibility impact and regression evidence. File-preservation checks are necessary but not sufficient: the project must maintain a feature/API baseline for semantic behavior.

### INV-002 — Recovery is independent of the agent

The supervisor owns job state, attempts, locks, checkpoints, process identity, cancellation, recovery, evidence and completion. Agent sessions are disposable workers. Killing or restarting a model process must not erase the durable job or its recovery snapshot.

### INV-003 — Completion is evidence-based

No job or milestone is complete solely because an agent says it is complete, a diff exists, or compilation succeeds. Required behavioral checks, regression checks, docs, independent review and evidence must pass. A failed or unknown check is not a pass.

### INV-004 — No silent scope change

Only the user/operator can authorize material scope changes, feature removals, destructive actions or a weaker acceptance contract. The change is recorded before implementation.

### INV-005 — Fail closed on uncertain ownership

If process identity, workspace identity, snapshot integrity or cancellation cannot be established, do not guess. Mark `NEEDS_RECOVERY` and require operator reconciliation.

## Measurable acceptance

A release is acceptable only when:

1. All P0 requirements have an automated test or a documented operator-enforced control.
2. Every requirement ID links to at least one control and one test in the traceability matrix.
3. Failure-injection tests prove worker timeout, child cleanup, supervisor restart, protected-file deletion, missing tests, review rejection, state persistence and snapshot restoration.
4. No required test is skipped or downgraded without a decision record.
5. The release report distinguishes implemented, partially implemented and not implemented controls.
