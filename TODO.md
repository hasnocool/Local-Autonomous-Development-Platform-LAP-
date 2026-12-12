# Implementation TODO

This is the canonical human-readable plan. `TODO.json` is the machine-readable source of milestone/task state. Update both in the same change; do not create alternate TODO files.

Statuses: `DONE`, `IN_PROGRESS`, `BLOCKED`, `NOT_STARTED`. A task is DONE only with evidence linked from the release/test report.

## M0 — Requirements and repository foundation

- [x] Create the 14 canonical specification documents and repository structure.
- [x] Establish F-001 through F-020 permanent failure IDs.
- [x] Define INV-001 preservation, INV-002 agent-independent recovery and INV-003 evidence-based completion.
- [x] Define job spec requirements and requirement-to-check traceability.
- [x] Provide Python 3.12+ package, CLI and machine-readable TODO.
- [ ] Operator review/approval of requirements and threat model.

Exit conditions: all requirements have IDs, controls, tests or an explicit deferred status; no contradictory completion rule; specifications reviewed.

## M1 — Durable supervisor, workspace protection and completion gates

- [x] SQLite WAL job ledger, conditional state transitions and event history.
- [x] Job submission with workspace inventory and external attempt snapshot.
- [x] Process-group execution, command deadline, bounded log capture and descendant cleanup.
- [x] Startup recovery and explicit `INTERRUPTED` / `NEEDS_RECOVERY` states.
- [x] Global single-writer execution lock.
- [x] Default Bubblewrap sandbox; fail closed when unavailable; explicit unsafe opt-in.
- [x] Protected baseline-file deletion gate.
- [x] Required artifact checks, behavioral test command, separate reviewer command and evidence JSON.
- [x] Retry guard for non-idempotent jobs and per-attempt snapshots.
- [x] Unit/failure-injection tests for implemented paths.
- [x] Add Python 3.12/3.13 GitHub Actions CI and a fail-closed target-host validation script.
- [ ] Run safe-mode isolation tests on the target Linux host with Bubblewrap installed.
- [ ] Perform abrupt supervisor-kill/reboot recovery test on a disposable VM.
- [ ] Validate restore, checksums and snapshot retention on the actual project workspace.

Exit conditions: all automated tests pass in CI and locally; host isolation tests prove no writes outside workspace; child process cleanup verified after supervisor death; evidence-only completion verified; operator accepts recovery drill.

## M2 — OS resource enforcement and storage lifecycle

- [ ] Cgroup v2/systemd scope per job with CPU, Memory, Tasks and I/O limits.
- [ ] Peak RSS/CPU/swap/disk/file-descriptor telemetry and alert thresholds.
- [ ] GPU discovery and VRAM admission for NVIDIA and AMD drivers.
- [ ] Disk/inode pressure admission and bounded artifact retention.
- [ ] Snapshot integrity hashes and scheduled restore verification.
- [ ] Log rotation/redaction and append-only remote evidence backup.

Exit conditions: resource fault injections demonstrate bounded host impact; cleanup never removes active/recovery artifacts; backup restore succeeds.

## M3 — Model and harness integration

- [ ] Adapter interface for OpenCode, Hermes, Oh My Pi and direct CLI workers.
- [ ] Provider/model registry with capabilities, context limits, quotas and privacy constraints.
- [ ] Rate-limit and quota classifiers; persisted Retry-After/reset cooldowns.
- [ ] Eligible fallback routing and explicit no-provider-available pause.
- [ ] Structured progress/heartbeat/checkpoint protocol.
- [ ] Context compaction and resume without losing requirements or decisions.
- [ ] Three-failed-hypotheses loop breaker and retry budget.
- [ ] Protocol/schema validation and malformed-output injection tests.

Exit conditions: adapter conformance suite passes; model-session death does not lose jobs; quota exhaustion never causes an infinite wait or false completion.

## M4 — Independent QA, feature preservation and documentation governance

- [ ] Feature/API manifest format and baseline capture.
- [ ] Semantic regression tests generated/maintained per project.
- [ ] Independent reviewer session identity and structured ACCEPT/REJECT/INCONCLUSIVE report.
- [ ] Stub/placeholder detection with project-specific allowlist and human review.
- [ ] Documentation index, stale-link and duplicate-canonical-doc checks.
- [ ] Decision records and approval workflow for destructive/scope changes.
- [ ] Requirements coverage and release evidence bundle.

Exit conditions: reviewer can reject plausible but incomplete changes; feature removal requires authorization and replacement evidence; all acceptance evidence is attributable.

## M5 — Minimal operator control center

- [ ] Lightweight CLI-first dashboard for host health, active job, current phase, gate status and recovery state.
- [ ] Drill-down logs and event history; no high-frequency token/metric firehose.
- [ ] Notifications for stalled, quota-exhausted, failed and recovery-required jobs.
- [ ] Resource profiling and UI budget tests on 16 GiB target machine.

Exit conditions: control center does not materially degrade desktop responsiveness; operators can identify why a job is waiting/failed within one view.

## M6 — Safe parallelism and project pilots

- [ ] Isolated worktree per independent task.
- [ ] Merge coordinator with conflict detection and regression re-run.
- [ ] Weighted resource-aware queue with one heavy job by default.
- [ ] Pilot on a disposable project, then selected C&C Rust port task, then other repositories.
- [ ] No live trading, deployment or other external side effects without manual approval.

Exit conditions: concurrency fault tests pass; no lost updates; pilot tasks meet acceptance criteria with recoverable state and independently reviewed evidence.

## Current release note

LAP v0.1 implements a local supervisor core and documents the complete intended platform. It does **not** yet implement model-provider quota routing, true multi-agent orchestration, kernel-enforced resource ceilings, GPU scheduling, reviewer identity attestation or a GUI. Do not treat M1 as production-ready until the host-specific safe-mode and abrupt-restart drills are complete.
