"""Exceptions for Hightouch Databricks Plugin."""


class HightouchAPIError(Exception):
    """Base exception for Hightouch API errors."""

    def __init__(self, message: str, status_code: int = None, response_body: dict = None):
        self.message = message
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(self.message)


class HightouchSyncError(HightouchAPIError):
    """Exception raised when a Hightouch sync reaches a terminal failure state.

    Terminal states: failed, cancelled
    Raised by sensor and functions to indicate non-retriable sync failures.
    """

    pass
