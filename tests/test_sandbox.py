# filename: tests/test_sandbox.py
from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from lap.errors import SandboxUnavailable
from lap.sandbox import build_sandbox_argv


class SandboxTests(unittest.TestCase):
    def test_missing_bubblewrap_fails_closed(self) -> None:
        with patch("lap.sandbox.shutil.which", return_value=None):
            with self.assertRaises(SandboxUnavailable):
                build_sandbox_argv(["true"], Path.cwd(), False)

    def test_protected_path_is_mounted_read_only(self) -> None:
        with patch("lap.sandbox.shutil.which", return_value="/usr/bin/bwrap"):
            argv, env = build_sandbox_argv(["true"], Path.cwd(), False,
                                           {"LAP_PROTECTED_PATHS": '["README.md"]'})
        self.assertIn("--ro-bind", argv)
        self.assertIn("/workspace/README.md", argv)
        self.assertNotIn("HOME", env)


if __name__ == "__main__":
    unittest.main()
