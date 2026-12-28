"""SQLite storage for analyses and their progress."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id          TEXT PRIMARY KEY,
    session     TEXT,                -- hash of the owner's cookie
    source      TEXT NOT NULL,       -- 'upload' or 'arxiv'
    filename    TEXT NOT NULL,
    title       TEXT,
    page_count  INTEGER NOT NULL,
    status      TEXT NOT NULL,       -- queued, running, done or failed
    error       TEXT,
    paper_json  TEXT,
    report_json TEXT,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    key         TEXT NOT NULL,
    label       TEXT NOT NULL,
    status      TEXT NOT NULL,       -- pending, running, done or failed
    detail      TEXT,
    PRIMARY KEY (analysis_id, key)
);
CREATE TABLE IF NOT EXISTS chats (
    id          INTEGER PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    session     TEXT NOT NULL,       -- chats are private even when a report is shared
    question    TEXT NOT NULL,
    answer_json TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chats_by_analysis ON chats (analysis_id, session);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create_analysis(
        self, analysis_id: str, *, session: str, source: str, filename: str, page_count: int,
        steps: list[tuple[str, str]],
    ) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO analyses (id, session, source, filename, page_count, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                (analysis_id, session, source, filename, page_count, datetime.now(UTC).isoformat(timespec="seconds")),
            )
            db.executemany(
                "INSERT INTO steps (analysis_id, position, key, label, status) VALUES (?, ?, ?, ?, 'pending')",
                [(analysis_id, position, key, label) for position, (key, label) in enumerate(steps)],
            )

    def get_analysis(self, analysis_id: str, session: str) -> dict | None:
        """Only the session that owns the analysis can read it."""
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM analyses WHERE id = ? AND session = ?", (analysis_id, session)
            ).fetchone()
            return dict(row) if row else None

    def get_steps(self, analysis_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT key, label, status, detail FROM steps WHERE analysis_id = ? ORDER BY position", (analysis_id,)
            )
            return [dict(row) for row in rows]

    def add_chat(self, analysis_id: str, session: str, question: str, answer: dict) -> int:
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO chats (analysis_id, session, question, answer_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (analysis_id, session, question, json.dumps(answer), datetime.now(UTC).isoformat(timespec="seconds")),
            )
            return cursor.lastrowid

    def get_chats(self, analysis_id: str, session: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, question, answer_json FROM chats WHERE analysis_id = ? AND session = ? ORDER BY id",
                (analysis_id, session),
            )
            return [{"id": row["id"], "question": row["question"], "answer": json.loads(row["answer_json"])} for row in rows]

    def set_running(self, analysis_id: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE analyses SET status = 'running' WHERE id = ?", (analysis_id,))

    def set_step(self, analysis_id: str, key: str, status: str, detail: str | None = None) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE steps SET status = ?, detail = ? WHERE analysis_id = ? AND key = ?",
                (status, detail, analysis_id, key),
            )

    def save_paper(self, analysis_id: str, title: str, paper_json: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE analyses SET title = ?, paper_json = ? WHERE id = ?", (title, paper_json, analysis_id))

    def finish(self, analysis_id: str, report: dict) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE analyses SET status = 'done', report_json = ? WHERE id = ?", (json.dumps(report), analysis_id)
            )

    def fail(self, analysis_id: str, message: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE analyses SET status = 'failed', error = ? WHERE id = ?", (message, analysis_id))
            db.execute(
                "UPDATE steps SET status = 'failed' WHERE analysis_id = ? AND status = 'running'", (analysis_id,)
            )

    def fail_unfinished(self, message: str) -> None:
        """Called at startup: work that was running when the server stopped is gone."""
        with self._connect() as db:
            rows = db.execute("SELECT id FROM analyses WHERE status IN ('queued', 'running')").fetchall()
        for row in rows:
            self.fail(row["id"], message)
