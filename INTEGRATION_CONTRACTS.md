# Integration contracts

## General rules

Every integration is an untrusted boundary. It must have a versioned schema, explicit timeout, bounded payload/logging, error classification, cancellation, idempotency policy, capability declaration and structured evidence. No integration owns job lifecycle or can directly set `COMPLETED`.

## Coding harness contract

Input:

- Job ID and attempt ID.
- Immutable requirement/acceptance contract.
- Workspace mount/path and allowed capabilities.
- Time/resource/network budget.
- Relevant project docs, feature baseline and checkpoint.

Output:

- Structured progress events (optional heartbeat, phase, current requirement).
- Requested tool operations.
- Changed-file summary.
- Context checkpoint on stop.
- Worker final report (advisory only).

The harness must not write to LAP state, snapshots or evidence. The supervisor observes exit and test results independently.

## Model provider contract (future)

Required provider metadata: provider/model ID, endpoint class, capability, context window, max output, streaming support, tool-call schema, quota type, reset timestamp source, rate limits, pricing/usage telemetry and health status.

Error classes:

- `RATE_LIMIT`: transient request limit; honor `Retry-After`.
- `QUOTA_EXHAUSTED`: budget exhausted until provider reset; persist actual reset metadata.
- `AUTH`: permanent until credentials/configuration change.
- `CONTEXT_OVERFLOW`: compact durable context or choose eligible larger-context model.
- `UNAVAILABLE`: bounded retry/fallback.
- `TIMEOUT`: cancel request and preserve job checkpoint.
- `MALFORMED_RESPONSE`: reject schema and preserve raw diagnostic (redacted).
- `TOOL_FAILURE`: classify tool exit, timeout and permission outcome separately.

A fallback is eligible only if it meets task capability, context, tool, privacy, cost and authorization constraints. If none qualifies, pause the job. Never silently route private or authenticated work to an unapproved provider.

## Tool/plugin contract

- Strict input schema and allowlisted action names.
- Explicit permission set and side-effect classification.
- Bounded execution time and output size.
- No implicit host shell or arbitrary URL fetching.
- Idempotency key for retryable mutations.
- Cancellation and authoritative exit/result status.
- Audit record for every external side effect.

## Reviewer contract

The reviewer runs after implementation and required tests. It receives the contract, baseline/diff, tests, docs and relevant logs. It returns a structured verdict: `ACCEPT`, `REJECT` or `INCONCLUSIVE`, plus requirement-level findings and evidence references. `INCONCLUSIVE` blocks completion. Reviewer identity must be independently configured and recorded by the orchestrator, not merely asserted by the worker.

The v0.1 runner accepts a separate review command and distinct reviewer label. A production adapter must verify reviewer session/provider identity and persist the full report; v0.1 exit code alone is a limited gate.

## File/workspace contract

The agent operates only within a canonical workspace. All paths are relative to that root; the state directory is separate. Safe-mode worker writes are OS-sandboxed. Future multi-worker execution requires separate Git worktrees and explicit merge conflict resolution.

## Versioning and compatibility

Each adapter has a contract version. Incompatible changes require migration tests and a decision record. Unknown fields are not silently reinterpreted. Every adapter has fake-server/fault-injection tests independent from live provider availability.
