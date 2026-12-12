# filename: tests/test_spec.py
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lap.errors import SpecError
from lap.spec import JobSpec
from tests.helpers import make_spec, make_workspace


class SpecTests(unittest.TestCase):
    def test_requires_behavioral_check_and_reviewer(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            spec = make_spec(workspace, [sys.executable, "-c", "pass"])
            del spec["acceptance"]["review"]
            with self.assertRaises(SpecError):
                JobSpec.from_dict(spec)

    def test_rejects_shell_string_argv(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            spec = make_spec(workspace, [sys.executable, "-c", "pass"])
            spec["command"] = "echo safe"
            with self.assertRaises(SpecError):
                JobSpec.from_dict(spec)

    def test_rejects_missing_requirement_traceability(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            spec = make_spec(workspace, [sys.executable, "-c", "pass"])
            spec["acceptance"]["checks"][0]["requirement_ids"] = ["REQ-UNKNOWN"]
            with self.assertRaises(SpecError):
                JobSpec.from_dict(spec)


    def test_optional_check_cannot_be_the_only_requirement_coverage(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            spec = make_spec(workspace, [sys.executable, "-c", "pass"])
            spec["acceptance"]["checks"][0]["required"] = False
            with self.assertRaises(SpecError):
                JobSpec.from_dict(spec)

    def test_review_identity_must_be_distinct(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            spec = make_spec(workspace, [sys.executable, "-c", "pass"])
            spec["acceptance"]["review"]["reviewer_id"] = "test-worker"
            with self.assertRaises(SpecError):
                JobSpec.from_dict(spec)


if __name__ == "__main__":
    unittest.main()
