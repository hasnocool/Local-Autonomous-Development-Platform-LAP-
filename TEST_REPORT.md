# LAP v0.1 verification report

**Verification date:** 2026-12-12  
**Local result:** 25 automated tests passed, package installation and CLI smoke tests passed, and the sample job completed in explicitly unsandboxed mode.  
**Hosted CI result:** GitHub Actions created both Python matrix jobs, but the jobs failed before receiving a runner or starting a step. GitHub exposed no step records or job logs, so this is an unresolved hosted-runner/startup failure, not a test assertion result.

## Environment

- OS: Linux x86_64 (kernel 6.18.64).
- Python available in the build environment: 3.13.5.
- Python 3.12 executable: unavailable here; Python 3.12 runtime execution remains unverified locally.
- Bubblewrap (bwrap): not installed.

## Local checks executed

| Check | Result | Evidence / notes |
|---|---|---|
| `python3 -m compileall -q lap tests scripts` | PASS | Package, tests and demo modules compile. |
| `python3 -W error::ResourceWarning -m unittest discover -s tests -v` | PASS | 25 tests passed; ResourceWarnings promoted to errors. |
| `python3 -m lap --help` | PASS | CLI module entry point responds. |
| `python3 -m pip install --no-deps --no-build-isolation -e .` | PASS | Editable installation succeeded with installed setuptools 82.0.1. |
| `lap --help` | PASS | Installed console-script entry point responds. |
| JSON and TOML parsing | PASS | Project JSON files and pyproject.toml parse. |
| Failure ID consistency | PASS | F-001 through F-020 appear in requirements, traceability and failure-injection matrices. |
| `python3 scripts/run_demo.py --unsafe-unsandboxed` | PASS | Trusted sample fixture passed behavior acceptance and separate reviewer command; supervisor recorded COMPLETED. |
| `python3 scripts/run_demo.py` | EXPECTED BLOCK | Safe mode refused to execute because Bubblewrap is absent. This proves fail-closed selection, not sandbox isolation. |
| `bash -n scripts/validate_host.sh` | PASS | Target-host validation script passes shell syntax checking. |
| `./scripts/validate_host.sh` | EXPECTED BLOCK | Stops with exit 2 because bwrap is not installed. |

## GitHub Actions attempts

Workflow: .github/workflows/ci.yml  
Tested head commit: 197353ba85dd5a09a3674853c31d73bbcc5ac60b

| Run | Event / attempt | Matrix jobs | Result |
|---|---|---|---|
| 49041967818 | push / attempt 1 | Python 3.12, 3.13 | Both failed before runner assignment; no steps recorded. |
| 49041971982 | pull_request / attempt 1 | Python 3.12, 3.13 | Both failed before runner assignment; no steps recorded. |
| 49041971982 | retry / attempt 2 | Python 3.12, 3.13 | Both again failed before runner assignment; no steps recorded. |
| 49042202949 | updated branch push / attempt 1 | Python 3.12, 3.13 | Both failed before runner assignment; no steps recorded. |

The GitHub Actions job records report runner_id=0, empty step arrays and no runner name. The job-log endpoint returned no downloadable log. The underlying cause is not established from the available evidence. Check repository Actions settings, hosted-runner availability/usage and organization/account restrictions. Do not interpret these results as proof that the code tests failed or passed.

## Automated test coverage

The 25 local tests cover job-spec validation and requirement traceability; durable SQLite job state and recovery; workspace inventory, snapshots and restore verification; symlink escape rejection; timeout and process-group cleanup; detached descendants; bounded logs; Bubblewrap fail-closed behavior and protected-path mounts; acceptance and reviewer gates; non-idempotent retry protection; protected-file modification/deletion; and rejection of worker self-reported completion.

## Outstanding release gates

1. Obtain a real hosted CI run with runner assignment and executed steps, or run the same matrix jobs on a trusted local runner.
2. Run the suite on Python 3.12 on the target machine.
3. Install Bubblewrap and run safe mode; verify write boundaries for workspace, sibling projects, home, /etc, LAP state and .git.
4. Verify default network isolation and explicitly enabled network behavior.
5. Kill the supervisor during a disposable job, restart it and verify process cleanup and recovery classification.
6. Restore a snapshot into a disposable workspace and verify manifest hashes.
7. Implement and validate cgroup v2/systemd resource enforcement before unattended workloads.

## Interpretation

This report records the checks actually performed. It does not establish target-host Bubblewrap isolation, power-loss recovery, hard kernel resource ceilings, GPU controls, provider quota routing, multi-agent scheduling or cryptographically attested reviewer identity. See TODO.md for the remaining milestones and release blockers.
