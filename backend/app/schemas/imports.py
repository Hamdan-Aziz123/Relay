"""CSV lead import (Phase 10)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ImportField = Literal[
    "full_name",
    "first_name",
    "last_name",
    "email",
    "phone",
    "company_name",
    "location",
    "interest",
    "budget",
    "timeline",
    "requirements",
    "priority",
    "ignore",
]
ImportStatus = Literal["uploaded", "ready", "importing", "completed", "failed", "cancelled"]
RowOutcome = Literal["create", "attach", "merge_in_file", "skip"]


class ImportOptions(BaseModel):
    owner_membership_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    qualify_with_ai: bool = False  # off by default: 50 leads x local AI takes long
    run_automations: bool = False  # off by default: no workflow emails for old contacts


class ImportFieldInfo(BaseModel):
    key: ImportField
    label: str


class RowError(BaseModel):
    row: int  # line number in the file (header = 1)
    message: str


class PreviewRow(BaseModel):
    row: int
    name: str | None
    email: str | None
    phone: str | None
    outcome: RowOutcome
    detail: str


class LeadImportOut(BaseModel):
    id: uuid.UUID
    filename: str
    status: ImportStatus
    headers: list[str]
    sample: list[list[str]]  # first rows of the file, for the mapping step
    mapping: dict[str, ImportField]
    options: ImportOptions
    total_rows: int
    processed_rows: int
    created_count: int
    attached_count: int
    skipped_count: int
    errors: list[RowError]
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class LeadImportList(BaseModel):
    items: list[LeadImportOut]
    fields: list[ImportFieldInfo]


class PreviewRequest(BaseModel):
    mapping: dict[str, ImportField] = Field(max_length=50)
    options: ImportOptions = Field(default_factory=ImportOptions)


class PreviewResponse(BaseModel):
    lead_import: LeadImportOut
    total_rows: int
    create: int
    attach: int
    merge_in_file: int
    skip: int
    rows: list[PreviewRow]  # the first rows, so people can check before importing
    errors: list[RowError]  # every row that will be skipped (first 200)
