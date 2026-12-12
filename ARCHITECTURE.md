# Architecture

## Design objective

Build an accountable local development system in which job state and enforcement survive model-session failure. The first release implements only the reliability core. Multi-agent orchestration is deliberately deferred until supervisor, workspace protection and completion gates are proven.

## Five layers

```text
┌───────────────────────────────────────────────────────────────┐
│ 1. INTERFACE                                                   │
│ CLI (implemented) | future lightweight control UI / IDE       │
└───────────────────────────────┬───────────────────────────────┘
                                │ job specs / status / approval
┌───────────────────────────────▼───────────────────────────────┐
│ 2. ORCHESTRATION                                               │
│ Durable job API (implemented) | future planner/delegator       │
│ Model/harness adapters and multi-agent scheduler (deferred)    │
└───────────────────────────────┬───────────────────────────────┘
                                │ supervised work request
┌───────────────────────────────▼───────────────────────────────┐
│ 3. RELIABILITY & GOVERNANCE                                    │
│ Supervisor | job ledger | locks | workspace baseline/snapshot │
│ process-group cleanup | acceptance gate | evidence (MVP)      │
│ future quota router | cgroup governor | approval service      │
└───────────────────────────────┬───────────────────────────────┘
                                │ isolated process and contract
┌───────────────────────────────▼───────────────────────────────┐
│ 4. EXECUTION                                                   │
│ Worker command | test commands | reviewer command             │
│ Bubblewrap sandbox (required in safe mode)                     │
│ Future: specialized coding, QA, docs, research agents          │
└───────────────────────────────┬───────────────────────────────┘
                                │ filesystem / process / evidence
┌───────────────────────────────▼───────────────────────────────┐
│ 5. INFRASTRUCTURE                                              │
│ Linux/POSIX | Python 3.12 | SQLite WAL | NVMe/filesystem       │
│ Bubblewrap | process groups | future cgroups/systemd scopes   │
└───────────────────────────────────────────────────────────────┘
```

## Service boundaries

| Service | Owns | Must not own |
|---|---|---|
| CLI/interface | Operator commands and approvals | Authoritative completion decision |
| Job API/spec validator | Requirement contract and schema validation | Agent-created acceptance downgrades |
| Supervisor | State transitions, process ownership, timeout, recovery, locks | Model reasoning or semantic feature truth |
| Workspace guard | Canonical paths, inventory, snapshot, sandbox policy | Permission to delete protected functionality |
| Model/harness adapter | Translate provider/harness requests and responses | Job lifecycle, checkpoint ownership or completion state |
| Resource governor | Admission, concurrency, CPU/RAM/GPU/disk budgets | Agent self-regulation only |
| Acceptance evaluator | Execute required checks and assemble evidence | Trust in worker's success message |
| Independent reviewer | Review diff, behavior, requirements and risks | Modify implementation without becoming a new worker |
| Evidence store | Durable manifests, logs, test reports, decision records | Mutable agent-controlled workspace content |

## Core data ownership

```text
Operator-owned job spec ───────────────┐
                                       ▼
                             Durable SQLite job ledger
                                       │
                    ┌──────────────────┼──────────────────┐
                    ▼                  ▼                  ▼
              Snapshot store     Process registry    Evidence store
                    │                  │                  │
                    └──────────────────┼──────────────────┘
                                       ▼
                              Completion evaluator
                                       │
                              COMPLETED / FAILED
```

All authoritative records live outside the agent-writable workspace. The sandbox worker cannot modify the SQLite ledger, snapshots, logs or evidence.

## Execution topology

- One global writer/execution slot by default.
- One worker command per active job; the supervisor, not the model, owns process group and timeout.
- Test and reviewer commands run after worker exit as separate supervised processes.
- The workspace is writable only to the worker sandbox; system mounts and `.git` metadata are read-only in Bubblewrap mode.
- Network is disabled by default; operator opts in per job.
- Model orchestration and provider routing are adapters behind a future integration contract, not special cases in the lifecycle engine.

## Architectural decisions

| Decision | Rationale | Consequence |
|---|---|---|
| SQLite WAL for v0.1 | Durable, simple local transactional ledger | Single-host service; no distributed coordination |
| Supervisor-owned process groups | Descendant cleanup independent of model | POSIX/Linux-first; cgroup scopes planned |
| External snapshots | Recovery state is not agent-writable | Disk budget and retention are mandatory |
| Bubblewrap fail-closed | Enforce workspace write boundary at OS level | Commands unavailable until installed; explicit unsafe override is auditable |
| One active job | Prevent clobbering on limited RAM machine | Throughput is intentionally constrained |
| Acceptance spec required | No generic claim of correctness | Operator must define behavior-specific checks |
| Separate reviewer command | Independent execution and evidence | Reviewer quality/identity must be governed externally |

## Deferred architecture

Do not add multi-agent parallelism, agent swarms, elaborate metrics dashboards, a custom browser or many model providers until the core has passed the failure-injection suite. Future worker isolation should use Git worktrees and delegated cgroups, not concurrent writes to one working tree.
