"""An anonymous browser session. It keeps each person's uploads private."""

import hashlib
import secrets

from fastapi import Request, Response

COOKIE = "paperlens_session"
MAX_AGE = 60 * 60 * 24 * 30


def _hash(token: str) -> str:
    # Only the hash is stored, so a leaked database can't be used to open reports.
    return hashlib.sha256(token.encode()).hexdigest()


def current_session(request: Request) -> str:
    """The caller's session, or a value that matches nothing when there is no cookie."""
    token = request.cookies.get(COOKIE, "")
    return _hash(token) if token else ""


def ensure_session(request: Request, response: Response) -> str:
    """The caller's session, starting one when needed."""
    token = request.cookies.get(COOKIE, "")
    if len(token) < 32:
        token = secrets.token_urlsafe(32)
    response.set_cookie(
        COOKIE, token, max_age=MAX_AGE, httponly=True, samesite="lax",
        secure=request.app.state.settings.cookie_secure,
    )
    return _hash(token)
