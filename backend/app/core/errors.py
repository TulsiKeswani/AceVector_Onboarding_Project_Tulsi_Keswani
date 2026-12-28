class DomainError(Exception):
    """Base for expected failures. The message is safe to show to people."""

    status_code = 400
    code = "BAD_REQUEST"


class UnauthenticatedError(DomainError):
    status_code = 401
    code = "UNAUTHENTICATED"


class ForbiddenError(DomainError):
    """The person may not do this."""

    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(DomainError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(DomainError):
    """The request clashes with something already saved."""

    status_code = 409
    code = "CONFLICT"


class InvalidRequestError(DomainError):
    """The request is not valid for the current state."""

    status_code = 422
    code = "INVALID_REQUEST"


class TooLargeError(DomainError):
    status_code = 413
    code = "TOO_LARGE"


class UnavailableError(DomainError):
    """A service this depends on is not set up or not answering."""

    status_code = 503
    code = "UNAVAILABLE"


class RateLimitedError(DomainError):
    status_code = 429
    code = "RATE_LIMITED"

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after
