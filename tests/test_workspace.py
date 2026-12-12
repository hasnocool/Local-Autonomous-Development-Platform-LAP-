# filename: tests/test_workspace.py
from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from lap.errors import WorkspaceError
from lap.workspace import create_snapshot, inventory_workspace, restore_snapshot, validate_workspace
from tests.helpers import make_workspace


class WorkspaceTests(unittest.TestCase):
    def test_snapshot_and_restore_preserve_files(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            state = base / "state"
            validate_workspace(workspace, state)
            archive, manifest = create_snapshot(workspace, state / "one.tar", 20 * 1024 * 1024)
            target = base / "restored"
            restore_snapshot(archive, target)
            self.assertEqual((target / "keep.txt").read_text(), "must not disappear\n")
            self.assertEqual(manifest["file_count"], 2)

    def test_rejects_state_directory_inside_workspace(self):
        with TemporaryDirectory() as tmp:
            workspace = make_workspace(Path(tmp) / "workspace")
            with self.assertRaises(WorkspaceError):
                validate_workspace(workspace, workspace / ".lap-state")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_rejects_symlink_escape(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            workspace = make_workspace(base / "workspace")
            outside = base / "outside-secret.txt"
            outside.write_text("secret", encoding="utf-8")
            try:
                (workspace / "escape").symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"cannot create symlink: {exc}")
            with self.assertRaises(WorkspaceError):
                inventory_workspace(workspace)


if __name__ == "__main__":
    unittest.main()
