"""Small shared schema pieces."""

from typing import Annotated

from pydantic import StringConstraints

# Text that is trimmed and must not be empty.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
# Passwords are never trimmed (spaces are allowed and count).
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]
