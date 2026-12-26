"""Calendar adapter interface.

Relay's own calendar (meetings stored in PostgreSQL) is the only active one.
Google Calendar / Outlook can be added later as another class here without
changing the meeting code; the Integrations page shows them as "Coming later".
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CalendarProvider:
    key: str
    name: str
    status: Literal["active", "coming_later"]


INTERNAL = CalendarProvider("internal", "Relay calendar", "active")
GOOGLE = CalendarProvider("google", "Google Calendar", "coming_later")
OUTLOOK = CalendarProvider("outlook", "Outlook Calendar", "coming_later")

PROVIDERS: tuple[CalendarProvider, ...] = (INTERNAL, GOOGLE, OUTLOOK)
