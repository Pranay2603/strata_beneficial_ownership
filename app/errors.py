"""Typed application errors with a stable HTTP and JSON representation.

Routes raise these; a single handler in ``app.main`` renders them. Keeping the
mapping in one place means every failure the frontend sees has the same shape,
which is what lets the UI render a specific state instead of a generic crash.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "Something went wrong."

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None) -> None:
        self.message = message or self.default_message
        self.details = details or {}
        super().__init__(self.message)

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"error": {"code": self.code, "message": self.message}}
        if self.details:
            payload["error"]["details"] = self.details
        return payload


class DatabaseUnavailableError(AppError):
    """CognoDB could not be reached, authenticated against, or has gone away.

    Deliberately distinct from a generic 500: the frontend renders a dedicated
    'database unreachable' screen with a retry action for this code alone.
    """

    status_code = 503
    code = "database_unavailable"
    # Kept short: the frontend pairs this with its own remediation hint, and two
    # sentences saying the same thing reads as noise.
    default_message = "The application could not reach the graph database."


class QueryTimeoutError(AppError):
    status_code = 504
    code = "query_timeout"
    default_message = (
        "The query took too long and was cancelled. Try a smaller traversal depth."
    )


class QueryFailedError(AppError):
    status_code = 500
    code = "query_failed"
    default_message = "The graph database rejected the query."


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = "The requested entity does not exist."


class InvalidRequestError(AppError):
    status_code = 400
    code = "invalid_request"
    default_message = "The request parameters are not valid."
