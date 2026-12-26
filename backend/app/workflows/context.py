"""What a step handler gets, and what it can return or raise."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Lead, Organization, WorkflowRun, WorkflowStepRun


class StepError(Exception):
    """A step failed. `retryable` errors are tried again (30 s, 2 min, 10 min)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        technical: str | None = None,
        attempts: tuple[int, int] | None = None,
        output: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.technical = technical
        self.attempts = attempts  # (attempt, of) when the step tracks them itself
        self.output = output or {}


@dataclass
class StepResult:
    output: dict[str, Any] = field(default_factory=dict)
    handle: str = "out"
    wait: timedelta | None = None  # check again after this long
    awaiting_approval: bool = False


@dataclass
class StepContext:
    db: Session
    run: WorkflowRun
    step: WorkflowStepRun
    organization: Organization
    lead: Lead | None
    now: datetime
    test: bool = False
    state: dict[str, Any] = field(default_factory=dict)

    def require_lead(self) -> Lead:
        if self.lead is None:
            raise StepError("LEAD_MISSING", "This run has no lead (it may have been deleted).")
        return self.lead

    def previous_output(self, key: str) -> Any:
        """The newest value of `key` in the outputs of this run's completed steps."""
        rows = self.db.scalars(
            select(WorkflowStepRun)
            .where(
                WorkflowStepRun.run_id == self.run.id,
                WorkflowStepRun.status == "completed",
            )
            .order_by(WorkflowStepRun.finished_at.desc())
        )
        for row in rows:
            if key in (row.output or {}):
                return row.output[key]
        return None

    def previous_uuid(self, key: str) -> uuid.UUID | None:
        value = self.previous_output(key)
        try:
            return uuid.UUID(str(value)) if value else None
        except ValueError:
            return None
