# Quality gates

## Non-negotiable completion rule

A worker's response is not a completion signal. Only the supervisor may mark a job `COMPLETED`, and only after all required gates pass and supervisor-generated evidence has been persisted.

## Gate sequence

1. **Contract validity:** non-empty requirements, unique IDs, failure-class references, acceptance coverage, a behavioral command and a distinct reviewer identity.
2. **Worker result:** process exited within deadline with exit code zero.
3. **Preservation:** every file in the original baseline still exists unless its deletion matches an operator-approved pattern. This detects file loss, not every semantic feature regression.
4. **Required artifacts:** all required documentation and deliverable paths exist inside the workspace.
5. **Behavioral checks:** tests demonstrate requested behavior from the real program interface where feasible.
6. **Regression checks:** existing tests and API/feature compatibility checks pass.
7. **Security checks:** permissions, path boundaries, secrets handling and destructive behavior are reviewed.
8. **Documentation checks:** relevant docs and changelog are updated; no duplicate canonical docs are introduced.
9. **Independent review:** separately configured reviewer process returns success and produces review evidence.
10. **Traceability:** each requirement is linked to at least one required check; all linked required checks pass.
11. **Evidence persistence:** logs and evidence JSON are written outside the workspace; evidence hash is recorded in the event ledger.

Any required check that fails, times out, is missing or cannot be interpreted blocks completion.

## Minimum working implementation

A feature is not accepted merely because a module or interface exists. Acceptance must demonstrate:

- Real input reaches the implementation.
- The main success path produces the requested result.
- Invalid input and expected failures produce defined errors rather than hangs or silent corruption.
- The result is observable through the public interface or runtime behavior.
- Relevant regression behavior remains intact.
- Documentation describes actual behavior and limitations.
- No placeholder body, hard-coded fake result or skipped test is used to satisfy the check.

## Example acceptance contract

```json
{
  "requirements": [
    {"id": "REQ-001", "description": "Return the correct result", "failure_ids": ["F-006", "F-011"]}
  ],
  "acceptance": {
    "required_paths": ["README.md", "CHANGELOG.md"],
    "checks": [
      {"id": "TEST-001", "kind": "command", "role": "behavioral",
       "argv": ["python3", "-m", "unittest", "discover", "-s", "tests"],
       "requirement_ids": ["REQ-001"]}
    ],
    "review": {
      "reviewer_id": "independent-reviewer",
      "argv": ["python3", "tools/review.py"],
      "requirement_ids": ["REQ-001"]
    }
  }
}
```

## Required project-level checks

For software projects, configure relevant checks explicitly:

- Formatting and linting.
- Static analysis/type checks.
- Unit tests.
- Integration tests.
- Runtime smoke tests against the actual CLI/server/UI entry point.
- Backward-compatibility/API checks.
- Security/dependency checks.
- Documentation/link checks.
- Build/package checks.
- Feature-specific tests proving no requested behavior was removed.

Do not add generic commands that do not apply to the project merely to increase the apparent test count.

## Reviewer responsibilities

The reviewer must inspect the requirement contract, baseline, diff, tests, logs, acceptance output, public API changes, deletion list, security boundary and docs. The reviewer must explicitly identify missing functionality, stubs, disabled tests, unjustified scope reduction and claims without evidence.

A reviewer command returning zero is only as strong as its implementation. Production integration must bind reviewer identity to a separate model/session or human reviewer and persist the full review report. The v0.1 CLI enforces a distinct reviewer label and separate process; the label itself is not cryptographic identity proof.

## Milestone gate

A milestone cannot advance until:

- All milestone requirements map to tests and evidence.
- All P0 failure-injection tests pass.
- No unresolved `NEEDS_RECOVERY` job exists.
- No unapproved destructive change or placeholder is present.
- Independent reviewer accepts.
- Documentation and decision records are current.
- The operator approves the milestone.
