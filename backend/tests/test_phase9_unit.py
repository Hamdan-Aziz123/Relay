"""Phase 9 pieces that need no database."""

import pytest

from app.core.errors import AppError
from app.core.permissions import clean_permissions
from app.services.dashboard_service import _pct
from app.services.event_service import category_of
from app.services.media_service import check_image, sniff


def test_custom_permissions_are_cleaned() -> None:
    raw = {
        "leads.view": "assigned",
        "team.manage": "assigned",  # can't be "assigned only"
        "org.delete": "all",  # Owner only
        "made.up": "all",
        "drafts.approve": "all",
        "meetings.manage": "none",
    }
    assert clean_permissions(raw) == {"leads.view": "assigned", "drafts.approve": "all"}


def test_images_are_recognised_by_their_bytes() -> None:
    assert sniff(b"\x89PNG\r\n\x1a\n...") == "image/png"
    assert sniff(b"\xff\xd8\xff\xe0...") == "image/jpeg"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert sniff(b"<svg onload=alert(1)>") is None
    with pytest.raises(AppError) as too_big:
        check_image(b"\x89PNG\r\n\x1a\n" + b"0" * 600_000)
    assert too_big.value.status_code == 413
    with pytest.raises(AppError) as wrong:
        check_image(b"GIF89a")
    assert wrong.value.status_code == 415


def test_period_change_and_categories() -> None:
    assert _pct(3, 2) == 50.0
    assert _pct(0, 4) == -100.0
    assert _pct(5, 0) is None
    assert category_of("draft.submitted") == "approvals"
    assert category_of("workflow.run_failed") == "failures"
    assert category_of("mention.comment") == "mentions"
    assert category_of("something.new") == "other"
