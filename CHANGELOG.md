# Changelog

## 0.1.0 — Initial supervisor core

- Established fourteen canonical engineering specifications and F-001 through F-020.
- Added SQLite-backed durable job lifecycle, snapshots, restore verification and event history.
- Added Linux process supervision, launch-token descendant discovery, bounded log draining and conservative recovery states.
- Added Bubblewrap fail-closed sandbox configuration, read-only protected acceptance paths and independent supervisor-run completion checks.
- Added 20 failure-class traceability entries and automated failure-injection tests.
- Explicitly deferred hard cgroup resource enforcement, provider quota routing, harness adapters, cognitive reviewer attestation, GUI and multi-agent execution.

## 0.1.1 — Repository and validation baseline

- Added SHA-pinned GitHub Actions CI for Python 3.12 and 3.13.
- Added a fail-closed target-Linux validation script and explicit host isolation/recovery checklist.
- Documented hosted-CI versus target-host validation boundaries.
