"""Refuse an oversized upload while it is still arriving, before it fills the disk."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

UPLOAD_PATH = "/api/datasets/upload"
FORM_OVERHEAD = 64 * 1024  # multipart boundaries and headers around the file


def too_large_message() -> str:
    limit = get_settings().max_upload_size / 1024 / 1024
    return f"The file is larger than the {limit:g} MB limit."


class UploadLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] != UPLOAD_PATH:
            await self.app(scope, receive, send)
            return
        limit = get_settings().max_upload_size + FORM_OVERHEAD
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            response = JSONResponse({"detail": too_large_message()}, status_code=413)
            await response(scope, receive, send)
            return
        received = 0

        # Content-Length can be missing or wrong, so count what really arrives.
        async def counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, too_large_message())
            return message

        await self.app(scope, counted, send)
