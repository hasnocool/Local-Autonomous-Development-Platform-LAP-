# filename: tests/test_sandbox.py
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lap.errors import SandboxUnavailable
from lap.sandbox import build_sandbox_argv


class SandboxTests(unittest.TestCase):
    def test_safe_mode_fails_closed_without_bubblewrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("lap.sandbox.shutil.which", return_value=None):
                with self.assertRaises(SandboxUnavailable):
                    build_sandbox_argv(["python3", "-V"], Path(tmp), False)

    def test_protected_paths_are_mounted_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            (root / "tests").mkdir(parents=True)
            (root / "tests" / "test_example.py").write_text("assert True\n", encoding="utf-8")
            (root / "tools").mkdir()
            (root / "tools" / "review.py").write_text("print('review')\n", encoding="utf-8")
            with patch("lap.sandbox.shutil.which", return_value="/usr/bin/bwrap"):
                argv, env = build_sandbox_argv(
                    ["python3", "-V"], root, False,
                    {"LAP_PROTECTED_PATHS": json.dumps(["tests", "tools/review.py"]),
                     "LAP_RUN_TOKEN": "abc", "LAP_JOB_ID": "job-1"},
                )
            expected_tests = ["--ro-bind", str(root / "tests"), "/workspace/tests"]
            expected_review = ["--ro-bind", str(root / "tools" / "review.py"), "/workspace/tools/review.py"]
            self.assertTrue(any(argv[i:i + 3] == expected_tests for i in range(len(argv) - 2)))
            self.assertTrue(any(argv[i:i + 3] == expected_review for i in range(len(argv) - 2)))
            self.assertNotIn("LAP_PROTECTED_PATHS", " ".join(argv))
            self.assertEqual(env["LAP_RUN_TOKEN"], "abc")


if __name__ == "__main__":
    unittest.main()
