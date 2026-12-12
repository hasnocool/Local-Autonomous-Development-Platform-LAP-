# Documentation index

| Document | Purpose |
|---|---|
| `../SYSTEM_REQUIREMENTS.md` | Twenty permanent failure classes and measurable requirements. |
| `../ARCHITECTURE.md` | Five-layer architecture and service boundaries. |
| `../WORKFLOW_SPECIFICATION.md` | Planning, execution, recovery, review and completion workflows. |
| `../JOB_LIFECYCLE.md` | Durable job states, transitions, retry, checkpoint and cancellation rules. |
| `../QUALITY_GATES.md` | Minimum working implementation, behavioral acceptance and review. |
| `../RESOURCE_GOVERNANCE.md` | CPU, RAM, GPU, disk, concurrency and admission policy. |
| `../SECURITY_MODEL.md` | Threat model, workspace isolation and destructive-action policy. |
| `../TODO.md`, `../TODO.json` | Human- and machine-readable implementation milestones. |
| `../AGENTS.md` | Binding execution rules for coding and reviewer agents. |
| `../FAILURE_INJECTION_TESTS.md` | Fault-injection plan and acceptance matrix. |
| `../DATA_INTEGRITY_AND_RECOVERY.md` | Snapshots, restore, Git integrity and recovery. |
| `../OBSERVABILITY_AND_INCIDENT_RESPONSE.md` | Logs, process tracking, telemetry and incident handling. |
| `../INTEGRATION_CONTRACTS.md` | Harness, model, tool and provider contracts. |
| `../REQUIREMENT_TRACEABILITY.md` | Failure → requirement → control → test → evidence mapping. |

Implementation detail lives in `../lap/`; executable tests live in `../tests/`. Host validation is driven by `../scripts/validate_host.sh`; hosted CI is defined in `../.github/workflows/ci.yml`.

| `../CHANGELOG.md` | Versioned implementation and operational changes. |
| `../TEST_REPORT.md` | Build-environment test results and outstanding host release gates. |
| `../HOST_VALIDATION.md` | Target Linux installation, Bubblewrap containment and recovery drills. |
| `decisions/` | Recorded architectural decisions and reversibility. |
