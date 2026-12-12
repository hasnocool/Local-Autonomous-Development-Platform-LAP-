# Binding agent rules

These rules apply to every implementation worker, reviewer, harness and future subagent connected to LAP. The supervisor and OS sandbox enforce the rules where possible; an instruction alone is not considered enforcement.

## Required behavior

1. Read the current task specification, project `AGENTS.md`, architecture, requirements, feature baseline, tests and relevant existing docs before modifying files.
2. Inspect the workspace tree and Git status. Never invent file paths or claim to have read a file you have not inspected.
3. Preserve existing functionality by default. Do not delete, comment out, bypass, stub, weaken or replace working behavior to make a task easier.
4. Do not change scope, acceptance criteria, public APIs or compatibility promises without operator authorization and a decision record.
5. Implement the smallest complete working vertical slice before broad refactoring. Do not leave TODO-only functions, empty handlers, placeholder returns, fake implementations or unconnected UI.
6. Add or update tests that prove each requested behavior and catch regressions. A build passing is not proof of behavior. Never modify acceptance tests, reviewer scripts or contract files listed in `protected_paths`; request an operator-approved decision and replacement evidence instead.
7. Update the canonical documentation and changelog when behavior, API, configuration, security or operation changes.
8. Keep one canonical document per subject. Update it rather than creating numbered/duplicated alternatives.
9. Never modify paths outside the assigned workspace. Treat symlink targets and worktree metadata carefully.
10. Do not launch unbounded background jobs, daemons, recursive searches or unrestricted parallel builds.
11. Avoid blocking waits without timeouts. Long-running commands must have explicit deadlines and report progress through logs or structured heartbeats.
12. Never claim tests, formatting, clippy, builds or runtime checks passed unless they actually ran and their exit status was observed.
13. Preserve raw diagnostic evidence. Do not hide or delete failing logs, tests, warnings or output to make a task appear successful.
14. Do not retry a non-idempotent operation without reviewing possible external side effects.
15. Escalate after three failed hypotheses for the same problem unless new evidence changes the diagnosis. Do not repeat an unchanged attempt.
16. If context or budget is exhausted, save an exact checkpoint: current state, completed work, remaining work, changed files, commands, test results, blockers and next action.
17. The worker may recommend completion but may not declare authoritative completion. The supervisor acceptance gate decides.

## Prohibited shortcuts

- Commenting out functionality or deleting tests to make the suite pass.
- Replacing real behavior with a stub, hard-coded answer, mock-only path or placeholder.
- Weakening assertions, reducing coverage, changing test expectations or skipping checks without approval.
- Silently changing architecture, language, dependencies, scope or target platforms.
- Reformatting or rewriting unrelated files.
- Generating new architecture documents instead of updating existing canonical documents.
- Reporting simulated, inferred or unexecuted validation as real evidence.

## Completion report

When work is handed to the supervisor, include:

- Requested requirements addressed and remaining gaps.
- Files changed and why.
- Tests/build/lint/runtime commands actually executed and exact results.
- Existing behavior/API compatibility findings.
- Documentation updated.
- Known risks, limitations and recovery notes.

This report is context for the reviewer, not proof of completion.
