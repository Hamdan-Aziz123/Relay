"""Images (logo, profile photos): signed-in users only (Phase 9)."""

import uuid

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.deps import CurrentAuth, DbSession
from app.api.uploads import read_upload
from app.schemas.auth import MeResponse
from app.services import me_service, media_service

router = APIRouter(tags=["media"])


@router.get("/media/{media_id}", summary="An uploaded image")
def get_media(media_id: uuid.UUID, auth: CurrentAuth, db: DbSession, request: Request) -> Response:
    media = media_service.get(db, media_id)
    etag = f'"{media.sha256}"'
    headers = {
        "ETag": etag,
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=media.data, media_type=media.content_type, headers=headers)


@router.put("/auth/me/avatar", response_model=MeResponse, summary="Upload your profile photo")
async def upload_avatar(request: Request, auth: CurrentAuth, db: DbSession) -> MeResponse:
    data = await read_upload(request)
    await run_in_threadpool(media_service.set_avatar, db, auth.user, data)
    return await run_in_threadpool(me_service.build_me, db, auth.session, auth.membership)


@router.delete("/auth/me/avatar", response_model=MeResponse)
def delete_avatar(auth: CurrentAuth, db: DbSession) -> MeResponse:
    media_service.remove_avatar(db, auth.user)
    return me_service.build_me(db, auth.session, auth.membership)
