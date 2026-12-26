"""An outgoing email, independent of how it is delivered."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str | None = None
    # A short label used in logs and tests, e.g. "invitation" (never the content).
    kind: str = "general"
    headers: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "to": self.to,
            "subject": self.subject,
            "text": self.text,
            "html": self.html,
            "kind": self.kind,
            "headers": dict(self.headers),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "EmailMessage":
        raw_headers = data.get("headers")
        headers = (
            {str(k): str(v) for k, v in raw_headers.items()}
            if isinstance(raw_headers, dict)
            else {}
        )
        return cls(
            to=str(data["to"]),
            subject=str(data["subject"]),
            text=str(data["text"]),
            html=str(data["html"]) if data.get("html") else None,
            kind=str(data.get("kind") or "general"),
            headers=headers,
        )
