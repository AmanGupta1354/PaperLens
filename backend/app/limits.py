"""Stops oversized requests while they arrive, before they fill the disk or the memory."""

import json

from .errors import ApiError

UPLOAD_PATH = "/analyze"
FORM_OVERHEAD = 64 * 1024
SMALL = 64 * 1024  # everything that isn't an upload


def too_large(max_mb: int) -> ApiError:
    return ApiError(413, "too_large", f"This file is larger than {max_mb} MB. Choose a smaller PDF.")


class BodyLimit:
    def __init__(self, app, max_mb: int):
        self.app = app
        self.max_mb = max_mb
        self.max_bytes = max_mb * 1024 * 1024 + FORM_OVERHEAD

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        max_bytes = self.max_bytes if scope["path"] == UPLOAD_PATH else SMALL
        error = too_large(self.max_mb) if scope["path"] == UPLOAD_PATH else ApiError(413, "too_large", "This request is too long.")
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if declared.isdigit() and int(declared) > max_bytes:
            return await self._refuse(send, error)

        received, exceeded, started = 0, False, False

        async def counted_receive():
            nonlocal received, exceeded
            message = await receive()
            received += len(message.get("body", b""))
            if received > max_bytes:
                exceeded = True
                return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            nonlocal started
            if exceeded and not started:
                return
            started = True
            await send(message)

        try:
            await self.app(scope, counted_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded and not started:
            await self._refuse(send, error)

    @staticmethod
    async def _refuse(send, error: ApiError):
        body = json.dumps(error.body()).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})
