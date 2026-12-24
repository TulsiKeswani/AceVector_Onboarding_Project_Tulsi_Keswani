class DomainError(Exception):
    """Base for expected failures that the API turns into a clear response."""


class ForbiddenError(DomainError):
    """The person may not do this."""


class InvalidRequestError(DomainError):
    """The request is not valid for the current state."""
