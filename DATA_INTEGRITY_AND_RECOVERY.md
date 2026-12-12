# Data integrity and recovery

## Preservation baseline

Before a job starts, LAP records an inventory of existing regular files and safe symlinks, hashes regular-file contents, captures file sizes and creates a TAR recovery snapshot outside the workspace. `.git`, `.lap`, build output and common caches are excluded from the snapshot to avoid copying large generated data; Git HEAD is recorded in the event log when available.

This snapshot is a recovery aid, not a replacement for version control or a full system backup. The exclusion list must be reviewed for projects where those paths contain important user data. The original file baseline is used to reject undeclared deletions. Every job must also list `acceptance.protected_paths` covering its test suites, reviewer scripts and other acceptance-contract assets. Bubblewrap mounts these paths read-only; the supervisor compares their baseline hashes again after worker, checks and reviewer complete. In unsafe mode, post-run hash checks still detect persistent tampering, but cannot prevent transient edits. Semantic feature/API preservation still requires explicit feature manifests and regression tests.

## Snapshot properties

- Created before first execution and before every retry.
- Stored outside the agent-writable workspace.
- Bounded by `max_snapshot_bytes` and available-disk reserve.
- Contains regular files, directories and in-workspace symlinks; escaping symlinks are rejected.
- Restored only to a new or empty directory using the Python tar data extraction filter.
- Initial baseline remains authoritative across retries; retry snapshots preserve the current attempt state separately.

## Recovery sequence

1. Stop or isolate all workers for the affected workspace.
2. Preserve current workspace, SQLite database, logs and evidence before attempting repair.
3. Run `lap recover` and inspect process identity and resulting state.
4. Compare current files against original baseline, attempt snapshot and Git status.
5. Identify whether external side effects occurred (deploy, DB migration, transaction, trade, upload, notification).
6. Restore into a separate directory first; verify checksums and tests there.
7. Reconcile differences manually; do not blindly overwrite the live workspace.
8. Only after review, retry or promote restored files.

## Git policy

- Prefer a clean, named Git commit before a substantial job.
- Record branch, HEAD and porcelain status in the job baseline (additional Git diff/bundle capture is planned).
- Protect `.git` metadata as read-only in the default Bubblewrap sandbox.
- Never run `git clean`, `reset --hard`, force push, branch deletion or history rewrite without explicit operator authorization.
- Do not treat a clean Git tree as sufficient backup if ignored/untracked user data exists.

## Backup policy

Back up the LAP state directory separately from the project. For important work, maintain at least one independent copy on another physical device or encrypted backup target. Periodically restore into a fresh directory and compare hashes. A backup that has never been restored is unverified.

## Retention

Do not delete snapshots/logs/evidence for active, failed, interrupted or unresolved jobs. Define retention by terminal state and age, and preserve milestone/release evidence longer. Automated garbage collection is deferred; no current cleanup command deletes snapshots automatically.
