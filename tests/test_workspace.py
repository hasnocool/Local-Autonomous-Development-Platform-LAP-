# filename: tests/test_workspace.py
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from lap.errors import WorkspaceError
from lap.workspace import create_snapshot, inventory_workspace, restore_snapshot, validate_workspace
from tests.helpers import make_workspace


class WorkspaceTests(unittest.TestCase):
    def test_inventory_snapshot_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_workspace(Path(tmp) / "project")
            state = Path(tmp) / "state"
            state.mkdir()
            snapshot, manifest = create_snapshot(root, state / "first.tar", 1024 * 1024)
            restored = Path(tmp) / "restored"
            restore_snapshot(snapshot, restored)
            self.assertEqual(manifest["files"]["keep.txt"]["sha256"],
                             inventory_workspace(restored)["files"]["keep.txt"]["sha256"])

    def test_rejects_symlink_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_workspace(Path(tmp) / "project")
            outside = Path(tmp) / "outside"
            outside.write_text("secret", encoding="utf-8")
            (root / "escape").symlink_to(outside)
            with self.assertRaises(WorkspaceError):
                inventory_workspace(root)

    def test_rejects_home_and_state_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_workspace(Path(tmp) / "project")
            with self.assertRaises(WorkspaceError):
                validate_workspace(root, root / "state")


if __name__ == "__main__":
    unittest.main()
