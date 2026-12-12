# filename: lap/storage.py
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .errors import StateError
from .util import utc_now

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    workspace TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    pid INTEGER,
    pgid INTEGER,
    process_start_ticks INTEGER,
    boot_id TEXT,
    run_token TEXT,
    cleanup_uncertain INTEGER NOT NULL DEFAULT 0,
    exit_code INTEGER,
    last_error TEXT,
    baseline_json TEXT NOT NULL,
    snapshot_path TEXT NOT NULL,
    log_path TEXT NOT NULL,
    evidence_path TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL,
    path TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (job_id, attempt)
);
CREATE TABLE IF NOT EXISTS events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    details_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_events_job ON events(job_id, event_id);
"""


class Store:
    """SQLite-backed durable job state. Each operation owns its own connection."""

    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.db_path = state_dir / "lap.sqlite3"
        state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.db_path.chmod(0o600)
        except FileNotFoundError:
            pass
        with self._session() as db:
            db.executescript(SCHEMA)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)").fetchall()}
            if "cleanup_uncertain" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN cleanup_uncertain INTEGER NOT NULL DEFAULT 0")
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=15, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=15000")
        return db

    @contextmanager
    def _session(self):
        db = self._connect()
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def create_job(self, spec: dict[str, Any], baseline: dict[str, Any], snapshot_path: Path,
                   log_path: Path, evidence_path: Path) -> None:
        now = utc_now()
        job_id = spec["job_id"]
        try:
            with self._session() as db:
                db.execute(
                    """INSERT INTO jobs(job_id,title,workspace,spec_json,status,created_at,updated_at,
                       attempts,baseline_json,snapshot_path,log_path,evidence_path)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (job_id, spec["title"], spec["workspace"], json.dumps(spec), "QUEUED", now, now,
                     1, json.dumps(baseline), str(snapshot_path), str(log_path), str(evidence_path)),
                )
                db.execute("INSERT INTO snapshots(job_id,attempt,path,manifest_json,created_at) VALUES(?,?,?,?,?)",
                           (job_id, 1, str(snapshot_path), json.dumps(baseline), now))
                self._event_db(db, job_id, "JOB_CREATED", {"status": "QUEUED", "attempt": 1})
        except sqlite3.IntegrityError as exc:
            raise StateError(f"job {job_id} already exists or violates the state schema") from exc

    @staticmethod
    def _event_db(db: sqlite3.Connection, job_id: str, event_type: str, details: dict[str, Any]) -> None:
        db.execute("INSERT INTO events(job_id,timestamp,event_type,details_json) VALUES(?,?,?,?)",
                   (job_id, utc_now(), event_type, json.dumps(details, sort_keys=True)))

    def event(self, job_id: str, event_type: str, details: dict[str, Any]) -> None:
        with self._session() as db:
            self._event_db(db, job_id, event_type, details)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._session() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def list_jobs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._session() as db:
            rows = db.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["spec"] = json.loads(result.pop("spec_json"))
        result["baseline"] = json.loads(result.pop("baseline_json"))
        return result

    def transition(self, job_id: str, expected: set[str], new_status: str,
                   fields: dict[str, Any] | None = None, event: str | None = None,
                   details: dict[str, Any] | None = None) -> None:
        fields = fields or {}
        allowed_columns = {"pid", "pgid", "process_start_ticks", "boot_id", "exit_code", "last_error",
                           "snapshot_path", "attempts", "log_path", "evidence_path", "run_token",
                           "cleanup_uncertain"}
        if set(fields) - allowed_columns:
            raise StateError("attempt to update a forbidden database field")
        with self._session() as db:
            row = db.execute("SELECT status FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise StateError(f"unknown job: {job_id}")
            if row["status"] not in expected:
                raise StateError(f"invalid transition for {job_id}: {row['status']} -> {new_status}")
            assignments = ["status=?", "updated_at=?"]
            values: list[Any] = [new_status, utc_now()]
            for key, value in fields.items():
                assignments.append(f"{key}=?")
                values.append(value)
            values.extend([job_id, row["status"]])
            cursor = db.execute(f"UPDATE jobs SET {', '.join(assignments)} WHERE job_id=? AND status=?", values)
            if cursor.rowcount != 1:
                raise StateError(f"concurrent job state transition detected: {job_id}")
            self._event_db(db, job_id, event or "STATE_TRANSITION", details or {"from": row["status"], "to": new_status})

    def add_snapshot(self, job_id: str, attempt: int, path: Path, manifest: dict[str, Any]) -> None:
        with self._session() as db:
            db.execute("INSERT INTO snapshots(job_id,attempt,path,manifest_json,created_at) VALUES(?,?,?,?,?)",
                       (job_id, attempt, str(path), json.dumps(manifest), utc_now()))
            self._event_db(db, job_id, "RECOVERY_SNAPSHOT_CREATED", {"attempt": attempt, "path": str(path)})

    def get_snapshot(self, job_id: str, attempt: int | None = None) -> dict[str, Any] | None:
        with self._session() as db:
            if attempt is None:
                row = db.execute("SELECT * FROM snapshots WHERE job_id=? ORDER BY attempt DESC LIMIT 1",
                                 (job_id,)).fetchone()
            else:
                row = db.execute("SELECT * FROM snapshots WHERE job_id=? AND attempt=?",
                                 (job_id, attempt)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["manifest"] = json.loads(result.pop("manifest_json"))
        return result

    def events(self, job_id: str) -> list[dict[str, Any]]:
        with self._session() as db:
            rows = db.execute("SELECT * FROM events WHERE job_id=? ORDER BY event_id", (job_id,)).fetchall()
        return [{**dict(row), "details": json.loads(row["details_json"])} for row in rows]

    def recoverable_jobs(self) -> list[dict[str, Any]]:
        with self._session() as db:
            rows = db.execute("SELECT * FROM jobs WHERE status IN ('ADMITTED','RUNNING','VERIFYING','NEEDS_RECOVERY')").fetchall()
        return [self._row_to_dict(row) for row in rows]
