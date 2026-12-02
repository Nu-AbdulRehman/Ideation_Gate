from __future__ import annotations


class ServiceError(Exception):
    """A refusal with an HTTP status and a stable code; mapped to `{error, message}`."""

    def __init__(self, status: int, code: str, message: str = "",
                 retry_after: float | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or code
        self.retry_after = retry_after
