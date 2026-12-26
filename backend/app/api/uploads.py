"""Reading a small raw upload body safely (no multipart library needed)."""

from fastapi import Request

from app.core.errors import AppError
from app.services.media_service import MAX_BYTES

IMAGE_TOO_LARGE = "The image must be 512 KB or smaller."


async def read_upload(
    request: Request, max_bytes: int = MAX_BYTES, too_large: str = IMAGE_TOO_LARGE
) -> bytes:
    """Read the request body, stopping as soon as it is bigger than `max_bytes`."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise AppError("FILE_TOO_LARGE", too_large, 413)
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            raise AppError("FILE_TOO_LARGE", too_large, 413)
        chunks.append(chunk)
    return b"".join(chunks)
