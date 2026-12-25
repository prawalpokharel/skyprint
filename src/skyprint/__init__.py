"""skyprint: posters of the night sky, sized for printing, for any date, time and place."""
from __future__ import annotations

__version__ = "0.1.0"


class SkyprintError(Exception):
    """A problem we can explain to the user in plain English."""

    def __init__(self, message: str, hint: str | None = None):
        super().__init__(message)
        self.message = message
        self.hint = hint
