"""Serves the built website next to the API, so that one process is the whole app."""

from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

API = "/api"
ASSETS = "/assets/"  # their names change with their content, so browsers may keep them

# A proxy in front of PaperLens has a private address. Only those may say who the visitor is.
PRIVATE_NETWORKS = ["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1"]

HEADERS = {
    "content-security-policy": (
        "default-src 'self'; img-src 'self' data:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "x-content-type-options": "nosniff",
    "referrer-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


class Pages(StaticFiles):
    async def get_response(self, path, scope):
        asset = scope["path"].startswith(ASSETS)
        try:
            try:
                response = await super().get_response(path, scope)
            except HTTPException as error:
                if error.status_code != 404 or asset:
                    raise
                # An address like /report/123 is a page that the website itself draws.
                response = await super().get_response("index.html", scope)
        except HTTPException as error:
            return PlainTextResponse(error.detail, error.status_code, error.headers)
        response.headers["cache-control"] = "max-age=31536000, immutable" if asset else "no-cache"
        return response


class Site:
    """/api goes to the API, everything else to the website."""

    def __init__(self, app, folder: Path):
        self._api = app
        self._pages = GZipMiddleware(Pages(directory=folder, html=True))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self._api(scope, receive, send)

        async def safe_send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(HEADERS)
                if scope["scheme"] == "https":
                    headers["strict-transport-security"] = "max-age=31536000"
            await send(message)

        path = scope["path"]
        if path.startswith(API + "/"):
            inner = {**scope, "path": path[len(API):], "raw_path": scope.get("raw_path", b"")[len(API):]}
            return await self._api(inner, receive, safe_send)
        await self._pages(scope, receive, safe_send)
