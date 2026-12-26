"""Small helpers for building safe queries."""


def escape_like(text: str) -> str:
    """Make %, _ and \\ in a user's search term match literally in LIKE/ILIKE.

    Use with `.ilike(pattern, escape="\\\\")`.
    """
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
