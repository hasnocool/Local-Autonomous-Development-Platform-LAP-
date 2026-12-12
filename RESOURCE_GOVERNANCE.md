# Resource governance

## Objectives

Protect the host so a coding job cannot make the desktop unusable, exhaust RAM, trigger OOM, fill NVMe or leave background processes consuming resources after the task ends.

## v0.1 controls

| Resource | Current control | Limitation |
|---|---|---|
| Concurrency | One global active execution lock. | No weighted task queue yet. |
| RAM | Admission requires configurable `MemAvailable` minimum. | No hard memory ceiling for a child process. |
| CPU | Admission rejects extreme system load. | No CPU quota/throttle per job. |
| GPU | Not exposed by the Bubblewrap device namespace by default. | No telemetry, VRAM admission or GPU scheduling. |
| Disk | Snapshot-size ceiling, free-space admission, bounded logs. | No complete artifact/cache retention daemon. |
| Process count | One execution group per job; process-group cleanup. | No cgroup pids.max enforcement. |
| Time | Bounded worker, acceptance and review timeouts. | A stuck kernel or uninterruptible D-state task may not terminate immediately. |
| Output | Captured command logs capped by policy. | The process stream is drained after cap to avoid child blockage. |

The initial policy is a conservative admission layer, not full resource isolation. The 3 GiB RAM and 2 GiB disk reserves are conservative starting values for the stated 16 GiB development machine; tune only after measuring the actual host. Before unattended use, implement cgroup v2 or systemd user scopes with CPU, memory, pids and I/O controls.

## Default policy

```json
{
  "max_log_bytes": 10485760,
  "max_snapshot_bytes": 2147483648,
  "min_available_memory_mb": 3072,
  "min_free_disk_mb": 2048,
  "max_parallel_jobs": 1,
  "max_attempts": 5
}
```

These defaults are starting safeguards, not hardware-specific performance claims. Tune them only after observing real resource use.

## Conservative operating policy for a 16 GiB system

- Keep one heavy build/coding job active.
- Avoid simultaneous large-model loads and parallel builds.
- Keep a substantial RAM reserve for the desktop, browser and filesystem cache.
- Start with one inference server and one worker; do not count CPU threads as available memory.
- Pause admission when swap is growing rapidly, `MemAvailable` falls below the policy floor, disk space falls below reserve, GPU VRAM is nearly full, or load remains excessive.
- Measure browser tabs and video decode before replacing the browser or adding a browser project.

These are operational recommendations, not settings currently hard-enforced by LAP.

## Required future kernel enforcement

Use cgroup v2 or `systemd-run --user --scope` with explicit properties where supported:

- `MemoryMax` / `MemoryHigh` and swap policy.
- `CPUQuota` / `CPUWeight`.
- `TasksMax` (process/thread cap).
- I/O weight or maximum where available.
- GPU memory monitoring/admission via device-specific telemetry; GPU isolation varies by driver.
- A delegated cgroup subtree that the supervisor owns and can kill as a unit.

Test on the user's actual Linux distribution and cgroup configuration. Do not claim resource enforcement merely because `systemd-run` exists.

## Disk lifecycle

- State, snapshots, logs and evidence are outside the project and should be on a durable local filesystem.
- Snapshots are not deleted while a job is active, failed or unresolved.
- Log files are capped per command; rotate/archive only after evidence retention rules permit.
- Cache cleanup is allowlisted by cache type and ownership. Never run broad `rm -rf` cleanup against project trees.
- Do not delete Cargo, compiler, model or package caches by size alone; confirm they are reproducible and not active.
- Monitor inode availability as well as free bytes.
- Before creating a snapshot or large build, check free space and preserve a configurable reserve.

## Telemetry

Track at minimum: `MemAvailable`, swap in/out, process RSS, peak RSS, CPU time, system load, GPU utilization/VRAM/temperature when applicable, cgroup events, free disk, inode availability, process/thread count, open file descriptors, log growth, snapshot size and execution duration.
