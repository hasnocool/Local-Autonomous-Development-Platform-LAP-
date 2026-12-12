# Observability and incident response

## Required event model

Every meaningful state change is recorded with timestamp, job ID, event type and structured details. Current events include job creation, baseline capture, resource admission, execution mode, process start, worker exit/failure, snapshot creation, recovery, retry and completion decision.

## Required per-command evidence

- Command argv (no implicit shell string).
- Workspace and job/attempt identity.
- Start/end timestamps and timeout.
- PID, process-group ID, process start ticks and OS boot ID when available.
- Exit code or signal outcome.
- Bounded combined stdout/stderr log and truncation marker.
- Resource admission result.
- Acceptance/reviewer output and result.

Never log secrets or full inherited environments. The current MVP does not capture periodic heartbeats, per-process CPU/RSS, GPU telemetry or cgroup events; those are P1 work.

## Dashboard design principles

Keep a small control surface, not a wall of metrics. Show only:

1. Host health: available RAM, swap trend, free disk, active worker and GPU pressure where relevant.
2. Current job: state, elapsed time, last heartbeat/output, current command and next gate.
3. Reliability: child process count, last exit code, timeout/retry count and unresolved recovery status.
4. Completion: requirement pass/fail, reviewer verdict and evidence location.

Use drill-down for logs and detailed telemetry. Do not render every token, internal metric or agent thought in the main dashboard. The GUI must obey the same resource budget as workers.

## Incident severity

- SEV-1: data loss, unauthorized host write, credential exposure, external destructive side effect.
- SEV-2: host OOM/unresponsive, unresolved process tree, state database corruption, disk exhaustion.
- SEV-3: repeated task failure, quota exhaustion, model outage, failed acceptance/review.
- SEV-4: documentation drift, performance regression, UI overhead.

## Incident steps

1. Stop new admissions.
2. Preserve state directory, SQLite DB/WAL, logs, evidence, kernel/systemd logs and workspace snapshot.
3. Identify active process groups and resource pressure.
4. Terminate only process groups whose identity is verified; otherwise isolate and escalate.
5. Do not delete caches or logs until evidence and data integrity are secured.
6. Reconcile workspace changes with baseline and Git.
7. Reproduce in a disposable workspace/VM.
8. Create a failure-class issue, root-cause record, corrective action and regression test.
9. Reopen admission only after the relevant failure-injection test passes.

## Host telemetry to collect on Linux

```bash
journalctl -b -p warning..alert
journalctl -k -b | grep -Ei 'oom|killed process|out of memory|nvrm|amdgpu|gpu|hung task|blocked for more than'
systemctl status systemd-oomd
free -h
vmstat 1 10
df -h
df -i
ps -eo pid,ppid,pgid,stat,%cpu,%mem,rss,etime,cmd --sort=-rss | head -40
cat /proc/meminfo
```

For NVIDIA, collect `nvidia-smi`; for AMD, use the installed supported telemetry tool (for example `rocm-smi` or `amdgpu_top`, depending on driver). Inspect Firefox `about:processes` and `about:memory` when browser memory is implicated.

## Log integrity

LAP writes evidence and logs outside the worker-writable workspace. For higher assurance, add hash chaining or signed event records and remote append-only backup. SQLite is durable local state, not tamper-proof evidence against a compromised user account or root process.
