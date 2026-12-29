"""Stores accounts, sign-ins, one-time links and how much each person used today."""

import hashlib
import secrets
import sqlite3
import time
from datetime import UTC, datetime
from typing import Literal

from .db import Database, now

SIGN_IN_SECONDS = 30 * 24 * 60 * 60  # since the last visit
Purpose = Literal["confirm", "reset"]
LINK_SECONDS: dict[Purpose, int] = {"confirm": 24 * 60 * 60, "reset": 60 * 60}
Kind = Literal["papers", "questions"]


class EmailTaken(Exception):
    """Someone already has an account with this email."""


def hash_token(token: str) -> str:
    # Only the hash is stored, so a leaked database can't be used to sign in.
    return hashlib.sha256(token.encode()).hexdigest()


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


class Accounts:
    def __init__(self, db: Database):
        self._db = db

    def add(self, email: str, password_hash: str, confirmed: bool) -> dict:
        user_id = secrets.token_urlsafe(16)
        with self._db.connect() as db:
            try:
                db.execute(
                    "INSERT INTO users (id, email, password_hash, confirmed, created_at) VALUES (?, ?, ?, ?, ?)",
                    (user_id, email, password_hash, confirmed, now()),
                )
            except sqlite3.IntegrityError as error:
                raise EmailTaken from error
        return {"id": user_id, "email": email, "password_hash": password_hash, "confirmed": confirmed}

    def by_email(self, email: str) -> dict | None:
        with self._db.connect() as db:
            row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            return dict(row) if row else None

    def set_password(self, user_id: str, password_hash: str) -> None:
        with self._db.connect() as db:
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))

    def confirm(self, user_id: str) -> None:
        with self._db.connect() as db:
            db.execute("UPDATE users SET confirmed = 1 WHERE id = ?", (user_id,))

    def delete(self, user_id: str) -> list[str]:
        """Delete the person and everything only they could see. Returns the ids of their uploads."""
        with self._db.connect() as db:
            uploads = [row["id"] for row in db.execute("SELECT id FROM analyses WHERE owner = ?", (user_id,))]
            db.execute("DELETE FROM analyses WHERE owner = ?", (user_id,))
            db.execute("DELETE FROM chats WHERE owner = ?", (user_id,))
            db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return uploads

    # ---------- Sign-ins ----------

    def start(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._db.connect() as db:
            db.execute("DELETE FROM sign_ins WHERE expires_at < ?", (time.time(),))
            db.execute(
                "INSERT INTO sign_ins (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (hash_token(token), user_id, time.time() + SIGN_IN_SECONDS),
            )
        return token

    def signed_in(self, token: str) -> dict | None:
        if not token:
            return None
        with self._db.connect() as db:
            row = db.execute(
                "SELECT users.* FROM users JOIN sign_ins ON sign_ins.user_id = users.id WHERE token_hash = ? AND expires_at > ?",
                (hash_token(token), time.time()),
            ).fetchone()
            return dict(row) if row else None

    def extend(self, token: str) -> None:
        with self._db.connect() as db:
            db.execute(
                "UPDATE sign_ins SET expires_at = ? WHERE token_hash = ?", (time.time() + SIGN_IN_SECONDS, hash_token(token))
            )

    def end(self, token: str) -> None:
        with self._db.connect() as db:
            db.execute("DELETE FROM sign_ins WHERE token_hash = ?", (hash_token(token),))

    def end_all(self, user_id: str, keep: str = "") -> None:
        with self._db.connect() as db:
            db.execute("DELETE FROM sign_ins WHERE user_id = ? AND token_hash != ?", (user_id, hash_token(keep)))

    # ---------- One-time links ----------

    def new_link(self, user_id: str, purpose: Purpose) -> str:
        """The secret part of a link. An earlier link for the same purpose stops working."""
        token = secrets.token_urlsafe(32)
        with self._db.connect() as db:
            db.execute(
                "DELETE FROM links WHERE (user_id = ? AND purpose = ?) OR expires_at < ?", (user_id, purpose, time.time())
            )
            db.execute(
                "INSERT INTO links (token_hash, user_id, purpose, expires_at) VALUES (?, ?, ?, ?)",
                (hash_token(token), user_id, purpose, time.time() + LINK_SECONDS[purpose]),
            )
        return token

    def use_link(self, token: str, purpose: Purpose) -> str | None:
        """The person the link belongs to, once. Deleting it first means two requests can't both use it."""
        with self._db.connect() as db:
            rows = db.execute(
                "DELETE FROM links WHERE token_hash = ? AND purpose = ? AND expires_at > ? RETURNING user_id",
                (hash_token(token), purpose, time.time()),
            ).fetchall()
            return rows[0]["user_id"] if rows else None

    # ---------- Daily limits ----------

    def spend(self, user_id: str, kind: Kind, limit: int) -> bool:
        """Count one use. False when today's limit is reached; 0 means no limit."""
        with self._db.connect() as db:
            rows = db.execute(
                "INSERT INTO usage (user_id, day, kind, used) VALUES (?, ?, ?, 1) "
                "ON CONFLICT DO UPDATE SET used = used + 1 WHERE used < ? OR ? = 0 RETURNING used",
                (user_id, _today(), kind, limit, limit),
            ).fetchall()
            return bool(rows)

    def refund(self, user_id: str, kind: Kind) -> None:
        with self._db.connect() as db:
            db.execute(
                "UPDATE usage SET used = used - 1 WHERE user_id = ? AND day = ? AND kind = ? AND used > 0",
                (user_id, _today(), kind),
            )

    def used(self, user_id: str, kind: Kind) -> int:
        with self._db.connect() as db:
            row = db.execute(
                "SELECT used FROM usage WHERE user_id = ? AND day = ? AND kind = ?", (user_id, _today(), kind)
            ).fetchone()
            return row["used"] if row else 0
