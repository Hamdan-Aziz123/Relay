"""Per-organization running numbers (e.g. inquiry references SR-2026-1293).

`INSERT ... ON CONFLICT DO UPDATE ... RETURNING` increments in one statement and
locks the counter row until the transaction ends, so two requests can never get
the same number.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

_NEXT = text(
    "INSERT INTO organization_counters (organization_id, key, value) VALUES (:org, :key, 1) "
    "ON CONFLICT (organization_id, key) DO UPDATE SET value = organization_counters.value + 1 "
    "RETURNING value"
)


def next_value(db: Session, organization_id: uuid.UUID, key: str) -> int:
    return int(db.execute(_NEXT, {"org": organization_id, "key": key}).scalar_one())
