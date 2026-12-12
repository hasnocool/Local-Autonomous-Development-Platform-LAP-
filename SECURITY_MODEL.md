# Security model

## Assets to protect

1. Existing project source, assets, Git history and uncommitted work.
2. User home directory, credentials, SSH keys, API keys, browser profiles and other projects.
3. LAP job database, snapshots, locks, logs and completion evidence.
4. Model/provider credentials and authenticated external services.
5. Host availability: RAM, CPU, GPU, disk, file descriptors and process table.

## Threats

- A worker intentionally or accidentally writes outside its project.
- An agent follows hallucinated paths, overwrites a sibling project or deletes existing functionality.
- A child process outlives its agent or supervisor.
- A tool command reads credentials or sends project data to a remote endpoint.
- Concurrent workers race on the same working tree.
- A worker alters its own evidence, tests or review report.
- A malformed spec causes command injection, traversal or excessive resource use.

## Security controls in v0.1

- Canonical workspace resolution and state/workspace separation.
- Reject unsafe relative acceptance paths and symlinks escaping the workspace.
- Worker commands are argv arrays; shell strings are not accepted by the spec parser. A shell may only be invoked explicitly as an argv element, for example `bash -lc`, which remains powerful and must be reviewed.
- Safe execution uses Bubblewrap: system directories read-only, only workspace writable, `.git` read-only, ephemeral `/tmp`/home, network disabled unless explicitly enabled.
- No host environment variables are inherited by default. Only a small clean environment and explicitly declared job variables are passed.
- State directory permissions are set to 0700; SQLite file to 0600 where supported.
- State/snapshot/log/evidence paths are outside the workspace and not mounted in the worker sandbox.
- Process groups, supervisor-issued launch tokens and deadlines provide best-effort worker/descendant cleanup. A detached child that deliberately removes the token and keeps no observable pipe may evade user-space discovery; uncertain cleanup remains `NEEDS_RECOVERY`. Kernel cgroups are required for hard containment.
- Job specs require protected paths for tests/reviewer assets. Bubblewrap mounts these paths read-only; the supervisor re-hashes them after all acceptance commands. Unsandboxed mode can only detect persistent changes after execution.
- Global execution lock prevents concurrent workspace writers.
- Retry of non-idempotent work requires explicit operator override.

## Important Bubblewrap caveats

- Safe mode fails closed when `bwrap` is unavailable.
- Bubblewrap user namespaces must be enabled and correctly configured by the host.
- The worker can read the system paths mounted read-only. The implementation does not bind the user's home directory, but the exact host mount configuration must be reviewed on the target distro.
- Network is disabled by default; opting in grants the worker network access from its isolated namespace. Any credentials needed must be supplied deliberately and should be short-lived/scoped.
- `.git` metadata is read-only in safe mode; agents can inspect Git state and modify project files but cannot stage/commit. Git write support should be added only through a supervisor-mediated, auditable operation.
- GPU devices are not passed through in the default minimal `/dev` namespace.
- Bubblewrap is not a replacement for a VM or a hardened container against a kernel exploit.

## Unsandboxed mode

`--unsafe-unsandboxed` runs the process with the user's ordinary permissions. Workspace path validation does not restrict the process's filesystem access. Only use it with trusted commands in disposable test projects. It is not suitable for unattended agents.

## Destructive operations

The following require explicit operator authorization and a decision record before execution:

- Deleting or replacing existing source, assets, APIs, tests or docs.
- Git reset, clean, checkout-overwrite, rebase, force-push, branch deletion or history rewrite.
- Recursive deletion, formatting large trees, schema/data migrations or database drops.
- Installing/removing system packages, changing boot/security settings or modifying user services.
- Network deployment, trading, payments, account changes or external side effects.

No model may authorize these actions on the user's behalf.

## Credential handling

Do not inherit the full shell environment. Use short-lived, least-privilege credentials in a secret broker or explicit one-job injection. Do not put secrets in job spec files, workspace `.env`, logs, evidence, prompts or reviewer artifacts. Redact sensitive values before persistence. The v0.1 program has no dedicated secret broker; do not pass credentials until one exists or an operator has secured a deliberate injection method.

## Security acceptance

Before connecting untrusted models/harnesses, verify:

- bwrap workspace-only writes and read-only `.git` behavior.
- no access to home credentials or LAP state.
- no network unless explicitly configured.
- traversal and symlink tests reject escapes.
- child process cancellation and restart recovery work.
- unsandboxed mode is visibly flagged and never the default.
