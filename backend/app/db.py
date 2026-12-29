"""SQLite storage for analyses, their progress and who they belong to."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id          TEXT PRIMARY KEY,
    owner       TEXT,                -- the user's id, empty for arXiv papers
    source      TEXT NOT NULL,       -- 'upload' or 'arxiv'
    filename    TEXT NOT NULL,
    title       TEXT,
    page_count  INTEGER NOT NULL,
    status      TEXT NOT NULL,       -- queued, running, done or failed
    error       TEXT,
    paper_json  TEXT,
    report_json TEXT,
    created_at  TEXT NOT NULL,
    arxiv_id    TEXT,                -- with its version, such as 1706.03762v7
    arxiv_json  TEXT,                -- authors, year and so on, as arXiv lists them
    reusable    INTEGER NOT NULL DEFAULT 1  -- 0 when a step failed, so the next request tries again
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
    owner       TEXT NOT NULL,       -- chats are private even when a report is shared
    question    TEXT NOT NULL,
    answer_json TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chats_by_analysis ON chats (analysis_id, owner);
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,   -- in lower case
    password_hash TEXT NOT NULL,
    confirmed     INTEGER NOT NULL,       -- 0 until the link in the confirmation email was opened
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sign_ins (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose    TEXT NOT NULL,             -- confirm or reset
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day     TEXT NOT NULL,                -- in UTC
    kind    TEXT NOT NULL,                -- papers or questions
    used    INTEGER NOT NULL,
    PRIMARY KEY (user_id, day, kind)
);
-- The papers on someone's own list. An arXiv report can be on many lists.
CREATE TABLE IF NOT EXISTS library (
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    added_at    TEXT NOT NULL,
    PRIMARY KEY (user_id, analysis_id)
);
"""
# Columns that databases from before the arXiv search don't have yet.
ADDED = {"arxiv_id": "TEXT", "arxiv_json": "TEXT", "reusable": "INTEGER NOT NULL DEFAULT 1"}
# One report per arXiv version, even when two people ask at the same moment.
ONE_PER_VERSION = """
CREATE UNIQUE INDEX IF NOT EXISTS one_per_version ON analyses (arxiv_id)
WHERE arxiv_id IS NOT NULL AND status != 'failed' AND reusable = 1
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class AlreadyAnalysed(Exception):
    """Another request started the same arXiv version first."""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            self._rename_sessions(db)
            db.executescript(SCHEMA)
            existing = {row["name"] for row in db.execute("PRAGMA table_info(analyses)")}
            for name, kind in ADDED.items():
                if name not in existing:
                    db.execute(f"ALTER TABLE analyses ADD COLUMN {name} {kind}")
            db.execute(ONE_PER_VERSION)

    @staticmethod
    def _rename_sessions(db: sqlite3.Connection) -> None:
        """Before accounts existed, the owner was the hash of an anonymous session cookie."""
        for table in ("analyses", "chats"):
            if "session" in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                db.execute(f"ALTER TABLE {table} RENAME COLUMN session TO owner")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create_analysis(
        self, analysis_id: str, *, owner: str, source: str, filename: str, page_count: int,
        steps: list[tuple[str, str]], title: str | None = None, arxiv: tuple[str, str] | None = None,
    ) -> None:
        """`arxiv` is (id with version, details as JSON). Raises AlreadyAnalysed if that version has a report."""
        arxiv_id, arxiv_json = arxiv or (None, None)
        with self.connect() as db:
            try:
                db.execute(
                    "INSERT INTO analyses (id, owner, source, filename, page_count, status, created_at, title, arxiv_id, arxiv_json) "
                    "VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)",
                    (analysis_id, owner, source, filename, page_count, now(),
                     title, arxiv_id, arxiv_json),
                )
            except sqlite3.IntegrityError as error:
                raise AlreadyAnalysed(arxiv_id) from error
            db.executemany(
                "INSERT INTO steps (analysis_id, position, key, label, status) VALUES (?, ?, ?, ?, 'pending')",
                [(analysis_id, position, key, label) for position, (key, label) in enumerate(steps)],
            )

    def get_analysis(self, analysis_id: str, owner: str) -> dict | None:
        """Uploads can only be read by the person who added them. arXiv papers are public, so their reports are shared."""
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM analyses WHERE id = ? AND (source = 'arxiv' OR (owner = ? AND owner != ''))",
                (analysis_id, owner),
            ).fetchone()
            return dict(row) if row else None

    def find_arxiv(self, arxiv_id: str) -> str | None:
        """The id of the finished or running analysis of this exact version."""
        with self.connect() as db:
            row = db.execute(
                "SELECT id FROM analyses WHERE arxiv_id = ? AND status != 'failed' AND reusable = 1", (arxiv_id,)
            ).fetchone()
            return row["id"] if row else None

    # ---------- Someone's own list ----------

    def add_to_library(self, user_id: str, analysis_id: str) -> None:
        """Asking for the same arXiv paper again moves it to the top of the list."""
        with self.connect() as db:
            db.execute(
                "INSERT INTO library (user_id, analysis_id, added_at) VALUES (?, ?, ?) "
                "ON CONFLICT DO UPDATE SET added_at = excluded.added_at",
                (user_id, analysis_id, now()),
            )

    def library(self, user_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, title, filename, source, status, page_count, added_at, "
                "json_array_length(report_json, '$.review.issues') AS issues "
                "FROM library JOIN analyses ON id = analysis_id WHERE user_id = ? ORDER BY added_at DESC, analyses.rowid DESC",
                (user_id,),
            )
            return [dict(row) for row in rows]

    def remove(self, user_id: str, analysis_id: str) -> bool:
        """Take a paper off the list, with the chat about it. Returns whether the report itself was deleted too."""
        with self.connect() as db:
            db.execute("DELETE FROM library WHERE user_id = ? AND analysis_id = ?", (user_id, analysis_id))
            db.execute("DELETE FROM chats WHERE owner = ? AND analysis_id = ?", (user_id, analysis_id))
            return db.execute("DELETE FROM analyses WHERE id = ? AND owner = ?", (analysis_id, user_id)).rowcount > 0

    def adopt(self, old_owner: str, user_id: str) -> None:
        """Move the papers and chats of an anonymous session into an account."""
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO library (user_id, analysis_id, added_at) SELECT ?, id, created_at FROM analyses "
                "WHERE owner = ? OR id IN (SELECT analysis_id FROM chats WHERE owner = ?)",
                (user_id, old_owner, old_owner),
            )
            db.execute("UPDATE analyses SET owner = ? WHERE owner = ?", (user_id, old_owner))
            db.execute("UPDATE chats SET owner = ? WHERE owner = ?", (user_id, old_owner))

    def exists(self, analysis_id: str) -> bool:
        with self.connect() as db:
            return db.execute("SELECT 1 FROM analyses WHERE id = ?", (analysis_id,)).fetchone() is not None

    # ---------- An analysis while it runs ----------

    def set_page_count(self, analysis_id: str, page_count: int) -> None:
        with self.connect() as db:
            db.execute("UPDATE analyses SET page_count = ? WHERE id = ?", (page_count, analysis_id))

    def get_steps(self, analysis_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT key, label, status, detail FROM steps WHERE analysis_id = ? ORDER BY position", (analysis_id,)
            )
            return [dict(row) for row in rows]

    def add_chat(self, analysis_id: str, owner: str, question: str, answer: dict) -> int:
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO chats (analysis_id, owner, question, answer_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (analysis_id, owner, question, json.dumps(answer), now()),
            )
            return cursor.lastrowid

    def get_chats(self, analysis_id: str, owner: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, question, answer_json FROM chats WHERE analysis_id = ? AND owner = ? ORDER BY id",
                (analysis_id, owner),
            )
            return [{"id": row["id"], "question": row["question"], "answer": json.loads(row["answer_json"])} for row in rows]

    def set_running(self, analysis_id: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE analyses SET status = 'running' WHERE id = ?", (analysis_id,))

    def set_step(self, analysis_id: str, key: str, status: str, detail: str | None = None) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE steps SET status = ?, detail = ? WHERE analysis_id = ? AND key = ?",
                (status, detail, analysis_id, key),
            )

    def save_paper(self, analysis_id: str, title: str, paper_json: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE analyses SET title = ?, paper_json = ? WHERE id = ?", (title, paper_json, analysis_id))

    def finish(self, analysis_id: str, report: dict, reusable: bool = True) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE analyses SET status = 'done', report_json = ?, reusable = ? WHERE id = ?",
                (json.dumps(report), reusable, analysis_id),
            )

    def fail(self, analysis_id: str, message: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE analyses SET status = 'failed', error = ? WHERE id = ?", (message, analysis_id))
            db.execute(
                "UPDATE steps SET status = 'failed' WHERE analysis_id = ? AND status = 'running'", (analysis_id,)
            )

    def fail_unfinished(self, message: str) -> None:
        """Called at startup: work that was running when the server stopped is gone."""
        with self.connect() as db:
            rows = db.execute("SELECT id FROM analyses WHERE status IN ('queued', 'running')").fetchall()
        for row in rows:
            self.fail(row["id"], message)
