"""Reading a small raw upload body safely (no multipart library needed)."""

from fastapi import Request

from app.core.errors import AppError
from app.services.media_service import MAX_BYTES


async def read_upload(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BYTES:
        raise AppError("FILE_TOO_LARGE", "The image must be 512 KB or smaller.", 413)
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES:
            raise AppError("FILE_TOO_LARGE", "The image must be 512 KB or smaller.", 413)
        chunks.append(chunk)
    return b"".join(chunks)
