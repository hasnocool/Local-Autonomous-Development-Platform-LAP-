# LAP v0.1 verification report

**Verification date:** 2026-12-12  
**Result:** Local automated checks and package-install smoke test passed; target-host isolation/recovery drills remain outstanding. GitHub Actions workflow added but not yet observed running.

## Environment

- OS: Linux x86_64 (kernel 6.18.64)
- Python available in this environment: 3.13.5
- Required project version: Python 3.12+
- Python 3.12 executable: not available in this environment; Python 3.12-specific runtime verification remains outstanding.
- Bubblewrap (`bwrap`): not installed.

## Executed checks

| Check | Result | Evidence / notes |
|---|---|---|
| `python3 -m compileall -q lap tests scripts` | PASS | All package, test and demo modules compile. |
| `python3 -W error::ResourceWarning -m unittest discover -s tests -v` | PASS | 25 tests passed; ResourceWarnings treated as errors. |
| `python3 -m lap --help` | PASS | CLI entry point responds. |
| `python3 -m pip install --no-deps --no-build-isolation -e .` | PASS | Editable package installation completed using installed setuptools 82.0.1. |
| `lap --help` | PASS | Installed console-script entry point responds. |
| JSON files parse | PASS | Project JSON files parsed successfully. |
| `pyproject.toml` parses | PASS | Parsed with Python `tomllib`. |
| Failure ID consistency | PASS | F-001 through F-020 are present in requirements, traceability and failure-injection matrices. |
| `python3 scripts/run_demo.py --unsafe-unsandboxed` | PASS | Trusted sample fixture passed behavioral acceptance and separate reviewer command; supervisor marked the job `COMPLETED`. |
| `python3 scripts/run_demo.py` | EXPECTED BLOCK | Safe mode refused to execute because Bubblewrap is not installed. This verifies fail-closed selection, not kernel isolation. |

## Automated test coverage

The 25 tests cover command deadlines, process-group termination, detached descendant handling, bounded log capture, sandbox fail-closed behavior, protected read-only acceptance mounts, job-contract validation, requirement traceability, distinct reviewer identity, durable state and recovery, stale/reused process-group identity protection, retry safety, failure evidence, snapshot restoration, protected-file mutation, baseline deletion detection, symlink escape rejection and workspace/state separation.

## Repository validation additions

- `.github/workflows/ci.yml` now runs on Python 3.12 and 3.13; the first hosted workflow run is pending. Official GitHub Actions are pinned to the resolved release commits.
- `scripts/validate_host.sh` checks the actual Linux/Python/Bubblewrap prerequisites, runs the local suite and executes the sample in safe mode. It was syntax-reviewed but cannot pass in this environment because `bwrap` is absent.
- `HOST_VALIDATION.md` defines manual containment, process-recovery and restore tests for the target machine.

## Outstanding release gates

1. Run the safe-mode demo with Bubblewrap installed and verify filesystem/network isolation on the actual target Linux host.
2. Attempt writes to sibling projects, the home directory, `/etc`, LAP state and `.git`; verify all are denied.
3. Kill the supervisor during a disposable job, restart it and verify process cleanup and recovery classification.
4. Restore a snapshot in a disposable workspace and verify every manifest hash.
5. Run the suite under Python 3.12 on the target host.
6. Add and verify cgroup v2/systemd resource enforcement before unattended workloads are permitted.

## Interpretation

This report verifies the code and tests in this build environment. It does not establish that Bubblewrap isolation, power-loss recovery, kernel resource ceilings, GPU controls, model-provider failover, multi-agent scheduling or reviewer identity attestation have been validated or implemented. See `TODO.md` for milestone status.
