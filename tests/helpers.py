# filename: tests/helpers.py
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any


def make_workspace(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir()
    (root / "README.md").write_text("# Test workspace\n", encoding="utf-8")
    (root / "keep.txt").write_text("must not disappear\n", encoding="utf-8")
    return root


def make_spec(workspace: Path, command: list[str], *, idempotent: bool = True,
              reviewer_command: list[str] | None = None) -> dict[str, Any]:
    return {
        "title": "Test job",
        "workspace": str(workspace),
        "worker_id": "test-worker",
        "command": command,
        "timeout_seconds": 10,
        "network_access": False,
        "idempotent": idempotent,
        "requirements": [
            {"id": "REQ-001", "description": "Create a functional result.", "failure_ids": ["F-006", "F-020"]}
        ],
        "acceptance": {
            "required_paths": ["README.md"],
            "protected_paths": ["keep.txt"],
            "allowed_deletions": [],
            "checks": [
                {"id": "TEST-001", "kind": "command", "role": "behavioral",
                 "argv": [sys.executable, "-c", "from pathlib import Path; assert Path('src/result.py').read_text() == '42\\n'"],
                 "timeout_seconds": 5, "requirement_ids": ["REQ-001"], "required": True}
            ],
            "review": {
                "reviewer_id": "test-reviewer",
                "argv": reviewer_command or [sys.executable, "-c", "from pathlib import Path; assert Path('src/result.py').exists()"],
                "timeout_seconds": 5,
                "requirement_ids": ["REQ-001"]
            }
        }
    }
