# ADR-0001: Supervisor-first implementation

- **Status:** Accepted as the v0.1 implementation sequence.
- **Date:** 2026-12-12.
- **Decision owner:** Project operator (initial scaffold decision; requires operator review).

## Context

Agent sessions, model quotas and coding harnesses are not durable authorities. Process cleanup, job state, workspace preservation and completion evaluation must survive worker death and context loss. Adding multi-agent concurrency before these controls would multiply failure modes and make lost work harder to diagnose.

## Decision

Implement the durable supervisor, external snapshots, workspace boundaries, protected acceptance assets and evidence-based completion before model-provider routing, multi-agent scheduling or a GUI. Keep one active execution slot in v0.1.

## Alternatives considered

1. Start with a multi-agent harness and add reliability later. Rejected because the harness would own too much transient state and introduce concurrent writers before recovery is proven.
2. Build a full desktop dashboard first. Rejected because it adds host overhead without enforcing correctness.
3. Rely on agent instructions and periodic Git commits. Rejected because model instructions cannot guarantee process cleanup, file integrity or independent completion.

## Consequences

- Initial throughput is intentionally limited to one active job.
- Host-specific Bubblewrap and reboot/recovery drills remain release gates.
- cgroup enforcement and real reviewer identity attestation are required before unattended scale.
- The operator must define project-specific behavioral tests and protected acceptance paths.

## Reversibility

The one-job policy and SQLite implementation can be replaced later, but migration requires preserving job IDs, attempt history, evidence and recovery snapshots.
