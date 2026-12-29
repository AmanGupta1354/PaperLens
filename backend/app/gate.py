"""Decides who gets in before a request's body is read. Every address is private unless it's listed here."""

import json

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from .errors import ApiError
from .session import COOKIE

PUBLIC = "/config"
PUBLIC_FOLDER = "/auth/"  # these routes check for themselves
READING = {"GET", "HEAD", "OPTIONS"}


class Gate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def private_send(message):
            if message["type"] == "http.response.start":
                # Nothing on the way may keep a copy of someone's report.
                message["headers"] = [*message.get("headers", []), (b"cache-control", b"no-store")]
            await send(message)

        request = Request(scope)
        try:
            # Browsers say where a request comes from, so another site can't act in someone's name.
            if request.method not in READING and request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                raise ApiError(403, "other_site", "This request came from another site.")
            path = scope["path"]
            if path != PUBLIC and not path.startswith(PUBLIC_FOLDER):
                user = await run_in_threadpool(scope["app"].state.accounts.signed_in, request.cookies.get(COOKIE, ""))
                if not user:
                    raise ApiError(401, "signed_out", "Sign in to continue.")
                if not user["confirmed"]:
                    raise ApiError(403, "unconfirmed", "Confirm your email address first.")
                scope.setdefault("state", {})["user"] = user
        except ApiError as error:
            body = json.dumps(error.body()).encode()
            headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")]
            await private_send({"type": "http.response.start", "status": error.status, "headers": headers})
            return await private_send({"type": "http.response.body", "body": body})
        await self.app(scope, receive, private_send)
