"""Refuse an oversized upload while it is still arriving, before it fills the disk."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

# Which settings value caps each upload address.
UPLOAD_PATHS = {
    "/api/datasets/upload": "max_upload_size",
    "/api/documents/upload": "max_document_size",
}
FORM_OVERHEAD = 64 * 1024  # multipart boundaries and headers around the file


def too_large_message(size: int | None = None) -> str:
    limit = (size or get_settings().max_upload_size) / 1024 / 1024
    return f"The file is larger than the {limit:g} MB limit."


class UploadLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        setting = UPLOAD_PATHS.get(scope["path"]) if scope["type"] == "http" else None
        if not setting:
            await self.app(scope, receive, send)
            return
        size = getattr(get_settings(), setting)
        limit = size + FORM_OVERHEAD
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            response = JSONResponse({"detail": too_large_message(size)}, status_code=413)
            await response(scope, receive, send)
            return
        received = 0

        # Content-Length can be missing or wrong, so count what really arrives.
        async def counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, too_large_message(size))
            return message

        await self.app(scope, counted, send)
