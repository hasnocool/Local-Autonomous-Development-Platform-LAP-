# filename: tests/test_spec.py
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from lap.errors import SpecError
from lap.spec import JobSpec
from tests.helpers import make_spec, make_workspace


class SpecTests(unittest.TestCase):
    def test_valid_spec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "project")
            spec = JobSpec.from_dict(make_spec(workspace, [sys.executable, "-c", "pass"]))
            self.assertEqual(spec.requirements[0]["id"], "REQ-001")

    def test_rejects_shell_string(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "project")
            data = make_spec(workspace, ["true"])
            data["command"] = "true; rm -rf /"
            with self.assertRaises(SpecError):
                JobSpec.from_dict(data)

    def test_requires_distinct_reviewer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "project")
            data = make_spec(workspace, [sys.executable, "-c", "pass"])
            data["worker_id"] = "same"
            data["acceptance"]["review"]["reviewer_id"] = "same"
            with self.assertRaises(SpecError):
                JobSpec.from_dict(data)


if __name__ == "__main__":
    unittest.main()
