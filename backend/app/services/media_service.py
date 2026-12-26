"""Organization logo and profile photo uploads (Phase 9).

Safety rules:
- At most 512 KB, and only PNG, JPEG or WebP. The type is read from the file's
  first bytes ("magic numbers"), not trusted from the browser. SVG is refused
  because an SVG can contain scripts.
- Stored in PostgreSQL (`media` table), served only to signed-in users, with
  `X-Content-Type-Options: nosniff` so a browser never guesses another type.
"""

import hashlib
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.errors import AppError
from app.models import Media, Organization, User
from app.services import audit_service

MAX_BYTES = 512 * 1024


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def check_image(data: bytes) -> str:
    if not data:
        raise AppError("FILE_EMPTY", "Choose an image file.", 422)
    if len(data) > MAX_BYTES:
        raise AppError("FILE_TOO_LARGE", "The image must be 512 KB or smaller.", 413)
    content_type = sniff(data)
    if content_type is None:
        raise AppError("FILE_TYPE", "Use a PNG, JPEG or WebP image.", 415)
    return content_type


def _url(media: Media) -> str:
    return f"/api/v1/media/{media.id}"


def set_logo(db: Session, member: MemberContext, data: bytes) -> Organization:
    content_type = check_image(data)
    organization = member.organization
    db.execute(
        delete(Media).where(Media.organization_id == organization.id, Media.kind == "org_logo")
    )
    media = Media(
        organization_id=organization.id,
        kind="org_logo",
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
    )
    db.add(media)
    db.flush()
    organization.logo_path = _url(media)
    audit_service.record(
        db,
        organization_id=organization.id,
        actor_user_id=member.user.id,
        action="organization.logo_updated",
        entity_type="organization",
        entity_id=organization.id,
        details={"bytes": len(data), "type": content_type},
    )
    db.commit()
    return organization


def remove_logo(db: Session, member: MemberContext) -> Organization:
    organization = member.organization
    db.execute(
        delete(Media).where(Media.organization_id == organization.id, Media.kind == "org_logo")
    )
    organization.logo_path = None
    db.commit()
    return organization


def set_avatar(db: Session, user: User, data: bytes) -> User:
    content_type = check_image(data)
    db.execute(delete(Media).where(Media.user_id == user.id, Media.kind == "avatar"))
    media = Media(
        user_id=user.id,
        kind="avatar",
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
    )
    db.add(media)
    db.flush()
    user.avatar_path = _url(media)
    db.commit()
    return user


def remove_avatar(db: Session, user: User) -> User:
    db.execute(delete(Media).where(Media.user_id == user.id, Media.kind == "avatar"))
    user.avatar_path = None
    db.commit()
    return user


def get(db: Session, media_id: uuid.UUID) -> Media:
    media = db.scalar(select(Media).where(Media.id == media_id))
    if media is None:
        raise AppError("NOT_FOUND", "Image not found.", 404)
    return media
