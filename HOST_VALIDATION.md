# Target Linux Host Validation

This document defines the installation and host-validation procedure required before LAP supervises coding agents. Passing CI or the unit suite does **not** prove that Bubblewrap, Linux namespaces, process cleanup or crash recovery work on a particular machine.

## 1. Prepare an isolated checkout

Use a dedicated checkout and a disposable test project. Do not run first-time validation against a valuable working tree.

```bash
git clone https://github.com/hasnocool/Local-Autonomous-Development-Platform-LAP-.git
cd Local-Autonomous-Development-Platform-LAP-
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
```

Install Bubblewrap with the distribution's package manager:

```bash
# Debian / Ubuntu
sudo apt install bubblewrap

# Fedora
sudo dnf install bubblewrap

# Arch Linux
sudo pacman -S bubblewrap
```

Do not run LAP as root merely to work around unavailable unprivileged user namespaces. Resolve the host's Bubblewrap/user-namespace configuration instead.

## 2. Run automated target-host validation

From the repository root, with the intended Python environment active:

```bash
./scripts/validate_host.sh
```

The script checks Linux and Python 3.12+, requires Bubblewrap, runs compilation and all unit/failure-injection tests with `ResourceWarning` promoted to an error, checks the CLI, and executes the end-to-end demonstration in safe mode. It fails rather than silently falling back to unsandboxed execution.

## 3. Verify containment manually

Run these only with a disposable workspace and non-sensitive test data. Review `SECURITY_MODEL.md` and `FAILURE_INJECTION_TESTS.md` first.

- Confirm the worker can modify files inside its assigned workspace.
- Confirm writes to the host home directory, `/etc`, sibling projects, LAP state, and the workspace's `.git` metadata are denied.
- Confirm protected test/reviewer paths are read-only to the worker and their hashes are rechecked after execution.
- Confirm network access is unavailable when a job declares `network_access: false`.
- Confirm temporary files created in the sandbox disappear after the job.
- Confirm a job with a missing or invalid Bubblewrap executable is rejected before the worker command starts.

Do not use a test command that modifies real host configuration. Prefer a dedicated temporary marker directory and disposable test assets.

## 4. Verify supervisor crash recovery

Use a disposable job whose only effect is writing to a temporary file within its test workspace. Start it, terminate the supervisor abruptly, restart LAP, and run:

```bash
lap recover
lap list
lap status JOB_ID
lap events JOB_ID
```

Check the recorded process identity and confirm no child remains before resolving any `NEEDS_RECOVERY` state. Never force-resolve a job merely to make the dashboard green. Restore its snapshot to a new empty directory and verify the manifest hashes.

## 5. Capture system evidence

For a host incident, capture at least:

```bash
journalctl -k -b | grep -Ei 'oom|killed process|out of memory|hung task|blocked for more than|apparmor|denied'
journalctl -b -p warning..alert
free -h
cat /proc/meminfo
cat /proc/pressure/memory
cat /proc/pressure/cpu
cat /proc/pressure/io
```

Also capture LAP's event history, evidence JSON, process tree, cgroup `memory.events` (when cgroup v2 is used), and GPU telemetry appropriate to the installed driver. Redact tokens, credentials and private source before sharing logs.

## 6. Release decision

Do not connect autonomous coding agents until all of these are true:

- [ ] Python 3.12+ package installation succeeds on the target host.
- [ ] `scripts/validate_host.sh` passes in Bubblewrap safe mode.
- [ ] Workspace, protected paths, Git metadata, home, sibling projects and LAP state boundaries are verified.
- [ ] Network isolation behavior matches the job contract.
- [ ] Abrupt supervisor termination and restart are exercised successfully.
- [ ] Snapshot restoration is verified using hashes.
- [ ] Resource limits are enforced by the OS before unattended workloads are enabled.

LAP v0.1 does not yet implement kernel-enforced CPU, memory, GPU or I/O limits. Until that later milestone is complete and verified, keep jobs attended and concurrency conservative. The validation script does not claim to test the destructive OOM, reboot or kernel fault-injection scenarios.
